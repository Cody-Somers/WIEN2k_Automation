# Created: 28/04/2026 (Apr 28, 2026)

import re
from pathlib import Path
import shutil
import json
import sys

# The purpose of this file is to download and compile all folders within a folder with a given initial start
# cif file name. Then put all the info into a single file that can be downloaded locally.

# Need DOS, XSPEC,
required_info = {"case_name":None, "rkmax":None, "num_kpoints":None, "emin":None, "emax":None, "energy_state_seperation":None,
                 "fermi":None,"bandgap":None, "gmin":None,"gmax":None,
                 "lattice_constants":None, "num_atom_unitcell":None,
                 "fermi_convergence":[],"energy_convergence":[],"gap_convergence":[],"dist_convergence":[],"converged":False}
# Get the convergence using the analyis function in wien2k.

def gather_info(cif_file):
    file_storage = []
    foldername = Path(cif_file).stem
    for folder in Path(f"./{foldername}/").rglob(f"{foldername}*"): # This goes through all files that have the cif_file initial in the name
        if folder.is_dir(): # Just ensures not trying to enter a file
            if str(folder).count('/') == 1:
                parameters = {"case_name": str(folder)} # Create a dictionary entry for every new folder. Put in list later
            else:
                continue
            for file in Path(folder).iterdir(): # Goes through all files in the folder. This is the main calculation folder with in1 etc.
                if file.is_file():
                    match file.suffix:
                        case ".in1" | ".in1c":
                            with open(file, 'r') as f:
                                f_lines = f.readlines()
                                parameters["rkmax"] = float(f_lines[1].split()[0])  # Get the second line, first value, which is rkmax
                                parameters["emin"] = float(f_lines[-1].split()[3])  # Last line, second value
                                parameters["emax"] = float(f_lines[-1].split()[4])  # Last line, third value
                        case ".scf2":
                            with open(file, 'r') as f:
                                f_lines = f.readlines()
                                for line in f_lines:
                                    if re.search(":GAP \(global\)", line):  # TODO: Spin polarized has GAP (this spin)
                                        parameters["gap_ry"] = float(line.split()[3])
                                        parameters["gap_ev"] = float(line.split()[6])
                                    elif re.search(":FER", line):
                                        parameters["fermi"] = line.split()[9]
                                    elif re.search("Energy to separate low and high energystates", line):
                                        parameters["low_high_eigenstate_separation"] = line.split()[7]
                        case ".dayfile":
                            with open(file, 'r') as f:
                                f_lines = f.readlines()
                                for line in f_lines:
                                    if re.search("ec cc fc and str_conv 1 1 1 1",line):
                                        parameters["scf_converged"] = True
                            #print(file)
                elif file.is_dir(): # If there is a folder inside the main directory it is the dos_export or xspec_export
                    if str(file).count('dos'):
                        #We are in dos folder
                        parameters["dos_generated"] = True
                    elif str(file).count('xspec'):
                        #We are in xspec folder
                        parameters["xspec_generated"] = True
                    else:
                        #We are in saved folder, make new paramters
                        saved_parameters = {"case_name": str(file)}
                        for subfile in Path(file).iterdir(): # Go through all files in this subdirectory
                            if subfile.is_file():
                                match subfile.suffix:
                                    case ".in1" | ".in1c":
                                        with open(subfile, 'r') as f:
                                            f_lines = f.readlines()
                                            saved_parameters["rkmax"] = float(f_lines[1].split()[0])  # Get the second line, first value, which is rkmax
                                            saved_parameters["emin"] = float(f_lines[-1].split()[3])  # Last line, second value
                                            saved_parameters["emax"] = float(f_lines[-1].split()[4])  # Last line, third value
                                        #print(subfile)
                                    case ".scf2":
                                        with open(subfile, 'r') as f:
                                            f_lines = f.readlines()
                                            for line in f_lines:
                                                if re.search(":GAP \(global\)", line):  # TODO: Spin polarized has GAP (this spin)
                                                    saved_parameters["gap_ry"] = float(line.split()[3])
                                                    saved_parameters["gap_ev"] = float(line.split()[6])
                                                elif re.search(":FER", line):
                                                    saved_parameters["fermi"] = line.split()[9]
                                                elif re.search("Energy to separate low and high energystates", line):
                                                    saved_parameters["low_high_eigenstate_separation"] = line.split()[7]
                                    case ".scf":
                                        with open(subfile, 'r') as f:
                                            f_lines = f.readlines()
                                            for line in f_lines:
                                                if re.search(":ENE", line):
                                                    saved_parameters["total_energy"] = float(line.split()[-1])
                                    case ".klist":
                                        with open(subfile, 'r') as f:
                                            f_lines = f.readlines()
                                            saved_parameters["k_grid"] = f_lines[0].split('div: ( ')[1].strip(')\n')
            file_storage.append(parameters)
            if(len(saved_parameters)):
                file_storage.append(saved_parameters)

    file_storage.sort(key=lambda x: x["case_name"]) # Sort the list of dictionaries based on the case_name
    # print(file_storage)
    with open(f"{foldername}/{foldername}_parameter_info.json", "w") as f:
        json.dump(file_storage, f, indent=4)
    # row name is the tag, and colmun name is the case_name. then fill in the rest.


# Add extensions of files that you wish to download
file_extensions = {".txspec", ".scfc", ".scf2", ".struct", ".scf",".scf1", ".out", ".dayfile", ".json"}
file_extensions_prefix = (".dos")
def gather_info2(cif_file):
    files = [str(p) for p in Path(f"./{cif_file.partition('.')[0]}").rglob("*") if p.is_file() and (p.suffix.lower() in file_extensions or p.suffix.lower().startswith(file_extensions_prefix))]
    with open(f"download_{cif_file.partition('.')[0]}.txt", "w") as f:
        for i in range(len(files)):
            if files[i].count("download") == 0:
                f.write(f"{files[i]}\n")
    return

def gather_info3(cif_file):
    file_storage = []
    foldername = Path(cif_file).stem
    for path in Path(f"./{foldername}/").rglob(f"{foldername}*"):  # This goes through all files that have the cif_file initial in the name
        print(path)


if len(sys.argv) > 1:
    cif = sys.argv[1]
    gather_info(cif)
    gather_info2(cif)
else:
    print("Usage: python download_info.py <cif_file>")