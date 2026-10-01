# Created: 02/06/2025 (June 2, 2025)

import os
import shutil
import subprocess
import re
import sys
from pathlib import Path
from tempfile import mkstemp
import traceback

# TODO: Create a function that uses the built in init to see what WIEN2k recommends for input parameters
# TODO: Figure how to replace gmax
# TODO: Create a logbook that keeps track of what commands were sent, and which file name they were sent to.
    # With logbook we should write to the file "CASE #: Failed", then overwrite it afterwards if it succeeded
# TODO: Make a try and catch case where we try a bunch of different encodings then specify that explicitly.
    # Right now we have commented out two aspects of the code that read the stdout to determine (such as complex)
# TODO: Give the user the option to upload their own job file instead of our own.
# TODO: Finish tasks
# TODO: Make a new job submission with only a single core that does the DOS and the Xtetra
# TODO: Think about cluster configuration. bash type shell, planc defaults to...
# TODO: MAke sure k-point convergence test uses a specific precision level

###################################################################################################################
"""
Updated Jan 7, 2026
Function interactions to show which main functions make use of which sub-functions

main_program()
    - change_directory()
        * get_current_folder_name()
    - convert_cif_to_struct()
        * run_terminal_command()
            $ check_error_files()
        * file_exists()
        * find_encoding()   # Only used if error
    - initialize_structure_auto()
        * run_terminal_command()
            $ check_error_files()
        * replace()
    - create_job_file()
        * job_file_script_no_header()
        * factors()
    - create_xspec_file()
        * xspec_file_script_no_header()
    - create_dos_file()
        * get_atomic_species()
            $ run_terminal_command()
                & check_error_files()
        * run_terminal_command()
            $ check_error_files()
    - submit_slurm_job()
        * run_terminal_command()
            $ check_error_files()
"""
###################################################################################################################
# Main Function

class Initialization:
    PeriodicTable = ['H', 'He', 'Li', 'Be', 'B', 'C', 'N', 'O', 'F', 'Ne', 'Na', 'Mg', 'Al', 'Si', 'P', 'S', 'Cl', 'Ar', 'K', 'Ca',
         'Sc', 'Ti', 'V', 'Cr', 'Mn', 'Fe', 'Co', 'Ni', 'Cu', 'Zn', 'Ga', 'Ge', 'As', 'Se', 'Br', 'Kr', 'Rb', 'Sr', 'Y',
         'Zr', 'Nb', 'Mo', 'Tc', 'Ru', 'Rh', 'Pd', 'Ag', 'Cd', 'In', 'Sn', 'Sb', 'Te', 'I', 'Xe', 'Cs', 'Ba', 'La',
         'Ce', 'Pr', 'Nd', 'Pm', 'Sm', 'Eu', 'Gd', 'Tb', 'Dy', 'Ho', 'Er', 'Tm', 'Yb', 'Lu', 'Hf', 'Ta', 'W', 'Re',
         'Os', 'Ir', 'Pt', 'Au', 'Hg', 'Tl', 'Pb', 'Bi', 'Po', 'At', 'Rn', 'Fr', 'Ra', 'Ac', 'Th', 'Pa', 'U', 'Np',
         'Pu', 'Am', 'Cm', 'Bk', 'Cf', 'Es', 'Fm', 'Md', 'No', 'Lr', 'Rf', 'Db', 'Sg', 'Bh', 'Hs', 'Mt', 'Ds', 'Rg',
         'Cn', 'Nh', 'Fl', 'Mc', 'Lv', 'Ts', 'Og']
    #edge_arr = ("1s" "2s" "2p" "3s" "3p" "3d" "4s" "4p" "4d" "4f")
    #n_arr = (1 2 2 3 3 3 4 4 4 4)
    #l_arr = (0 0 1 0 1 2 0 1 2 3)

    def __init__(self, user_input): # User input should be a dictionary with keys matching some or all of those provided below.

        # Flags will be True/False booleans, Options will be None/Value/True/False arguments

        # -h = help, -m = manual steps, -b = batch, -sp = spin polarized, -nodstart = new input for converged calcs,
        # -nokshift = unshifted kmesh, -nometal = reduce k-mesh, -hdlo = set HDLOs in lstart, -nohdlo = do not set HDLOs in lstart
        self.init_lapw_flags = {"-h":False, "-m":False, "-b":True, "-sp":False, "-nodstart":False, "-nokshift":False,
                                "-nometal":False, "-hdlo":False, "-nohdlo":False}

        # -f = filehead, -prec = precision, -red = reduced RMT by %, -vxc = functional (PBE), -fftfac = Enhancement factor of fft
        # -fft = sets grid to XYZ grid, -autofft = sets grid to -1 -1 -1, -ecut = energy separation (-6Ry), -rkmax = RKMAX
        # -lmax = LMAX (10), -lvns = LVNS_max, -gmax = GMAX, -fermit = use TEMP with smearing, fermits = use TEMPS with smearing
        # -numk = number of k-points in full BZ, -s = start with program in manual, -e = exit after program in manual
        self.init_lapw_options = {"-f":None, "-prec":2, "-red":None, "-vxc":None, "-fftfac":None, "-fft":None, "-autofft":False,
                                  "-ecut":None, "-rkmax":None, "-lmax":None, "-lvns":None, "-gmax":None, "-fermit":None,
                                  "-fermits":None, "-numk":None, "-s":None, "-e":None}

        # See slurm website for more info on these parameters
        # https://slurm.schedmd.com/sbatch.html
        self.slurm_options = {"--job-name":None, "--mail-user":None, "--mail-type":None, "--account":None, "--partition":None,
                              "--nodes":None, "--ntasks-per-node":None, "--mem":None, "--time":None,
                              "max-ntasks-per-node":32, "max-mem-per-cpu":3.9, "misc":[]}

        self.job_options = {"xspec":True,"resubmit":False,"scratch":"$SCRATCH"}

        self.WIEN2k_inputs = {"cif_file":"", "supercell": [], "position_shift": [0,0,0], "corehole_elements": {}, "corehole_amount": 1,
                              "e_range": (-10.0, 2.5, 4.0), "xspec_elements": {},
                              "accept_spacegroup":False,
                              "abs_range":(-10, 50),"emis_range":(-50, 10),"abs_delta":0.01,"emis_delta":0.01,
                              "split":0, "int1":0.5, "int2":0.5,
                              "dos_range": (-3, 3), "dos_delta": 0.002,
                              }

        self.workflow_parameters = {"workflowAction":None, "folder_name":""}

        # Update the default arguments with the incoming user set values
        print("\nStarting New Calculation Initialization...\n")
        print(user_input)
        self.init_lapw_flags.update((i, user_input[i]) for i in self.init_lapw_flags.keys() & user_input.keys())
        self.init_lapw_options.update((i, user_input[i]) for i in self.init_lapw_options.keys() & user_input.keys())
        self.slurm_options.update((i, user_input[i]) for i in self.slurm_options.keys() & user_input.keys())
        self.job_options.update((i, user_input[i]) for i in self.job_options.keys() & user_input.keys())
        self.WIEN2k_inputs.update((i, user_input[i]) for i in self.WIEN2k_inputs.keys() & user_input.keys())
        self.workflow_parameters.update((i, user_input[i]) for i in self.workflow_parameters.keys() & user_input.keys())

        # For initialization
        self.encoding_type = None # Does this need user input?
        self.errors = None # Does this need user input?
        # From get_parameters function
        self.number_of_atoms = None
        self.k_points = None
        self.case = get_current_folder_name()
        self.complex_calc = False
        self.gmax = None

        # TODO: Add more info about what each value is, and how it can be changed
        # TODO: Put all of the final self parameters into a text file to output to user.

    # Function that organizes the flow of the program
    def main_program(self):
        """
        This organizes the flow of the program and is the only thing that is actually run.
        Called from JupyterCommands.py, which will delete itself after running through all calculations.

        Returns
        -------
        Will initialize the structure and run through init_lapw, etc.
        Outputs xspec_export.sh, run.job, dos_export.sh.
        """
        if self.workflow_parameters["workflowAction"] == "resubmit":
            self.change_directory(self.workflow_parameters["folder_name"])
            # self.create_job_file()  # Creates a job file that is later run by the program to submit to slurm #TODO: FIX and turn back on
            self.submit_slurm_job()
            self.change_directory("../")
        else:
            self.change_directory(self.make_new_working_folder()) # Change into working directory (Case_000)
            self.convert_cif_to_struct()        # Uses WIEN2k to convert input cif file to a .struct
            if self.WIEN2k_inputs["accept_spacegroup"]:
                self.convert_p1_symmetry()
            self.initialize_structure_auto()    # Uses the batch command with WIEN2k v23 to auto generate inputs
            self.change_energy()
            print(self.get_atomic_species())
            # TODO: Have the option, where if no corehole elements are chosen then we run the ground state as normal.
            if self.WIEN2k_inputs["corehole_elements"] != {} and self.WIEN2k_inputs["supercell"] != []: # Up to this point we initialize the structure to get it in the right parameters etc.
                self.initialize_structure_core_hole() # Creates supercell and then sends it off core holes of each of the elements listed
            else: # Process for regular calculations. The corehole takes in different folder name inputs.
                self.create_job_file()              # Creates a job file that is later run by the program to submit to slurm
                self.create_xspec_file()            # Creates xspec file that is used by run.job to calculate XAS/XES
                self.create_dos_file()              # Crease a dos calculation file that is used by run.job to calculate Density of States
                self.submit_slurm_job()            # This will submit run.job to slurm scheduler TODO: Turn this back on
            self.change_directory("../../")        # Return out of working directory.

    # Functions interacting with WIEN2k
    def convert_cif_to_struct(self):
        """
        This checks if user gave a .struct or .cif in initialization.
        If .struct then nothing needs to be done.
        If .cif then uses WIEN2k built in command to convert .cif to .struct

        Returns
        -------
        Outputs a .struct file for later use in the program
        """
        # If the user decides to upload a .struct. Assume they have done setrmt, or chosen accurate rmt values
        if self.WIEN2k_inputs["cif_file"].endswith('.struct'):
            shutil.move(self.WIEN2k_inputs["cif_file"], self.case + ".struct") # Update name of provided cif file to Case_000.struct
            return

        # If the user decides to upload a .cif file.
        for file_name in os.listdir('.'): # Goes through all files in the directory
            if file_name.endswith('.cif'): # Will convert the first cif file it finds. User can only have 1 cif in a folder for accurate parsing
                if file_name == self.case+".cif": # If properly named cif file is found, break
                    break
                else:
                    shutil.move(file_name, self.case+".cif") # Update name of provided cif file to Case_000.cif
                    break

        # Now that cif file is in a properly named scheme
        if file_exists(self.case+".cif"):
            # Since this is first command in main_program() it should always run first.
            # Thus, it will be here that we discover any encoding issues, or issues with WIEN2k installation
            try: # TODO: Make this a better check of encoding??
                self.run_terminal_command('x cif2struct')
            except:
                print("Error converting cif: Either WIEN2k command could not be found, or encoding error.")
                print("If encoding error please run find_encoding() in the jupyter notebook.")
                find_encoding('x cif2struct') # Writes bytes to a file that can be accessed in notebook and encoding found
                # exit(1)
            self.run_terminal_command('setrmt') # This sets the rmt values before saving as new struct. Might be irrelevant with init_lapw
            self.run_terminal_command(f'cp {self.case}.struct_setrmt {self.case}.struct') # Copy rmt values into .struct
        else:
            print("No cif structure found")
            exit(1)

    def convert_p1_symmetry(self):
        for j in range(2): # Run through entire process 2 times to ensure all spacegroups are accepted
            for i in range(3): # Run through nearest neighbours 3 times, and use the found structure
                line_count = 0
                self.run_terminal_command("echo 3 | x nn")
                with open(self.case+".struct_nn","r") as file:
                    for line in file:
                        line_count +=1
                if line_count > 1:
                    shutil.copy(self.case+".struct_nn", self.case+".struct")
            self.run_terminal_command("x sgroup") # Accepts the spacegroup found
            shutil.copy(self.case + ".struct_sgroup", self.case + ".struct")
            self.run_terminal_command("x symmetry") # Accept the symmetry operations
            shutil.copy(self.case + ".struct_st", self.case + ".struct")

    def separate_atom(self, atom_position):
        """

        Parameters
        ----------
        atom_position

        Returns
        -------
        atom_position: returns the value of the new atom position that the core electron needs to be removed from.

        """
        # After supercell the structure will be in a weird format. Convert it to something that is consistent everytime
        for i in range(3):  # Run through nearest neighbours 3 times, and use the found structure
            line_count = 0
            self.run_terminal_command("echo 3 | x nn")
            with open(self.case + ".struct_nn", "r") as file:
                for line in file:
                    line_count += 1
            if line_count > 1:
                shutil.copy(self.case + ".struct_nn", self.case + ".struct")
        self.run_terminal_command("x sgroup")  # Do not accept the spacegroup found or it will reduce the unit cell
        self.run_terminal_command("x symmetry")  # Accept the symmetry operations
        shutil.copy(self.case + ".struct_st", self.case + ".struct") # Needed in order to get mult and ATOM properly

        # Edit the struct file
        with open(self.case+".struct", "r") as file:
            struct_lines = file.readlines() # Store file in memory to later write it back to output

        # STEP 1: Convert the multiplicity down a step and replace it in the file. KEEP SPACES IDENTICAL
        # This gets the line number and the contents of that line in a tuple
        MULT_line = [(num,line) for num, line in enumerate(struct_lines) if "MULT=" in line]

        # Find the decimal value for MULT, then decrement that value if it is greater than 1
        # This is the case where we need to split off an atom
        MULT_value = int(re.search(r"\d+", MULT_line[atom_position-1][1]).group())

        if MULT_value == 10: # special condition where a space needs to be added in front of 9 to pad the 10->09 conversion
            new_MULT_line = re.sub(r"\d+", lambda m: " " + str(int(m.group()) - 1) if int(m.group()) > 1 else str(1), MULT_line[atom_position - 1][1], count=1)
        elif MULT_value > 1: # Default case where we need to replace the value
            new_MULT_line = re.sub(r"\d+", lambda m: str(int(m.group()) - 1) if int(m.group()) > 1 else str(1),MULT_line[atom_position - 1][1], count=1)
        elif MULT_value == 1: # This is the case where it is already mult 1, so we still have to move it to the end of the file for the rest to work properly.
            #TODO: Fix this so that it moves the atom to the end of the file.
            exit(1)
        else: # This should never be hit, means it found a negative or non-existent mult value
            exit(1)

        MULT_value = re.search(r"\d+", new_MULT_line).group()
        struct_lines[MULT_line[atom_position - 1][0]] = new_MULT_line

        #STEP 2: Take the last atom in the equivalent atoms and move it to a unique position

        NPT_line = [(num, line) for num, line in enumerate(struct_lines) if "NPT=" in line]
        temp_atom_coords = struct_lines[int(NPT_line[atom_position-1][0]) - 1 : int(NPT_line[atom_position-1][0]) + 4] # Gets the line before/after NPT to get the atom for movement

        ATOM_line = [(num, line) for num, line in enumerate(struct_lines) if "ATOM" in line]
        padding_width = 8 - len(str(len(ATOM_line)+1)) # This is offset from start before : is reached in line
        right_side_coords = temp_atom_coords[0].split(":")[1] # Split to get just the right side
        new_ATOM_line = f"{'ATOM':<{padding_width}}{len(ATOM_line)+1}:{right_side_coords}" # Make a new line with increased atom number. Proper width of 8 between start and :

        SYMMETRY_line = [num for num, line in enumerate(struct_lines) if "NUMBER OF SYMMETRY OPERATIONS" in line] # This is where we insert the new atom

        struct_lines.insert(int(SYMMETRY_line[0]),new_ATOM_line)

        #STEP 3: Add in a Mult = 1 for the new atom
        new_MULT_line = re.sub(r"\d+", lambda m: str(1), MULT_line[atom_position - 1][1], count=1)
        struct_lines.insert(int(SYMMETRY_line[0]+1), new_MULT_line)

        #STEP 4: Copy the element while updating atom name to make it unique

        if len(ATOM_line)+1 > 9:
            temp_atom_coords[1] = temp_atom_coords[1][:2] + str(len(ATOM_line)+1) + temp_atom_coords[1][4:]
        else:
            temp_atom_coords[1] = temp_atom_coords[1][:2] + str(len(ATOM_line)+1) + temp_atom_coords[1][3:]

        struct_lines.insert(int(SYMMETRY_line[0]+2), temp_atom_coords[1]) # Replace updated atom name

        #STEP 5: Copy ROT MATRIX

        struct_lines.insert(int(SYMMETRY_line[0]+3), temp_atom_coords[2])  # Replace updated rot matrix
        struct_lines.insert(int(SYMMETRY_line[0]+4), temp_atom_coords[3])  # Replace updated rot matrix
        struct_lines.insert(int(SYMMETRY_line[0]+5), temp_atom_coords[4])  # Replace updated rot matrix

        #STEP 6: Remove the atom from its original position
        struct_lines.pop(int(NPT_line[atom_position-1][0]) - 1) # This is the line 1 above the NPT for our selected atom.

        #STEP 7: Update inequivalent atoms at top of file
        struct_lines[1] = re.sub(r"\d+", lambda m: str(int(m.group()) + 1), struct_lines[1], count=1)

        # FINAL STEP: Rewrite the output .struct file
        # Update the struct file with our changes
        with open(self.case+".struct", "w") as file:
            file.writelines(struct_lines)
        # convert_p1_symmetry afterward
        return atom_position

    def remove_electron(self,occupation):
        new_occupation = decrease_third_value(occupation, self.WIEN2k_inputs["corehole_amount"])
        # Since we know the removed atom is always in the last position, then we can search reverse order for first
        # instance of the occupation of that edge. Hardcoded in initialize_structure_core_hole
        with open(f'{self.case}.inc', 'r') as file:
            lines = file.readlines()
        lines.reverse()
        for i, line in enumerate(lines):
            if occupation in line:
                lines[i] = line.replace(occupation, new_occupation)
                break
        lines.reverse()
        with open(f'{self.case}.inc', 'w') as file:
            file.writelines(lines)
        return

    def add_background_charge(self):
        originalMix = "MSR1   0.0   YES"
        replace_mixer = f"MSR1  -{self.WIEN2k_inputs['corehole_amount']}   YES"
        replace(self.case + ".inm", originalMix, replace_mixer)
        return

    def change_energy(self):
        # Update case.in1_st to increase energy range
        # TODO: Monitor if this has a significant impact on computation time
            # If yes then do it after convergence and rerun scf cycle again with increased energy range. lapw1 and lapw2 -qtl
        try:
            self.run_terminal_command('cp ' + self.case + '.in1 ' + self.case + '.in1_xspec' )
        except:
            self.run_terminal_command('cp ' + self.case + '.in1c ' + self.case + '.in1c_xspec' )

        default_energy = "4   -9.0       1.5"
        replace_energy = f"4   {self.WIEN2k_inputs['e_range'][0]}       {self.WIEN2k_inputs['e_range'][1]}"
        final_energy = f"4   {self.WIEN2k_inputs['e_range'][0]}       {self.WIEN2k_inputs['e_range'][2]}"

        try:
            replace(self.case + ".in1", default_energy, replace_energy)
        except:
            replace(self.case + ".in1c", default_energy, replace_energy)

        try:
            replace(self.case + ".in1_xspec", default_energy, final_energy)
        except:
            replace(self.case + ".in1c_xspec", default_energy, final_energy)


    def prepare_input_files(self):
        # This is the prepare input files button from Wien2k
        shutil.copy(self.case+".in0_st", self.case+".in0") # Copy .in0 file
        in2_files = [self.case+".in2_ls", self.case+".in2_sy"]
        if self.complex_calc: # files end with a c to denote complex
            shutil.copy(self.case + ".in1_st", self.case + ".in1c")
            # Concatinate the two in2 files
            with open(self.case + ".in2c", 'wb') as dst:
                for file in in2_files:
                    with open(file, 'rb') as src:
                        shutil.copyfileobj(src, dst)

        else: # These files do not have the c in the name
            shutil.copy(self.case + ".in1_st", self.case + ".in1")
            # Concatinate the two in2 files
            with open(self.case + ".in2", 'wb') as dst:
                for file in in2_files:
                    with open(file, 'rb') as src:
                        shutil.copyfileobj(src, dst)

        shutil.copy(self.case + ".inc_st", self.case + ".inc")
        shutil.copy(self.case + ".inm_st", self.case + ".inm")
        shutil.copy(self.case + ".inq_st", self.case + ".inq")

    def get_parameters(self, initialization):
        # These parameters should only be used for the initialization and creating of structure. These are not saved afterwards
        # New final parameters are collected by the download info to ensure that there is no external change errors
        # Get input parameters provided from the terminal output of the init_lapw command
        # TODO: Check if stopping print to notebook will impact this search
        # TODO: Turn this into a dictionary
        # TODO: Make this search through the files rather than initialization output...
        for line in initialization.splitlines():
            if "SPACE GROUP DOES NOT CONTAIN INVERSION" in line: # Is this the best check for complex calcs?
                self.complex_calc = True
            elif "set RKmax" in line:
                self.rkmax = line.split()[-1]
            elif "set GMAX" in line:
                self.gmax = line.split()[-1]
            elif "k-points generated" in line:
                self.k_points = line.split()[0] # This is k-mesh generated lattice
            elif "Atoms found:" in line:
                self.number_of_atoms = line.split()[0]

    def initialize_structure_auto(self):
        """
        Performs init_lapw to generate the structure inputs to be ready for job submission.
        Makes use of the build in command to automatically generate rkmax, kpoints, etc. unless these are specifically specified.

        Returns
        -------
        Generates list of files for WIEN2k
        """
        # TODO: -h and -m break the thing. idk why.
        initialization_command = 'init_lapw'
        # Check if they requested the help flag
        if self.init_lapw_flags["-h"] is True:
            initialization_command += ' -h'
            initialization = self.run_terminal_command(f'{initialization_command}')
            exit()
        # Check if they opted to do it manually
        elif self.init_lapw_flags["-m"] is True:
            initialization_command += ' -m'
            initialization = self.run_terminal_command(f'{initialization_command}')
        # Go through the batch submission with all selected options
        else:
            # Add the flags (spin polarized etc.)
            for key, value in self.init_lapw_flags.items():
                if value is True:
                    initialization_command += ' ' + key
            # Add the options and the values (rkmax etc.)
            for key, value in self.init_lapw_options.items():
                if value not in (None, False):
                    if key == '-autofft':
                        initialization_command += ' ' + key
                    elif key == '-fft':
                        initialization_command += ' ' + key + ' ' + str(value[0]) + ' ' + str(value[1]) + ' ' + str(value[2])
                    else:
                        initialization_command += ' ' + key + ' ' + str(value)
            initialization = self.run_terminal_command(f'{initialization_command}')
        self.get_parameters(initialization)
        return initialization

    def initialize_structure_core_hole(self):
        # Will make a corehole on a specific atom and of a supercell that was chosen
        # We will make the list of coreholes externally to keep all the files seperate and flow easier for file management

        # First make a supercell to copy into the other positions
        self.run_terminal_command(f"{{ echo '{self.case + '.struct'}'; echo {self.WIEN2k_inputs['supercell'][0]}; echo {self.WIEN2k_inputs['supercell'][1]}; "
                                  f"echo {self.WIEN2k_inputs['supercell'][2]}; echo {self.WIEN2k_inputs['position_shift'][0]}; echo {self.WIEN2k_inputs['position_shift'][1]}; "
                                  f"echo {self.WIEN2k_inputs['position_shift'][2]}; echo; echo 0; echo 0; echo 0; }} | x supercell")

        electron_config_edges = {"1S": "1,-1,2               ( N,KAPPA,OCCUP)",
                                 "2S": "2,-1,2               ( N,KAPPA,OCCUP)",
                                 "2P*":"2, 1,2               ( N,KAPPA,OCCUP)",
                                 "2P": "2,-2,4               ( N,KAPPA,OCCUP)",
                                 } # TODO: Update this to be the full range
        # This search is looking through the unit cell, not the supercell.
        for element, positions in self.get_atomic_species().items(): # Go through structure and find the elements, and their positions.
            for edge in electron_config_edges: # Search if user input an edge described above
                if edge in self.WIEN2k_inputs["corehole_elements"].keys(): # If edge is found
                    for element_index in range(len(self.WIEN2k_inputs["corehole_elements"][edge])): # For each of the elements that are specified by that edge
                        # print("These are the elements "+ str(self.WIEN2k_inputs["corehole_elements"][edge][element_index]) +" that go into edge " + edge)
                        if element in self.WIEN2k_inputs["corehole_elements"][edge][element_index]: # If the element is in our list of actual elements, then make a folder
                            for position in positions:
                                new_folder = self.case + "_" + element + "_" + edge + "_atom" + str(position)
                                os.makedirs(new_folder, exist_ok=True)
                                shutil.copy(self.case + "_super.struct", new_folder + '/' + new_folder + ".struct")
                                self.change_directory(new_folder) # Here is where we work with each structure folder and use the supercell
                                self.case = new_folder
                                self.slurm_options["--job-name"] = self.case
                                self.separate_atom(position) # This removes the atom from its original position and moves to end of file
                                self.convert_p1_symmetry() # Accepts the found space ground and symmetry. May cause issues if the unit cell is reduced
                                self.initialize_structure_auto() # This creates all the files needed for us to edit, with the user parameters specified
                                self.remove_electron(electron_config_edges[edge]) # Remove an electron that matches the occupation found in the orbitals above
                                self.add_background_charge() # Remove electron from background charge
                                self.change_energy() # Expand the range for the xspec calculations
                                self.create_job_file()  # Creates a job file that is later run by the program to submit to slurm
                                self.create_xspec_file(edge = edge, element = element)  # Creates xspec file that is used by run.job to calculate XAS/XES
                                self.create_dos_file()  # Crease a dos calculation file that is used by run.job to calculate Density of States
                                self.submit_slurm_job()  # This will submit run.job to slurm scheduler TODO: Turn this back on
                                self.change_directory("../") # Return back to original directory to get other core holes
        return

    ###################################################################################################################
    # Creating Shell Script Files

    def get_atomic_species(self):
        """
        Gets all atomic elements and puts them in a dictionary. {'Element':[Site1, Site2, etc.]}

        Returns
        -------
        A dictionary containing all the atomic species and their position in WIEN2k
        """
        # Search through terminal output and get the first two characters from lines with 'NPT=' and store in file
        self.run_terminal_command(f'grep "NPT=" {self.case}.struct | cut -c 1-2 > {self.case}.atomic_species')
        # Create empty dictionary and counter so we know which WIEN2k site in the list we are on
        atomic_species = {}
        counter = 1
        with open(self.case + ".atomic_species", "r") as file:
            for line in file:
                # For each site, if element doesn't exist then make new list in dictionary, otherwise append current site position
                atomic_species.setdefault(line.split()[0],[]).append(counter)
                counter += 1
        return atomic_species

    def create_dos_file(self):
        """
        Creates a .sh script that will be run to generate the density of states after job submission completes successfully.

        Returns
        -------
        A dos_export.sh file
        """
        with open("dos_export.sh", "w") as dos:
            dos.write("#!/bin/bash\n")
            dos.write("set -e\n")
            dos.write("#setopt KSH_ARRAYS\n")
            dos.write(f'CASE_NAME={self.case}\n')
            if self.init_lapw_flags["-sp"]:
                dos.write('SPIN_POLAR="True"\n')
            else:
                dos.write('SPIN_POLAR="False"\n')
            dos.write('EXPORT_DIR="${CASE_NAME}_dos"\n')
            dos.write('DOS_CASES_PER_CALL=40\n')
            dos.write(f'DOS_RANGE=({self.WIEN2k_inputs["dos_range"][0]} {self.WIEN2k_inputs["dos_range"][1]})\n')
            dos.write(f'DOS_DELTA={self.WIEN2k_inputs["dos_delta"]}\n')
            dos.write(dos_file_script_no_header())
        os.system('chmod +x dos_export.sh')

    def create_job_file(self):
        """
        Creates a job file that will be submitted to slurm. Needs user parameters to run properly.
        Contains options to perform auto-resubmission, as well as different scf types.
        Runs both the dos.sh and xspec.sh scripts after job is successful.

        Returns
        -------
        A run.job file containing slurm information.
        """
        # TODO: Find way to let them use entire job file if they so desire
        # TODO: Have argument that lets user use SBATCH only their commands

        # First we need to determine the allocation requirements
        if self.slurm_options["--ntasks-per-node"] and self.slurm_options["--nodes"] is not None:
            pass
        else:
            # Equation to roughly determine how many tasks a program should have TODO: Update equation as necessary
            # Based on the number of atoms and the rkmax value of the system.
            #ntasks_goal = int(1.2 ** float(self.rkmax) * int(self.number_of_atoms) ** 0.45 - 1.5)
            ntasks_goal = int((1.2 ** float(self.rkmax)) * (int(self.number_of_atoms) ** 0.45) * (int(self.k_points) ** 0.20) - 15)
            ntasks = 1
            self.slurm_options["--nodes"] = 1
            print("Original ntasks to calculate: " + str(ntasks_goal))
            # Figure out how many nodes are required to get the goal below the threshold of max cpu per node
            # Divides and then rounds up the goal until it is lower than max-ntasks-per-node
            ntasks_goal_per_node = int(-(-ntasks_goal // self.slurm_options["--nodes"]))
            while ntasks_goal_per_node >= int(self.slurm_options["max-ntasks-per-node"]):
                self.slurm_options["--nodes"] += 1
                ntasks_goal_per_node = int(-(-ntasks_goal // self.slurm_options["--nodes"]))
                #print(-(-ntasks_goal // self.slurm_options["--nodes"]))

            factored_k_points = sorted(factors(int(self.k_points)))
            print("Factors of k-points: " + str(factored_k_points))

            # Find the number of requested nodes that is closest to a divisible number of k-points
            node_temp = 1
            for i in range(len(factored_k_points) - 1):
                if factored_k_points[i] <= self.slurm_options["--nodes"]:
                    if abs(factored_k_points[i] - self.slurm_options["--nodes"]) < abs(factored_k_points[i + 1] - self.slurm_options["--nodes"]):
                        node_temp = factored_k_points[i]
                    else:
                        node_temp = factored_k_points[i + 1]
            self.slurm_options["--nodes"] = node_temp

            # Update our goal of ntasks-per-node based oun our newly found nodes
            ntasks_goal_per_node = int(-(-ntasks_goal // self.slurm_options["--nodes"]))

            # Find the new number of k-points per node and the factors
            if int(self.k_points) % int(self.slurm_options["--nodes"]) != 0:
                print("The selection algorithm messed up and the number of tasks is not perfect.")
            factored_k_points = sorted(factors(int(self.k_points) // int(self.slurm_options["--nodes"])))

            # Find the number of tasks that matches closest with our goal, but still a factor of k-points
            for i in range(len(factored_k_points) - 1):
                if factored_k_points[i] <= ntasks_goal_per_node and factored_k_points[i + 1] <= int(self.slurm_options["max-ntasks-per-node"]):
                    if abs(factored_k_points[i] - ntasks_goal_per_node) < abs(factored_k_points[i + 1] - ntasks_goal_per_node):
                        ntasks = factored_k_points[i]
                    else:
                        ntasks = factored_k_points[i + 1]
            self.slurm_options["--ntasks-per-node"] = ntasks

            # Check if we are requesting more nodes that tasks-per-node. Means we have it backwards. (edge cases of limited k-point factors)
            if int(self.slurm_options["--ntasks-per-node"]) < int(self.slurm_options["--nodes"]) <= int(self.slurm_options["max-ntasks-per-node"]):
                self.slurm_options["--ntasks-per-node"], self.slurm_options["--nodes"] = self.slurm_options["--nodes"], self.slurm_options["--ntasks-per-node"]

            print("Our final values are " + str(self.slurm_options["--nodes"]) + " nodes and " + str(self.slurm_options["--ntasks-per-node"]) + " tasks")


        # Now to set the memory and the time components
        if self.slurm_options["--mem"] is None:
            self.slurm_options["--mem"] = str(round(float(self.slurm_options["max-mem-per-cpu"]) * int(self.slurm_options["--ntasks-per-node"]))) + "G"

        if self.slurm_options["--time"] is None:
            self.slurm_options["--time"] = "24:00:00"

        if self.slurm_options["--job-name"] is None:
            self.slurm_options["--job-name"] = self.case

        # Write the parameters to the run.job program
        with open("run.job", 'w') as job:
            job.write(f"#!/bin/bash\n") # Header
            job.write(f'#SBATCH --get-user-env\n')
            for key, value in self.slurm_options.items():
                if value is not None: # User input a value here
                    if key == "misc":
                        if isinstance(value, list):
                            for i in range(len(value)):
                                job.write(f"#SBATCH {value[i]}\n")
                        else:
                            print("WARNING: misc parameter is formatted incorrectly. Ensure it is a list")
                    elif key == "max-ntasks-per-node" or key == "max-mem-per-cpu":
                        pass
                    else:
                        job.write(f"#SBATCH {key}={value}\n")
                else: # value is none, so we need to choose it ourselves
                    print("No value given for " + key)

            #TODO: Update the WIEN2k commands
            #TODO: Find out why the Spin Polar calcs are not going through
            if self.init_lapw_flags["-sp"]:
                job.write('scf_type="Spin_Polar"\n')
            else:
                job.write('scf_type="Basic"\n')
            job.write(f'xspec="{self.job_options["xspec"]}"\n')
            job.write(f'resubmit="{self.job_options["resubmit"]}"\n')
            job.write(f'export SCRATCH={self.job_options["scratch"]}\n')
            job.write(f'CASE_NAME="{self.case}"\n')
            job.write(job_file_script_no_header())

        with open("run.job", "r") as job:
            for i in range(15):
                print(job.readline().strip())

    def create_xspec_file(self, edge = None, element = None):
        """
        Creates a .sh script that will be run to generate the x-ray spectra after job submission completes successfully.

        Returns
        -------
        An xspec_export.sh file.
        """
        with open("xspec_export.sh", 'w') as f:
            f.write(f"#!/bin/bash\n")  # Header
            f.write(f"set -e\n")
            f.write(f'CASE_NAME="{self.case}"\n')

            if self.init_lapw_flags["-sp"]:
                f.write('SPIN_POLAR="True"\n')
            else:
                f.write('SPIN_POLAR="False"\n')

            # KEY is the orbital, 1s, 2p etc. VALUE is the element C, N, O etc.
            atomic_species = self.get_atomic_species()
            # For the orbital 1s, get all atom elements
            not_present = ""

            if edge is not None and element is not None: # Case where we only want a single xspec that contains the corehole
                atoms = f"ATOMS_{edge}=({atomic_species[element][-1]} )" # Gets last atom number of that specified element, for the specified edge
                f.write(f"{atoms}\n")
            else: # This is the case with no corehole calcs
                for orbital, atom_list in self.WIEN2k_inputs["xspec_elements"].items():
                    atoms = f"ATOMS_{orbital}=("
                    atoms_middle = ""
                    for atom in atom_list:
                        # For each element check if present, but print only once at end
                        if atom not in atomic_species:
                            not_present += f"{atom}, "
                        else:
                            # For each element, get the individual atomic site position
                            for i in range(len(atomic_species[atom])):
                                atoms_middle += f"{atomic_species[atom][i]} "
                    atoms += f"{atoms_middle})"
                    if atoms_middle != "": # In case someone puts a new edge that doesn't exist
                        f.write(f"{atoms}\n")

            if not_present != "":
                print(f"WARNING: Xspec Elements {not_present} not in {atomic_species}")

            f.write(f'ABS_RANGE=({self.WIEN2k_inputs["abs_range"][0]} {self.WIEN2k_inputs["abs_range"][1]})\n')
            f.write(f'EMIS_RANGE=({self.WIEN2k_inputs["emis_range"][0]} {self.WIEN2k_inputs["emis_range"][1]})\n')
            f.write(f'ABS_Delta={self.WIEN2k_inputs["abs_delta"]}\n')
            f.write(f'EMIS_Delta={self.WIEN2k_inputs["emis_delta"]}\n')
            f.write(f'SPLIT={self.WIEN2k_inputs["split"]}\n')
            f.write(f'INT1={self.WIEN2k_inputs["int1"]}\n')
            f.write(f'INT2={self.WIEN2k_inputs["int2"]}\n')

            #This deals with the naming scheme for the corehole atoms
            # Can be put back in the no_header file, but this allows for access to change file inputs and outputs later
            f.write('##########\n')
            f.write('# File naming\n')
            f.write('EXPORT_DIR="${CASE_NAME}_xspec"\n')
            f.write('# !atom! is the atom number\n')
            if self.WIEN2k_inputs["corehole_elements"] != {}:
                f.write('ABS_FILE_TEMPLATE="${CASE_NAME}_!edge!_!atom!_ABS_CH"\n')
                f.write('EMIS_FILE_TEMPLATE="${CASE_NAME}_!edge!_!atom!_EMIS_CH"\n')
            else:
                f.write('ABS_FILE_TEMPLATE="${CASE_NAME}_!edge!_!atom!_ABS"\n')
                f.write('EMIS_FILE_TEMPLATE="${CASE_NAME}_!edge!_!atom!_EMIS"\n')
            f.write('BINDING_FILE="${CASE_NAME}_BEs"\n')
            f.write('FERMI_FILE="${CASE_NAME}_Fermi"\n')
            f.write('#####################################################\n')

            f.write(xspec_file_script_no_header())
        os.system('chmod +x xspec_export.sh')
        return

    ###################################################################################################################
    # Helper Functions
    def change_directory(self, directory):
        """
        Changes current working directory to given directory.

        Parameters
        ----------
        directory: string of directory that we want to go to

        Returns
        -------
        Changes self.case to the current folder name
        """
        os.chdir(directory)
        self.case = get_current_folder_name()

    def make_new_working_folder(self):
        match self.workflow_parameters["workflowAction"]:
            case "create":
                os.makedirs(self.workflow_parameters["folder_name"], exist_ok=False)
                shutil.copy(self.WIEN2k_inputs["cif_file"], self.workflow_parameters["folder_name"])
                print("New working folder created in " + self.workflow_parameters["folder_name"])
            case "overwrite":
                print("WARNING: Overwriting existing working directory in " + self.workflow_parameters["folder_name"])
                try:
                    shutil.rmtree(self.workflow_parameters["folder_name"])
                except FileNotFoundError: # If the user decides to delete a folder from the server manually
                    pass
                os.makedirs(self.workflow_parameters["folder_name"], exist_ok=True)
                shutil.copy(self.WIEN2k_inputs["cif_file"], self.workflow_parameters["folder_name"])
        return self.workflow_parameters["folder_name"]

    def submit_slurm_job(self):
        """
        Just a command that submits run.job to slurm.
        """
        #self.run_terminal_command(f'sbatch {self.case}.job')
        self.run_terminal_command(f'sbatch run.job')
        return

    def run_terminal_command(self, args, silent=False):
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
        if self.encoding_type is not None:
            # shell = True allows to pass commands as single string and run it similar to a regular terminal command. Can cause security issues
            # capture_output lets us use stdout and stderr and give it to user in jupyter notebook
            # check is an error handling, and raises CalledProcessError on fail
            # text allows us to read the output in strings rather than bytes
            # encoding lets us specify the encoding type rather than it choosing one for us.
            # errors is here for encoding??? not entirely sure to be honest
            command = subprocess.run(args, shell=True, capture_output=True, check=True, text=True, encoding=self.encoding_type, errors=self.errors)
        else:
            command = subprocess.run(args, shell=True, capture_output=True, check=True, text=True, errors=self.errors)
        if not silent:
            print(command.stdout,flush=True)  # Print output results for user

        # Error handling
        check_error_files()  # Check if case.error files exist, and if they do then exit(1)
        for line in command.stdout.splitlines(): # Reads stdout and check if any errors occurred
            if ("ERROR IN OPENING UNIT" or "error: command") in line: # Update this line as more error combinations occur
                print(command.stderr)
                print(command.stdout)
                exit(1)
        return command.stdout


###################################################################################################################
# Global Helper Functions

# Source - https://stackoverflow.com/questions/6800193/what-is-the-most-efficient-way-of-finding-all-the-factors-of-a-number-in-python
# Posted by Julian
def factors(n):
    """
    Code stolen from stackoverflow. Efficient way to find a set of all factors of an integer

    Parameters
    ----------
    n: integer value that we want factors of

    Returns
    -------
    A set of integers containing the factors of n
    """
    return set(factor for i in range(1, int(n**0.5) + 1) if n % i == 0 for factor in (i, n//i))

def get_current_folder_name():
    """
    Gets the current working directory name.

    Returns
    -------
    String containing the current folder name
    """
    current_path = os.getcwd() # Get full path
    folder_name = os.path.basename(current_path) # Cut only the last folder
    return folder_name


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

def check_error_files():
    """
    Checks the case.error files from WIEN2k, and if any exists then it will end the process.

    Returns
    -------
    exit(1): If error occurred, exit with error code
    """
    for file_name in os.listdir('.'): # For all files in current directory
        if file_name.endswith('.error'): # Find case.error
            if len(open(file_name).readlines()) > 0: # If file length is not 0 then error occurred
                print("Error in file: " + file_name)
                for line in open(file_name).readlines(): # Print out error for user
                    print(line)
                exit(1)

def replace(source_file_path, pattern, substring):
    """
    Searches through a file and replaces the pattern with the desired substring.

    Parameters
    ----------
    source_file_path: File to be searched through
    pattern: Original pattern to be replaced
    substring: New string that will be used to replace pattern

    Returns
    -------
    Changes a pattern of text and overwrites original file
    """
    fh, target_file_path = mkstemp()
    with open(target_file_path, 'w') as target_file, open(source_file_path, 'r') as source_file:
        for line in source_file:
            target_file.write(line.replace(pattern, substring))
    os.remove(source_file_path)
    shutil.move(target_file_path, source_file_path) # Check that this still functions properly. Else target/source switch

def decrease_third_value(text, amount):
    # Some AI nonsense to take the string, decrease 3rd value, and return it with the commas and whitespace preserved.
    parts = re.split(r'([,\s]+)', text)

    # Find the first 3 values (non-separator parts)
    value_indices = [
        i for i, part in enumerate(parts)
        if part and not re.fullmatch(r'[,\s]+', part)
    ]

    if len(value_indices) < 3:
        raise ValueError("String must contain at least 3 values")

    i = value_indices[2]
    value = parts[i]

    # Preserve integer/float nature
    number = float(value) - amount
    if number.is_integer() and re.fullmatch(r'[+-]?\d+', value):
        parts[i] = str(int(number))
    else:
        parts[i] = str(number)

    return ''.join(parts)

def find_encoding(args):
    """
    Used to find the encoding of the output to terminal from a WIEN2k command.
    This only generates a text file that can be read locally to determine the encoding. (jupyter_interface)
    If encoding is not specified, sometimes causes issues with viewing on jupyter notebook, so needs to be explicitly
    specified on occassion.

    Parameters
    ----------
    args: Command line arguments to be run

    Returns
    -------
    Outputs two files that contain a single byte of data. These will be read locally later.
    """
    command = subprocess.run(args, shell=True, capture_output=True, check=True, text=False)
    with open('../encoding_stdout', "wb") as f:
        f.write(command.stdout)
    with open('../encoding_stderr', "wb") as f:
        f.write(command.stderr)
    return


###################################################################################################################
# Storage for shell scripts


def job_file_script_no_header():
    # Holds the information of the job script. Reduces number of files that need to be sent to server.
    # Last updated Jan 6, 2026
    # TODO: Give ability to change the convergence criteria
    job = """
# Gets the hosts and puts it into the .machines file.
srun hostname -s  >slurm.hosts
rm -f .machines
proclist=$(< slurm.hosts sort)
echo -e "$proclist" > tempproclist
while IFS= read -r line; do
  echo "1:$line" >>.machines
done < tempproclist
{ echo "granularity:1"; echo "extrafine:1"; echo ' '; }  >>.machines

##Create .processes (idk why this is here tbh)
x lapw1 -p -d >&/dev/null
#lapw1para_lapw lapw1.def


# Bash Functions
check_convergence () {
  converged=$(grep "ec cc fc" ./*.dayfile | tail -n 1)
  if [[ "$converged" == "ec cc fc and str_conv 1 1 1 1" ]]; then # This might change if you change the run_lapw??
    converged="True"
  else
    converged="False"
  fi
}

dos_calculation () {
  chmod +x dos_export.sh
  ./dos_export.sh
}

basic_xspec () {
  # Necessary to do x xspec
  if [ -f "$CASE_NAME.in1" ]; then
    #Determine the length the in1 file and replace only the last line
    in1_len=`wc -l < "$CASE_NAME.in1"`
    #Copy the current in1 file to in1_old
    cp $CASE_NAME.in1 $CASE_NAME.in1_old
    #Move everything but the last line to the current file
    sed ''$in1_len'd' $CASE_NAME.in1_old > $CASE_NAME.in1
    #Append the last line from the .in1_xspec
    sed -n ''$in1_len'p' $CASE_NAME.in1_xspec >> $CASE_NAME.in1
  elif [ -f "$CASE_NAME.in1c" ]; then
    #Determine the length the in1 file and replace only the last line
    in1_len=`wc -l < "$CASE_NAME.in1c"`
    #Copy the current in1 file to in1c_old
    cp $CASE_NAME.in1c $CASE_NAME.in1c_old
    #Move everything but the last line to the current file
    sed ''$in1_len'd' $CASE_NAME.in1c_old > $CASE_NAME.in1c
    #Append the last line from the .in1_xspec
    sed -n ''$in1_len'p' $CASE_NAME.in1c_xspec >> $CASE_NAME.in1c
  fi

  x lapw1 -p
  x lapw2 -p -qtl
  # Calculate xspec files
  chmod +x xspec_export.sh
  ./xspec_export.sh
  # Could also be bash xspec_export.sh
}

spinpolar_xspec () {
  # Necessary to do xspec (lapw1 can be added if you change kmesh or energy range)
  # x lapw1 -p -up
  x lapw2 -p -qtl -up

  # x lapw1 -p -dn
  x lapw2 -p -qtl -dn

  # Calculate the xspec files.
  chmod +x xspec_export.sh
  ./xspec_export.sh
}

basic_SCF () {
  run_lapw  -NI -p -ec 0.00001 -cc 0.01 -i 200
}

plusU_SCF () {
  runsp_lapw -orb -NI -p -ec 0.00001 -cc 0.01 -i 200
}

spinpolar_SCF() {
  runsp_lapw -NI -p -ec 0.00001 -cc 0.01 -i 200
}

forceMinimization_SCF() {
  # run_lapw -NI -p -fc 1 -i 600
  run_lapw -min -NI -p -fc 0.5 -ec 0.0001 -cc 0.01 -i 600
}

choose_SCF_type() {
  if [[ "$scf_type" == "Basic" ]]; then
    basic_SCF
  elif [[ "$scf_type" == "PlusU" ]]; then
    plusU_SCF
  elif [[ "$scf_type" == "SpinPolar" ]]; then
    spinpolar_SCF
  elif [[ "$scf_type" == "ForceMin" ]]; then
    forceMinimization_SCF
  fi
}

choose_xspec_type() {
  if [[ "$scf_type" == "Basic" ]]; then
    basic_xspec
  elif [[ "$scf_type" == "PlusU" ]]; then
    spinpolar_xspec
  elif [[ "$scf_type" == "SpinPolar" ]]; then
    spinpolar_xspec
  elif [[ "$scf_type" == "ForceMin" ]]; then
    basic_xspec # Does this actually work? Or do we have to redo an SCF cycle again.
  fi
}

run_SCF() {
  choose_SCF_type # Run an SCF cycle until it crashes
  for i in $(seq 1 2); do # If it is not converged then attempt to run it again
    check_convergence
    if [[ "$converged" == "True" ]]; then
      break
    else
      choose_SCF_type
    fi
  done

  # Checks if it has reached convergence, then calculates the xspec files (see other script)
  check_convergence
  if [[ "$converged" == "True" && "$xspec" == "True" ]]; then
    #Save calculation
    save_lapw -d "${CASE_NAME}_Save"
    choose_xspec_type
    dos_calculation
  fi

  if [[ "$converged" != "True" && "$resubmit" == "True" ]]; then
    sbatch run.job # If it has still not converged, then resubmit the job
  fi
}

###############################
## Wien2k commands go here

run_SCF
    """
    return job


def xspec_file_script_no_header():
    # Holds the information of the xspec script. Reduces number of files that need to be sent to server.
    # Credits to Magnus Meier for creating and Brody Dunlop for updating this script.
    # Last updated Aug 12, 2026
    xspec = r"""
# create export directory if not already existing
mkdir -p ${EXPORT_DIR}

#make the empty files to store some useful fields
if [ "${SPIN_POLAR}" == "True" ]; then
    : > "${EXPORT_DIR}/${FERMI_FILE}up.txt"
    : > "${EXPORT_DIR}/${FERMI_FILE}dn.txt"
else
    : > "${EXPORT_DIR}/${FERMI_FILE}.txt"
fi
: > "${EXPORT_DIR}/${BINDING_FILE}.txt"


#getting fermi energy
if [ "${SPIN_POLAR}" == "True" ]; then
    awk '/:FER/ {print $NF}' "${CASE_NAME}".scf2up >> "${EXPORT_DIR}/${FERMI_FILE}up.txt"
    awk '/:FER/ {print $NF}' "${CASE_NAME}".scf2dn >> "${EXPORT_DIR}/${FERMI_FILE}dn.txt"
else
    awk '/:FER/ {print $NF}' "${CASE_NAME}".scf2 >> "${EXPORT_DIR}/${FERMI_FILE}.txt"
fi
printf "\nGot Fermi Energy\n"

#construct the list of orbitals from the ATOMS_orb variables:
readarray -t ORBITALS < <(compgen -v ATOMS_ | sed -E 's/.*(.{2})$/\1/')
printf "Orbitals Found: \n"
printf '%s ' "${ORBITALS[@]}"
printf "\n"

#for each orbital specified:
for ORBITAL in "${ORBITALS[@]}"; do
    #get the binding energies of that orbital
    awk '/'":${ORBITAL}"'/ {print $0}' "${CASE_NAME}".scfc >> "${EXPORT_DIR}/${BINDING_FILE}.txt"
    printf "Got %s Binding Energies\n" "${ORBITAL}"
# awk '/'":${ORBITAL}"'/ {print $0}' "$CASE_NAME".scfc

#now get the list of atoms to xspec for that orbital
    declare -A l_values=( ["S"]=0 ["P"]=1 ["D"]=2 ["F"]=3 )
    temp="ATOMS_${ORBITAL}[@]"
    ATOMS=("${!temp}")
    echo "${ATOMS[@]}"
    n_core="${ORBITAL:0:1}"
    l_core="${l_values[${ORBITAL:1:1}]}"

    #xspec each atom
    for ATOM in "${ATOMS[@]}"; do
        #export EMIS spectrum
        cat > "${CASE_NAME}.inxs" <<- EOM
Title:
${ATOM}         (atom)
${n_core}               (n core)
${l_core}                (l core)
${SPLIT},${INT1},${INT2} (split, Int1, Int2)
${EMIS_RANGE[0]},${EMIS_Delta},${EMIS_RANGE[1]}  (EMIN,DE,EMAX in eV)
EMIS            (type of spectrum)
0.50            (S)
0.5             (gamma0)
1.00            (W only for EMIS)
AUTO            (AUTO or MANually select Energy ranges for broadening)
        -19.8600000000000
        -19.9200000000000
        -20.0000000000000
EOM
        printf "Calculating XES (EMIS Spectra)\n"
        temp="${EXPORT_DIR}/${EMIS_FILE_TEMPLATE/!atom!/$ATOM}"
        if [ "${SPIN_POLAR}" == "True" ]; then
            x xspec -up &>> "${EXPORT_DIR}/log.txt"
            mv "${CASE_NAME}.txspecup" "${temp/!edge!/$ORBITAL}.txspecup"
            x xspec -dn &>> "${EXPORT_DIR}/log.txt"
            mv "${CASE_NAME}.txspecdn" "${temp/!edge!/$ORBITAL}.txspecdn"
        else
            x xspec &>> "${EXPORT_DIR}/log.txt"
            mv "${CASE_NAME}.txspec" "${temp/!edge!/$ORBITAL}.txspec"
        fi


        #export ABS spectrum
        cat > "${CASE_NAME}.inxs" <<- EOM
Title:
${ATOM}         (atom)
${n_core}               (n core)
${l_core}                (l core)
${SPLIT},${INT1},${INT2} (split, Int1, Int2)
${ABS_RANGE[0]},${ABS_Delta},${ABS_RANGE[1]}  (EMIN,DE,EMAX in eV)
ABS             (type of spectrum)
0.50            (S)
0.5             (gamma0)
1.00            (W only for EMIS)
AUTO            (AUTO or MANually select Energy ranges for broadening)
        -19.8600000000000
        -19.9200000000000
        -20.0000000000000
EOM
        printf "Calculating XAS (ABS Spectra)\n"
        temp="${EXPORT_DIR}/${ABS_FILE_TEMPLATE/!atom!/$ATOM}"
        if [ "${SPIN_POLAR}" == "True" ]; then
            x xspec -up &>> "${EXPORT_DIR}/log.txt"
            mv "${CASE_NAME}.txspecup" "${temp/!edge!/$ORBITAL}.txspecup"
            x xspec -dn &>> "${EXPORT_DIR}/log.txt"
            mv "${CASE_NAME}.txspecdn" "${temp/!edge!/$ORBITAL}.txspecdn"
        else
            x xspec &>> "${EXPORT_DIR}/log.txt"
            mv "${CASE_NAME}.txspec" "${temp/!edge!/$ORBITAL}.txspec"
        fi
    
    printf "FINISHED ATOM %s \n\n" "${ATOM}"
    done
done
exit 0
"""
    return xspec


def dos_file_script_no_header():
    # Brody Dunlop
    # Updated Aug 17, 2026
    dos = r"""
    # create export directory if not already existing
mkdir -p $EXPORT_DIR

if [ "$SPIN_POLAR" == "True" ]; then
    # get number of atoms
    NAT=$(awk -F'NAT= ' '{print $2}' "$CASE_NAME".qtlup | awk '{print $1}')
    # create array of number of dos cases for the atoms
    NDOSarr=()
    while IFS= read -r line; do
        NDOSarr+=("$line")
    done < <(awk '/JATOM /{print $NF}' "$CASE_NAME".qtlup | awk -F, '{print NF}')
else
        # get number of atoms
    NAT=$(awk -F'NAT= ' '{print $2}' "$CASE_NAME".qtl | awk '{print $1}')
    # create array of number of dos cases for the atoms
    NDOSarr=()
    while IFS= read -r line; do
        NDOSarr+=("$line")
    done < <(awk '/JATOM /{print $NF}' "$CASE_NAME".qtl | awk -F, '{print NF}')
fi
# count total number of dos cases
NDOScols=0
for i in "${NDOSarr[@]}"; do
    ((NDOScols += i))
done
# Calculate the number of tetra calls needed, and make the dos column input for the .int
NTetraCalls=$(( (NDOScols / DOS_CASES_PER_CALL) + 1 ))
DOScols=()
for ATOM in $(seq 1 ${NAT}); do
    for DOStype in $(seq 1 ${NDOSarr[$ATOM - 1]}); do
        echo "$ATOM $DOStype"
        DOScols+=( "$ATOM $DOStype" )
    done
done
# Loop to make the .int file, call tetra, move results to folder, and repeat for N Calls
for CALL in $(seq 1 ${NTetraCalls}); do
    start=$(( ($CALL - 1) * ${DOS_CASES_PER_CALL} ))
    stop1=$(( ($CALL) * ${DOS_CASES_PER_CALL} - 1 ))
    stop=$(( stop1 < (NDOScols - 1) ? stop1 : (NDOScols - 1) ))
    NDOScases=$(( stop - start + 1 ))
    cat > "${CASE_NAME}.int" <<- EOM
${CASE_NAME} call ${CALL}             #Title
${DOS_RANGE[0]} ${DOS_DELTA} ${DOS_RANGE[1]} 0.000   #Emin, DE, Emax, Gauss-Broad
  ${NDOScases}   N                    #Number of DOS-cases,G/L/B broadening (Ry)
EOM
    for col in $(seq $start $stop); do
        cat >> "${CASE_NAME}.int" <<- EOM
${DOScols[$col]}
EOM
    done
    cp "${CASE_NAME}.int" "${EXPORT_DIR}/${CASE_NAME}.int_${CALL}"
    if [ "$SPIN_POLAR" == "True" ]; then
        x tetra -up &>> "${EXPORT_DIR}/log.txt"
        for f in "$CASE_NAME".dos*; do mv "$f" "${EXPORT_DIR}/$f"_"$CALL"; done
        x tetra -dn &>> "${EXPORT_DIR}/log.txt"
        for f in "$CASE_NAME".dos*; do mv "$f" "${EXPORT_DIR}/$f"_"$CALL"; done
    else
        x tetra &>> "${EXPORT_DIR}/log.txt"
        for f in "$CASE_NAME".dos*; do mv "$f" "${EXPORT_DIR}/$f"_"$CALL"; done
    fi
done
    """
    return dos

###################################################################################################################
# Function that actually starts the program

def auto_run(file_name="JupyterCommands.py"):
    """
    This is called when the program is run. Reads in list of instructions uploaded to server.
    If it successfully submits to slurm then removes from text file and continues down list.

    Parameters
    ----------
    file_name: name of file to search through for commands

    Returns
    -------
    Slurm submissions of job
    """
    # Example of input to the system in 'JupyterCommands.py'
    # Initialization(rkmax=6.5, kgen=500).main_program()
    with open(file_name, "r") as file:  # Read in Initialization().main_program() commands
        lines = file.readlines()

    running_line = 0 # This runs the first line of the script
    while len(lines) > running_line: # Goes until all successful lines have been read
        try:
            exec(lines[running_line])  # Run each command
            lines.pop(running_line)  # If command was successful then remove from list. (Assumes will crash if unsuccessful)
        except FileExistsError as e:
            print(f"An error occurred: {e}")
            print("Likely an issue of a mismatch between local files and server files. Either manually delete the folder "
                  "on the server, or clear the command log and run with the overwrite flag. Check that the contents are as expected "
                  "before deleting.")
            print("\033[1;31m================== STACK TRACE ===================\033[0m")
            traceback.print_exc(file=sys.stdout)  # Prints the full, standard traceback directly to stderr
            print("\033[1;31m=============== END OF STACK TRACE ===============\033[0m")
            running_line += 1 # Ignore the line that crashed and move on
        except Exception as e:
            print(f"An error occurred: {e}")
            print("\033[1;31m================== STACK TRACE ===================\033[0m")
            traceback.print_exc(file=sys.stdout)  # Prints the full, standard traceback directly to stderr
            print("\033[1;31m=============== END OF STACK TRACE ===============\033[0m")
            running_line += 1 # Ignore the line that crashed and move on

    with open(file_name, "w") as file:  # Update file with reduced list
        file.writelines(lines)

    if len(lines) != 0:  # All commands did not run successfully
        print("\n\n\n")
        print("\033[1;31m====== ERROR IN CALCULATIONS ======\033[0m")
        print("These commands did not successfully submit complete initialization. Check input parameters, or run again to see what went wrong. "
              "It might be helpful to clear the command log by reinitializing the class.\n")
        for line in lines:
            print(line)
    return


# This will execute when the file is run.
if file_exists('JupyterCommands.py'):
    auto_run()
else:
    print("No JupyterCommands.py found")