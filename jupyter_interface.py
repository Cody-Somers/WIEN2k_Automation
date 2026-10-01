# Created: 05/06/2025 (June 5, 2025)
# Rename to wien2k_jupyter_interface??
import json
import sys
from getpass import getpass # Create server connection
from fabric import Connection # To get python notebook connection to server
import h5py # To convert to h5
import chardet # Find Encoding
import os
from pathlib import Path
from pathlib import PureWindowsPath
import re
import hashlib
import time # For testing purposes only
import shutil
import subprocess
import ast
import numpy as np
from scipy.signal.windows import gaussian
from scipy.signal import fftconvolve
from scipy.ndimage import convolve1d

from h5analysis.beamlines.REIXS import *
from h5analysis.LoadData import *
from h5analysis.config import h5Config

## Load Bokeh for plotting
from bokeh.io import output_notebook
output_notebook(hide_banner=True)

# Necessary python installs
# pip install fabric

###################################################################################################################
"""
Updated Jan 8, 2026
Function Interactions and their impact to server calculations

create_new_calculations()
    - Writes JupyterCommands.py holding calculation arguments
initialize_server()
    - Sets up parameters with server info. Does not connect
submit_calculation()
    - Connects to server and uploads JupyterCommands.py and initialization.py, then starts program
upload_file()
    - If user wants to manually upload a file
find_encoding()
    - Used when different servers might have different file encodings. Only if error.
download_info()
    - Connects to server and downloads all files that have changed since last iteration
    - check_file_modified()
    - md5()
    - convert_to_hdf5()
        * create_dataset()
"""
###################################################################################################################
# Main Class

class JupyterInterface:
    """
    An interface between a local jupyter notebook and a remote server running Wien2k.
    """

    def __init__(self, cif_file, storage_directory = None):
        self.local_download_folder = None
        with open("JupyterCommands.py", "w") as file:
            pass

        self.working_directory = None
        self.server_name = None
        self.server_connection = None
        self.cif_file = cif_file
        if storage_directory is None:
            self.storage_directory = Path(self.cif_file).stem
        else:
            self.storage_directory = storage_directory

        self.slurm_options_keys = ["--job-name", "--mail-user", "--mail_type", "--account", "--partition",
                              "--nodes", "--ntasks-per-node", "--mem", "--time",
                              "max-ntasks-per-node", "max-mem-per-cpu", "misc"]

    def create_new_calculation(self, **kwargs):
        """
        Takes in kwargs and creates a file (JupyterCommands.py) that contains these commands.
        These commands are to be run by initialization.py on the cluster

        Parameters
        ----------
        kwargs: String containing many different parameters

        Returns
        -------
        Creates a new file (JupyterCommands.py)
        """
        os.makedirs(self.storage_directory, exist_ok=True) # Just ensure that the storage directory exists
        identical_folder_count = 0
        identical_folders = []
        identical_folder_log_dict = {}

        for folder in Path(self.storage_directory).iterdir(): # Go through all cases in folder
            if folder.is_dir(): # Exclude any files
                output_log = folder / "output_log.txt"
                if file_exists(output_log): # Check that the log actually exists
                    with open(output_log, "r") as file:
                        log_dict = ast.literal_eval(file.readline()) # Convert string to dictionary
                    # Create duplicate and remove the unwanted categories
                    # Folder Name is unwanted since it changes based on current folder
                    # Slurm options are unwanted since they don't affect final scf outcome of wien2k
                    # WorkflowAction will change depending on if first or second time running command
                    exclude_keys = ["folder_name"] + self.slurm_options_keys + ["workflowAction"] + ["cif_file"]
                    log_dict_filtered = {key: value for key, value in log_dict.items() if key not in exclude_keys}
                    kwargs_filtered = {key: value for key, value in kwargs.items() if key not in exclude_keys}
                    if kwargs_filtered == log_dict_filtered: # If we have a match, then append the folder name into a list to access later
                        identical_folder_count += 1
                        identical_folders.append(folder)
                        identical_folder_log_dict = log_dict_filtered
                else:
                    print("No output_log file found for " + folder.name)

        if identical_folder_count > 0: # If we have a calculation that already exists somewhere
            print("Current parameters are: " + str(identical_folder_log_dict)) # output parameters from when there was a match
            print("An existing calculation already exists in folders: ")
            identical_folders = sorted(identical_folders) # Sort to get it in numerical order
            for index, folder in enumerate(identical_folders):
                print(str(index) + ") " + folder.stem) # Print out list for user to see
            if identical_folder_count > 1:
                folder_selection = input("Press select a folder to continue: ")
                folder = identical_folders[int(folder_selection)] # Access folder by index
            else:
                folder = identical_folders[0] # Only one folder, so choose it by default.

            print("Options are: ")
            print("a) Delete old calculation and overwrite it in the same folder")
            print("b) Create new calculation in a new folder")
            print("c) Resubmit job file without altering current parameters")
            print("d) Cancel and take no effect")
            calc_decision = input("Enter a letter: ")
            match calc_decision:
                case "a": # Delete and start new calc
                    # certain = input("All files in original folder " + folder + " are going to be erased. Are you sure? [y/n]:")
                    #if certain not in ["y", "yes", "Y", "Yes"]:
                    #    print("Exiting calculation creation with nothing has been deleted or submitted to server. Please rerun the notebook cell.")
                    #    sys.exit(1)
                    #else:
                    print("Deleting all files in folder " + str(folder))
                    shutil.rmtree(folder)
                    os.makedirs(folder, exist_ok=True)
                    shutil.copy(self.cif_file, folder)
                    folder = PureWindowsPath(folder).as_posix() # This turns the folder variable into a linux compatible string
                    kwargs.update({"folder_name": str(folder), "workflowAction": "overwrite"})
                    print("New folder created in folder " + str(folder))
                case "b": # Make a new folder
                    folder = make_new_working_folder(self.cif_file, self.storage_directory)
                    folder = PureWindowsPath(folder).as_posix()
                    kwargs.update({"folder_name": str(folder), "workflowAction": "create"})
                    print("New folder created in folder " + str(folder))
                case "c": # Resubmit, add flag
                    folder = PureWindowsPath(folder).as_posix()
                    kwargs.update({"folder_name": str(folder), "workflowAction": "resubmit"})
                    print("Resubmitting job file without altering current parameters in folder " + str(folder))
                case "d": # Cancel submission
                    print(
                        "Exiting calculation creation with nothing has been submitted to server. Please rerun the notebook cell.")
                    sys.exit(1)
                case _:
                    print("Invalid input.")
                    sys.exit(1)
        else: # If there are no new instances then just make a new folder
            folder = make_new_working_folder(self.cif_file, self.storage_directory)
            folder = PureWindowsPath(folder).as_posix()
            kwargs.update({"folder_name": str(folder), "workflowAction": "create"})
            print("New folder created in folder " + str(folder))

        # This creates the file that will up uploaded to server
        kwargs.update({"cif_file": self.cif_file})
        # kwargs.update("scf status, folder name" "resubmit, overwrite") # If we want brand new calculation then folder name will be a new number
        # Issue is if they delete a folder locally but not on the cluster, we should ask if they want to delete and output the parameters from that folder too.
        with open("JupyterCommands.py", "a") as file:
            # Initialization(**kwargs).main_program()
            # file.write(f"Initialization(cif_file='{self.cif_file}',{(','.join('{0}={1!r}'.format(k, v) for k, v in kwargs.items()))}).main_program()\n")
            file.write(f"Initialization({kwargs}).main_program()\n")
        with open(folder + "/output_log.txt", "w") as file:
            file.write(f"{kwargs}")
        # return self

    def initialize_server(self, working_directory, server_name, ssh_key=None, password=None):
        """
        Sets up the connection parameters for a server. Does not actually do any interacting with the server, but
        is necessary for other functions to properly connect.

        Parameters
        ----------
        password: String. Specify password to use when connecting to the server
        working_directory: String. Specify the working directory of the server
        server_name: String. Specify the name of the server. user@host.ca:port
        ssh_key: Boolean or String. Specify True if keys are handled entirely by the server, otherwise provide file
            where the ssh key is located.

        Returns
        -------
        Parameters for server connection
        """

        self.working_directory = working_directory
        self.server_name = server_name
        if ssh_key is None:
            if password is None:
                password = getpass('Enter the password for %s: ' % self.server_name)
                self.server_connection = Connection(self.server_name, connect_kwargs={"password": password}, connect_timeout=20)
            else:
                self.server_connection = Connection(self.server_name, connect_kwargs={"password": password},connect_timeout=20)
        elif ssh_key is True:
            self.server_connection = Connection(self.server_name,connect_timeout=20)
        else:
            self.server_connection = Connection(self.server_name, connect_kwargs={"key_filename": ssh_key},connect_timeout=20)

    def submit_calculations(self, working_directory, server_name, ssh_key=None, password=None):
        """
        Puts the list of calculations onto the server, along with python program, then runs it.

        Returns
        -------
        Two files onto server, and job submission.
        """
        with open("JupyterCommands.py", "r") as file:
            print("Current list of calculations that will be submitted are: \n")
            for line in file:
                print(line)
            print("\n")
        self.initialize_server(working_directory, server_name, ssh_key, password)
        if self.server_connection is not None:
            with self.server_connection as c:
                c.put(self.cif_file, self.working_directory) # Upload cif file
                c.put('initialization.py', self.working_directory) # Upload program instructions
                c.put('JupyterCommands.py', self.working_directory) # Upload calculations to run

                # TODO: Remove jupytercommands from local server after successful upload
                with c.cd(self.working_directory):
                    #c.run('python -u initialization.py') #TODO: Give option for unbuffered. More direct, but maybe slower?
                    c.run('python initialization.py') # Ensure python on cluster
                    c.get(f"{self.working_directory}/JupyterCommands.py")  # Download failed calculations to run again
        else:
            print("No connection to server")


    def upload_file(self,filename,overwrite=False):
        """
        Allows user to upload a single file

        Parameters
        ----------
        filename: File to be uploaded
        overwrite: If file exists, do not overwrite. Currently non-functional.

        Returns
        -------
        File to server
        """
        if self.server_connection is not None:
            with self.server_connection as c: # This will open and close connection automatically
                c.put(filename, self.working_directory) # TODO: Check if file already exists
        else:
            print("No connection to server")

    def find_encoding(self):
        """
        Reads the two files generated on the server (initialization.py) and attempts to determine which encoding
        type is present. Then print out to user.

        Returns
        -------
        Outputs text to jupyter notebook
        """
        if self.server_connection is not None:
            with self.server_connection as c:
                c.get(self.working_directory + '/encoding_stdout')
                c.get(self.working_directory + '/encoding_stderr')
                with open("encoding_stdout", 'rb') as f:
                    data = f.read()  # or a chunk, f.read(1000000)
                encoding = chardet.detect(data).get("encoding")
                print("Standard Output in: " + encoding)
                with open("encoding_stderr", 'rb') as f:
                    data = f.read()  # or a chunk, f.read(1000000)
                encoding = chardet.detect(data).get("encoding")
                print("Standard Error in: " + encoding)
        else:
            print("No connection to server")

    def download_info(self,working_directory, server_name, ssh_key, password, do_hash=True):
        self.initialize_server(working_directory, server_name, ssh_key, password)
        if self.server_connection is not None:
            with self.server_connection as c:  # This will open and close connection automatically
                print("Starting download")
                start_time = time.perf_counter()
                # Put data collection script on server
                c.put('download_info.py', self.working_directory)
                with c.cd(self.working_directory):
                    c.run(f'python download_info.py {self.cif_file}') # Outputs file paths into a file
                    c.get(f"{self.working_directory}/download_{self.cif_file.partition('.')[0]}.txt")
                    # Go through all the paths in the file, create directory, then download
                    with open(f"download_{self.cif_file.partition('.')[0]}.txt", "r") as f:
                        for remote_path in f:
                            remote_path = remote_path.rstrip('\n')
                            print("Downloading: " + remote_path)
                            local_path = os.path.join("./",remote_path)
                            os.makedirs(os.path.dirname(local_path),exist_ok=True)
                            c.get(f"{self.working_directory}/{remote_path.strip()}",local_path)
                            
                end_time = time.perf_counter()
                elapsed_time = end_time - start_time
                print(f"Execution time: {elapsed_time:.4f} seconds")
                print("Download Complete")
        return

    def download_info2(self,working_directory, server_name, ssh_key, password, do_hash=True):
        """
        Creates a hash table to check if any change occurs since the last download.
        Will download all files that have changes and store them locally.
        For large systems (+30sec download times) it is roughly 2x faster to do hash table check then it is to download all files each time.
        It then converts them to HDF5 files.

        Parameters
        ----------
        do_hash: Controls whether to perform a hash, or to simply download all files in the DownloadFolder

        Returns
        -------
    `   A local folder containing all server folders with case name
        An hdf5 file
        """
        self.initialize_server(working_directory, server_name, ssh_key, password)
        download_path = Path(self.working_directory) / self.storage_directory
        print(download_path)
        if self.server_connection is not None:
            with self.server_connection as c:  # This will open and close connection automatically
                print("Starting download")
                start_time = time.perf_counter()

                c.put('download_info.py', str(download_path))  # Upload file to compile info on cluster
                with c.cd(download_path):
                    c.run(f'python download_info.py {self.cif_file}')

                # Make storage folder locally
                self.local_download_folder = Path(self.storage_directory) / "DownloadFolder"
                self.local_download_folder.mkdir(exist_ok=True)

                if do_hash:
                    # Make hash table
                    with open("hash_table.txt", "w") as hash_table:
                        for dirpath, dirnames, files in os.walk(self.storage_directory):
                            for file in files:
                                #s = f"{file} + md5({dirpath} + '/' + file"
                                s = file + md5(dirpath + "/" + file) # Note this is our md5 function to get contents
                                hash_value = hashlib.md5(s.encode()).hexdigest() # This uses general function to get filename in string
                                hash_table.write(hash_value)
                                # So we are hashing contents of file, then adding name to the front and hashing that string.
                                # Co_000.inm gives hash 1e56p (all identical .inm files will give the same hash however)
                                # Then we hash(Co_000.inm1e56p) and get a new hash
                                # This allows us to tell if a specific file has changed in contents or name.

                                #print("File" + file + " converted locally with hash " + hash_value)
                    c.put("hash_table.txt", str(download_path)) # Throw it onto server

                    # Go through the files in DownloadFolder and download whatever has been updated.
                    with c.cd(download_path):
                        c.run(f'find ~+ -type f | grep DownloadFolder > foldernames.txt')
                        c.get(f"{download_path}/foldernames.txt")

                        # On server check to see which files have been changed compared to the ones downloaded locally
                        c.put("check_file_modified.sh", str(download_path)) #TODO: Replace this with internal to remove download of shell scripts from Github
                        c.run('chmod +x check_file_modified.sh')
                        c.run('./check_file_modified.sh')
                        c.get(f"{download_path}/foldernames_updated.txt")

                        # Locally, sort through all the files and find the ones that we want
                        with open("foldernames_updated.txt", 'r') as f:
                            for file_location_server in f:
                                c.get(file_location_server.strip())
                                shutil.move(Path(file_location_server.strip()).name, os.path.join(self.local_download_folder,Path(file_location_server.strip()).name))
                else: # This will just download all files, without worrying about hash table. In case md5 doesn't exist on cluster
                    with c.cd(download_path):
                        c.run(f'find ~+ -type f | grep DownloadFolder > foldernames.txt') # Get path of files in DownloadFolder
                        c.get(f"{download_path}/foldernames.txt")
                        # Locally, sort through all the files and find the ones that we want
                        with open("foldernames.txt", 'r') as f:
                            for file_location_server in f:
                                c.get(file_location_server.strip())
                                shutil.move(Path(file_location_server.strip()).name,os.path.join(self.local_download_folder, Path(file_location_server.strip()).name)) # Move into storage folder

                self.convert_to_hdf5(self.local_download_folder)

                end_time = time.perf_counter()
                elapsed_time = end_time - start_time
                print(f"Execution time: {elapsed_time:.4f} seconds")
                print("Download Complete")
        else:
            print("No connection to server")
        return

    def convert_to_hdf5(self, storage_folder):
        """
        Converts desired parameters from text into an hdf5 file.

        Parameters
        ----------
        storage_folder: Path to the folder containing the downloaded files from the cluster.

        Returns
        -------
        An hdf5 file
        """
        # Just go through the parameters and create the dataset based on the name of each of the keys in the dictionary
        with open(Path(storage_folder) / f"{Path(storage_folder)}_parameter_info.json", 'r') as f:
            data_list = json.load(f)
            for i in range(len(data_list)):
                # print(data_list[i])
                case_name = data_list[i]["case_name"]
                case_mne = case_name.split('/')[1]
                #Remove the case name and only keep case number
                if case_name.count('/') == 1:
                    case_num = 'CASE_' + case_name.split('_')[1]
                    for key, value in data_list[i].items():
                        self.create_dataset(f"{case_num}/Base/{key}", data = value)
                else:
                    case_num = 'CASE_' + case_name.split('_')[1].split('/')[0]
                    save_key = case_name.split('_')[-1]
                    for key, value in data_list[i].items():
                        self.create_dataset(f"{case_num}/{save_key}/{key}", data = value)

                #Add Dos to the h5 file
                #Read in all dos and xpec data to numpy arrays
                for data_folder in Path(case_name).iterdir():
                    if data_folder.is_dir():
                        if str(data_folder).count('dos'):
                            #This is the dos folder
                            dos_opt = dict()
                            for data_set in Path(data_folder).iterdir():
                                if data_set.is_file() and str(data_set).count('ev'):
                                    #Load file into number array
                                    dos_mca = []
                                    #Determine atom case
                                    with open(data_set, 'r') as data_f:
                                        next(data_f)
                                        for dos_line in data_f:
                                            if dos_line.startswith('# ENERGY'):  #Headers
                                                dos_atom = []
                                                dos_name = []
                                                dos_header = dos_line.replace('# ENERGY', '0:Energy').split()
                                                for i in dos_header:
                                                    dos_atom.append(f"{int(i.split(':')[0]):03}")
                                                    dos_name.append((i.split(':')[1]).replace('-',''))
                                            elif dos_line.startswith('#'):
                                                continue
                                            else:
                                                dos_mca.append(dos_line.strip(' ').strip('\n').replace('    ', ' ').replace('   ', ' ').replace('  ', ' ').split(' '))
                                        for i in range(len(dos_name)):
                                            if "000" in dos_atom[i]:
                                                self.create_dataset(f"{case_num}/DOS/{dos_name[i]}", data = np.array(dos_mca, dtype = 'double').transpose()[i])  
                                            else:
                                                if dos_atom[i] not in dos_opt:
                                                    dos_opt[str(dos_atom[i])] = []
                                                self.create_dataset(f"{case_num}/DOS/{dos_name[i]}_{dos_atom[i]}", data = np.array(dos_mca, dtype = 'double').transpose()[i])
                                                dos_opt[str(dos_atom[i])].append(dos_name[i])
                            total_dos_opt = ''
                            for i in dos_opt:
                                #Turn the dictionary into a string
                                atom_dos_opt = ''
                                for j in dos_opt[i]:
                                    atom_dos_opt += j + ' '
                                total_dos_opt += f"{i:03}:{atom_dos_opt}"
                            self.create_dataset(f"{case_num}/DOS/Options", data = total_dos_opt)

  
                        elif str(data_folder).count('xspec'):
                            #This is the xspec folder
                            xspec_list = dict() #List to keep track of edges
                            for data_set in Path(data_folder).iterdir():
                                if data_set.is_file():
                                    #The name becomes the header
                                    xspec_file_parse = str(data_set).split('.')[0].split('_')
                                    xspec_type = xspec_file_parse[-1]
                                    xspec_name = xspec_file_parse[-3] + '_' + f"{int(xspec_file_parse[-2]):03}"
                                    atom_xspec = xspec_file_parse[-2]
                                    edge_xspec = xspec_file_parse[-3]
                                    #Load file into number array
                                    if atom_xspec not in xspec_list:
                                        xspec_list[atom_xspec] = []
                                    if edge_xspec not in xspec_list[atom_xspec]:
                                        xspec_list[atom_xspec].append(edge_xspec)
                                        if edge_xspec.count('2P'):
                                            xspec_list[atom_xspec].append("2PP")
                                    xspec_mca = []
                                    with open(data_set, 'r') as data_f:
                                        next(data_f)
                                        for xspec_line in data_f:
                                            xspec_mca.append(xspec_line.strip(' ').strip('\n').replace('    ', ' ').replace('   ', ' ').replace('  ', ' ').split(' '))

                                        self.create_dataset(f"{case_num}/XSPEC/{xspec_type}/Energy_{xspec_type}", data = np.array(xspec_mca, dtype = 'double').transpose()[0])    
                                        self.create_dataset(f"{case_num}/XSPEC/{xspec_type}/{xspec_name}_{xspec_type}", data = np.array(xspec_mca, dtype = 'double').transpose()[1])
                                        if xspec_name.count("2P"):
                                            self.create_dataset(f"{case_num}/XSPEC/{xspec_type}/{xspec_name.replace('2P', '2PP')}_{xspec_type}", data = np.array(xspec_mca, dtype = 'double').transpose()[1])
                            total_xspec_opt = ''
                            for i in xspec_list:
                                #Turn the dictionary into a string
                                atom_xspec_opt = ''
                                for j in xspec_list[i]:
                                    atom_xspec_opt += j + ' '
                                total_xspec_opt += f"{int(i):03}:{atom_xspec_opt}"
                            self.create_dataset(f"{case_num}/XSPEC/Options", data = total_xspec_opt)

                #After files are all parse, write binding energy
                if case_name.count('/') == 1:
                    with open(Path(case_name) / f"{Path(case_mne)}.scfc", 'r') as data_f:
                        #Find atom in xspec_list and get energy for matching orbitals
                        next(data_f)
                        for scfc_line in data_f:
                            if scfc_line.count('ATOM'):
                                atom_read = str(int(scfc_line.split('.')[0]))
                                continue
                            for xspec_edge in xspec_list[atom_read]:
                                if scfc_line.count(xspec_edge):
                                    #Write binding energy
                                    edge_binding = scfc_line.split('-')[1].split(' Ry')[0]
                                    edge_label = scfc_line.split(':')[1].replace(' ', '_').replace('2PP', '2PP_')
                                    self.create_dataset(f"{case_num}/XSPEC/{edge_label}", data = -float(edge_binding))
                    with open(Path(case_name) / f"{Path(case_mne)}.scf2", 'r') as data_f:
                        #Find atom in xspec_list and get energy for matching orbitals
                        next(data_f)
                        for scfc_line in data_f:
                            if scfc_line.count(':FER'):
                                fermi_engy = scfc_line.split()[-1]
                                break
                        self.create_dataset(f"{case_num}/XSPEC/fermi", data = float(fermi_engy))
                    with open(Path(case_name) / f"{Path(case_mne)}.struct", 'r') as data_f:
                        #Find atom in xspec_list and get energy for matching orbitals
                        next(data_f)
                        for struct_line in data_f:
                            if struct_line.count('ATOM '):
                                atom_name = f"{int(struct_line.split()[1].split(':')[0]):03}"
                            elif struct_line.count('MULT='):
                                atom_mult = struct_line.split('MULT=')[1].split()[0]
                                self.create_dataset(f"{case_num}/XSPEC/mult_{atom_name}", data = atom_mult)
                    
            

    def print_h5_structure(self):
        """
        Prints the entire h5 structure to terminal
        """
        with h5py.File(Path(self.storage_directory) / Path(self.cif_file).with_suffix(".h5"), 'r') as file:
            # for name in file:
            #    print(name)
            def printname(name):
                print(name)
            file.visit(printname)

    def create_dataset(self, dataset_name, **kwargs):
        """
        Creates a dataset in the hdf5 file. Will overwrite existing dataset.

        Parameters
        ----------
        dataset_name: Name of dataset to be created
        kwargs: Information to be stored in dataset

        Returns
        -------
        New dataset in hdf5 file
        """
        # Only creates a dataset of the information that is actually downloaded from the server. Needs to do that to convert to hdf5
        with h5py.File(Path(self.storage_directory) / Path(self.cif_file).with_suffix(".h5"), 'a') as h5_file: # Main file to store all info
            if dataset_name in h5_file.keys():
                del h5_file[dataset_name]
                h5_file.create_dataset(dataset_name, **kwargs)
            else:
                h5_file.create_dataset(dataset_name, **kwargs)

###################################################################################################################
### Helper Functions

def string_matching(s1, s2):
    return sorted(s1) == sorted(s2)

def file_exists(file_name):
    """
    Search if file exists in current directory

    Parameters
    ----------
    file_name: string

    Returns
    -------
    True if the file exists, False otherwise
    """
    if os.path.exists(file_name): # Check if path exists
        return os.path.isfile(file_name) # Check that path is a file and not a directory
    else:
        return False


def configure_xspec(start, end, edge):
    """
    Helper function to configure xspec parameters. Will be automated later.

    Parameters
    ----------
    start: First atom in the unit cell of a specific edge.
    end: Final atom in the unit cell of a specific edge.
    edge: The desired edge. ["1s","2s","2p","3s","3p","3d","4s","4p","4d","4f"]

    Returns
    -------
    Prints to terminal the xspec configuration.
    """
    # array
    array = ["1s","2s","2p","3s","3p","3d","4s","4p","4d","4f"]
    n_arr = [1,2,2,3,3,3,4,4,4,4]
    l_arr = [0,0,1,0,1,2,0,1,2,3]
    inside = ""
    for i in range(start,end+1):
        inside += str(i)+',"'+edge+'",'
    print("[" + inside + "]")


def md5(fname):
    """
    Function to help calculate the md5 hash of a file.
    """
    hash_md5 = hashlib.md5()
    with open(fname, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()

def run_terminal_command(args, silent=False):
    """
    Will run a command in terminal and return its output. Has built in error handling.

    Parameters
    ----------
    args: command line arguments to be run
    silent: boolean to determine if command should be printed to terminal.

    Returns
    -------
    stdout: return output from command
    exit(1): If error occurred, exit with error code
    """
    print(args)  # Print input commands for user to see in jupyter notebook
    # Some clusters have different encoding types and may need to be specified manually.
    # Common encoding includes UTF-8/16/32, ASCII
    command = subprocess.run(args, shell=True, capture_output=False, check=False, text=False)
    if not silent:
        print(command.stdout)  # Print output results for user
    return command.stdout

def make_new_working_folder(cif_file, storage_directory):
    """
    Creates a new folder, with a naming scheme of case_000 to case_999, incrementing based on previously existing files.

    Parameters
    ----------
    cif_file: name of the file to be created/appended to.
    storage_directory: name of the folder to be created/appended to.

    Returns
    -------
    A new folder properly named
    """
    cif_file_no_extension = Path(cif_file).stem # Remove the extension
    # Make the new folder with numerical name
    for i in range(0, 1000):
        if os.path.exists(f'./{storage_directory}/{cif_file_no_extension}_00{i}'):
            pass
        elif os.path.exists(f'./{storage_directory}/{cif_file_no_extension}_0{i}'):
            pass
        elif os.path.exists(f'./{storage_directory}/{cif_file_no_extension}_{i}'):
            pass
        else:
            if i < 10:
                folder_name = cif_file_no_extension + '_00' + str(i)
            elif i < 100:
                folder_name = cif_file_no_extension + '_0' + str(i)
            else:
                folder_name = cif_file_no_extension + '_' + str(i)
            path = Path(storage_directory) / folder_name
            os.makedirs(path, exist_ok=True)
            shutil.copy(cif_file, path) # Can also likely be a struct file?
            return path
    print("Have reached maximum number of files (1000 max). Make a new folder with original cif and start again.")
    sys.exit(1)

# H5 Data Storage Rough Structure
"""
Have a file with the name of the cif
f = h5py.File('Cif Name', 'a')

In the file we store the individual calculations as groups
grp = f.create_group('Cif_001')

# Make a dataset for each of the things that we care about
dset = grp.create_dataset('Binding Energy', data='f')

grp = f.create_group('Cif_002')
"""


#Configuration for loading data
WIEN2k=h5Config()
WIEN2k.key("CASE_{case:03d}",'case')
WIEN2k.sca_folder('XSPEC/ABS')
WIEN2k.sca_folder('XSPEC/EMIS')
WIEN2k.sca_folder('DOS')

#Classes for plotting DOS, including broadening for better visualization
class DOSLoader(Load1d):

    def load(self,config,filename,*args, pdos=[], gauss = 0.05,**kwargs,):
            #Count loads
            for k in args:
                j = len(self.data)
                for i in pdos:
                    pdos_case = i.split(':')[1] + '_' + i.split(':')[0]
                    sigma = gauss
                    Load1d.load(self,config,filename, 'Energy', pdos_case, k, **kwargs)
                    if sigma:
                        #Broaden the data
                        new_x = np.linspace(self.data[j][k].x_stream.min(), self.data[j][k].x_stream.max(), len(self.data[j][k].x_stream))
                        new_y = new_x
                        new_xx, new_yy = np.meshgrid(new_x,new_y)
                        new_z = 1/(sigma* np.sqrt(2 * np.pi)) * np.exp(-0.5 * ((new_xx - new_yy)/sigma) ** 2)
                        new_data = np.matmul(self.data[j][k].y_stream, new_z)

                        #normalize data
                        self.data[j][k].y_stream = new_data/np.sum(new_data)*np.sum(self.data[j][k].y_stream)
                        j += 1


    def plot(self,linewidth=2,xlabel='Energy [eV]',ylabel='PDOS [states/ev-atom]',ylabel_right='PDOS [states/ev-atom]',plot_width=900,plot_height=600,**kwargs):
            """
            Plot all data assosciated with class instance/object.

            Parameters
            ----------
            linewidth : int,optional
            title : string,optional
            xlabel : string,optional
            ylabel : string,optional
            ylabel_right : string,optional
            plot_height : int,optional
            plot_width : int,optional
            norm: boolean,optional
                Normalized plot output to [0,1]
            waterfall: float
                Normalizes plot output to [0,1] and applies offset specified
            kwargs
                all bokeh figure key-word arguments
            """
            Load1d.plot(self,linewidth=linewidth,xlabel=xlabel,ylabel=ylabel,ylabel_right=ylabel_right,plot_width=plot_width,plot_height=plot_height,**kwargs)

class XSPECLoader(Load1d):
    def load(self,config,filename, *args, type = None, edges = [], sum_spec = False, stretch = 1, beam_resol = None, core_life = None, life_scale = None, disorder = None, self_absorb = 0, **kwargs):
        #Assume that for sensible calculation the lenght and ranges of all spectra are the same.
        #We xan use the same broadening matrix for all
        sigma = np.array([])
        gamma = np.array([])
        spread = None
        Temp_XSPEC = Load1d()
        #Assume spacing is uniform
        space_energy = 0
        multiplicity_atom = dict()
        max_energy = 99999999
        min_energy = -99999999
        for k in args:
            k_start = k
            if sum_spec:
                j = 0
            else:
                j = len(self.data)
            j_start = j
            Fermi = 'XSPEC/fermi'
            Fermi_Engy = LoadBeamline()
            Fermi_Engy.load(config,filename,Fermi)
            for i in edges:
                #Load core binding energy
                Core_Elec = 'XSPEC/' + i.split(':')[2] + '_' + i.split(':')[1]
                Core_Engy = LoadBeamline()
                Core_Engy.load(config, filename, Core_Elec)
                #Load multiplicty
                mult_atom = 'XSPEC/mult_' + i.split(':')[1]
                Atom_Mult = LoadBeamline()
                Atom_Mult.load(config, filename, mult_atom)
                if i.count('2PP'):
                    multiplicity_atom[str(k)+str(j)] = Atom_Mult.data[0][0].y_stream[k]/3
                elif i.count('2P'):
                    multiplicity_atom[str(k)+str(j)] = Atom_Mult.data[0][0].y_stream[k]*2/3
                else:
                    multiplicity_atom[str(k)+str(j)] = Atom_Mult.data[0][0].y_stream[k]
                if i.split(':')[0].count(str(k)):
                    xspec_case = i.split(':')[2] + '_' + i.split(':')[1] + '_' + type
                else:
                    continue

                #Load at least one spectra
                if j == j_start:
                    Load1d.load(self,config,filename, 'Energy_' + type, xspec_case, k, **kwargs)
                    first_load = True
                    #Make new energy scale
                    temp_x = self.data[len(self.data)-1][k].x_stream*stretch
                    #Make a new uniform energy scale
                    #Make linespaces for broadening
                    new_x = np.linspace(temp_x.min(), temp_x.max(), len(temp_x))
                    new_y = new_x
                    new_xx, new_yy = np.meshgrid(new_x,new_y)
                    new_z = np.identity(len(self.data[len(self.data)-1][k].x_stream))
                    
                if core_life != None and life_scale != None and not np.size(gamma):
                    gamma = core_life+life_scale/100*(new_yy**2)
                    temp_z = 1/np.pi*(gamma/((new_xx-new_yy)**2 + gamma**2))
                    new_z = np.matmul(temp_z, new_z)                                                 

                if beam_resol != None and not np.size(sigma):
                    sigma = beam_resol*(Core_Engy.data[0][0].y_stream[k]*(-13.6) + Fermi_Engy.data[0][0].y_stream[k]*(13.6))/(new_yy+Core_Engy.data[0][0].y_stream[k]*(-13.6) + Fermi_Engy.data[0][0].y_stream[k]*(13.6))
                    temp_z = 1/(sigma*np.sqrt(2*np.pi))*np.exp(-0.5*((new_xx - new_yy)/sigma) ** 2)
                    if type == 'ABS':
                        new_z = new_z.transpose()
                    new_z = np.matmul(temp_z, new_z)

                if disorder != None and spread != None:
                    spread = disorder
                    temp_z = 1/(spread*np.sqrt(2*np.pi))*np.exp(-0.5*((new_xx - new_yy)/spread) ** 2)
                    new_z = np.matmul(temp_z, new_z)

                if sum_spec:
                    Temp_XSPEC.load(config,filename, 'Energy_'+ type, xspec_case, k, **kwargs)
                    #Replace energy scale
                    Temp_XSPEC.data[j][k].y_stream = np.interp(new_x, Temp_XSPEC.data[j][k].x_stream*stretch,Temp_XSPEC.data[j][k].y_stream)
                    Temp_XSPEC.data[j][k].x_stream = new_x*1
                    #Broaden with spectrometer resolution
                    new_data = np.matmul(Temp_XSPEC.data[j][k].y_stream, new_z)
                    Temp_XSPEC.data[j][k].y_stream = new_data/np.sum(new_data)*np.sum(Temp_XSPEC.data[j][k].y_stream)

                    if self_absorb:
                        Temp_XSPEC.data[j][k].y_stream = Temp_XSPEC.data[j][k].y_stream/(Temp_XSPEC.data[j][k].y_stream+self_absorb*Temp_XSPEC.data[j][k].y_stream.max())
                    #Shift data
                    Temp_XSPEC.data[j][k].x_stream += Core_Engy.data[0][0].y_stream[k]*(-13.6) + Fermi_Engy.data[0][0].y_stream[k]*(13.6)
                    if Temp_XSPEC.data[j][k].x_stream.min() > min_energy:
                        min_energy = round(Temp_XSPEC.data[j][k].x_stream.min(), 2)
                    if Temp_XSPEC.data[j][k].x_stream.max() < max_energy:
                        max_energy = round(Temp_XSPEC.data[j][k].x_stream.max(),2)
                    if (Temp_XSPEC.data[j][k].x_stream[1] - Temp_XSPEC.data[j][k].x_stream[0]) > space_energy:
                        space_energy = round(Temp_XSPEC.data[j][k].x_stream[1] - Temp_XSPEC.data[j][k].x_stream[0],2)
                    #Scale data
                    Temp_XSPEC.data[j][k].y_stream = Temp_XSPEC.data[j][k].y_stream*multiplicity_atom[str(k)+str(j)]
                
                else:
                    if j != j_start:
                        Load1d.load(self,config,filename, 'Energy_'+ type, xspec_case, k, **kwargs)
                    #Replace energy scale
                    self.data[j][k].y_stream = np.interp(new_x, self.data[j][k].x_stream*stretch,self.data[j][k].y_stream)
                    self.data[j][k].x_stream = new_x*1
                    #Broaden with spectrometer resolution
                    new_data = np.matmul(self.data[j][k].y_stream, new_z)
                    self.data[j][k].y_stream = new_data/np.sum(new_data)*np.sum(self.data[j][k].y_stream)

                    if self_absorb:
                        self.data[j][k].y_stream = self.data[j][k].y_stream/(self.data[j][k].y_stream+self_absorb*self.data[j][k].y_stream.max())
                    #Shift data
                    self.data[j][k].x_stream += Core_Engy.data[0][0].y_stream[k]*(-13.6) + Fermi_Engy.data[0][0].y_stream[k]*(13.6)
                    if self.data[j][k].x_stream.min() > min_energy:
                        min_energy = round(self.data[j][k].x_stream.min(), 2)
                    if self.data[j][k].x_stream.max() < max_energy:
                        max_energy = round(self.data[j][k].x_stream.max(),2)
                    if (self.data[j][k].x_stream[1] - self.data[j][k].x_stream[0]) > space_energy:
                        space_energy = round(self.data[j][k].x_stream[1] - self.data[j][k].x_stream[0],2)
                    #Scale data
                    self.data[j][k].y_stream = self.data[j][k].y_stream*multiplicity_atom[str(k)+str(j)]
                j += 1
                j_end = j

        #Sum of specfied
        if sum_spec:
            #Create added spectra by making dummy spectra
            for k in args:
                j = j_start
                while j < j_end:
                    #Max energy scale
                    new_x = np.linspace(min_energy, max_energy, round((max_energy-min_energy)/space_energy))
                    new_y = np.interp(new_x, Temp_XSPEC.data[j][k].x_stream, Temp_XSPEC.data[j][k].y_stream)
                    Temp_XSPEC.data[j][k].x_stream = new_x
                    Temp_XSPEC.data[j][k].y_stream = new_y
                    if first_load == True:
                        first_load = False
                        self.data[len(self.data)-1][k_start].x_stream = Temp_XSPEC.data[j][k].x_stream
                        self.data[len(self.data)-1][k_start].y_stream = Temp_XSPEC.data[j][k].y_stream
                    if first_load == False:
                        self.data[len(self.data)-1][k_start].y_stream += Temp_XSPEC.data[j][k].y_stream
                    j += 1


    def plot(self,linewidth=2,xlabel='Energy [eV]',ylabel='Intensity [Arb Units]',ylabel_right='Intensity [Arb Units]',plot_width=900,plot_height=600,**kwargs):
                """
                Plot all data assosciated with class instance/object.
    
                Parameters
                ----------
                linewidth : int,optional
                title : string,optional
                xlabel : string,optional
                ylabel : string,optional
                ylabel_right : string,optional
                plot_height : int,optional
                plot_width : int,optional
                norm: boolean,optional
                    Normalized plot output to [0,1]
                waterfall: float
                    Normalizes plot output to [0,1] and applies offset specified
                kwargs
                    all bokeh figure key-word arguments
                """
                Load1d.plot(self,linewidth=linewidth,xlabel=xlabel,ylabel=ylabel,ylabel_right=ylabel_right,plot_width=plot_width,plot_height=plot_height,**kwargs)