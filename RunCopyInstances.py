import os
import shutil
import datetime
import tkinter as tk
from tkinter import filedialog, messagebox

def select_folder():
    """Open a dialog to select the root folder to search for .beopt files."""
    root = tk.Tk()
    root.withdraw()
    folder = filedialog.askdirectory(title="Select the folder to search for .beopt files")
    root.destroy()
    if not folder:
        messagebox.showinfo("No folder selected", "No folder was selected. Exiting.")
        exit(0)
    return folder

def resolve_instances_dir():
    """
    Resolve the Instances directory path, trying O: then B: then Z: then Y:.
    Returns the valid path or raises FileNotFoundError.
    """
    base_path = r"{}\Functional Areas\0 - Projects\2 - Bira Energy\0 - SQL\MF Automation\V3\Working  - 1\Instances"
    for drive in ("O:", "B:", "Z:", "Y:"):
        path = base_path.format(drive)
        if os.path.isdir(path):
            return path
    raise FileNotFoundError("None of O:, B:, Z:, or Y: drive paths exist for the Instances folder.")

def ensure_archive_dir(instances_dir):
    """Ensure the 'archive' subfolder exists inside instances_dir."""
    archive_dir = os.path.join(instances_dir, "archive")
    if not os.path.isdir(archive_dir):
        os.makedirs(archive_dir)
    return archive_dir

def archive_existing_folders(instances_dir, archive_dir):
    """
    Move all subfolders of instances_dir (except the archive folder)
    into a single timestamped folder under archive_dir.
    """
    # create timestamped folder name
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_batch = os.path.join(archive_dir, timestamp)
    os.makedirs(dest_batch, exist_ok=True)

    moved_count = 0
    for name in os.listdir(instances_dir):
        src_path = os.path.join(instances_dir, name)
        # skip the archive folder itself and any files
        if os.path.isdir(src_path) and os.path.abspath(src_path) != os.path.abspath(archive_dir):
            shutil.move(src_path, os.path.join(dest_batch, name))
            moved_count += 1

    print(f"Archived {moved_count} folder(s) into '{dest_batch}'.")

def copy_beopt_files(source_dir, instances_dir):
    """
    Search recursively in source_dir for .beopt files and copy each one into
    its own subfolder under instances_dir named test2, test3, ..., testN+1.
    """
    copied = 0
    for root, dirs, files in os.walk(source_dir):
        for file in files:
            if file.lower().endswith(".beopt"):
                # make first folder test2 (0 + 2), then test3 (1 + 2), etc.
                folder_name = f"test{copied + 2}"
                dest_folder = os.path.join(instances_dir, folder_name)
                os.makedirs(dest_folder, exist_ok=True)
                src_path = os.path.join(root, file)
                dest_path = os.path.join(dest_folder, file)
                shutil.copy2(src_path, dest_path)
                copied += 1
    print(f"Copied {copied} .beopt file(s) into individual test folders.")

def main():
    print("Select the source folder to search.")
    source_folder = select_folder()

    try:
        instances_dir = resolve_instances_dir()
    except FileNotFoundError as e:
        messagebox.showerror("Instances Folder Not Found", str(e))
        exit(1)

    print(f"Using Instances folder: {instances_dir}")

    # Step 1: Archive all existing subfolders in Instances
    archive_dir = ensure_archive_dir(instances_dir)
    archive_existing_folders(instances_dir, archive_dir)

    # Step 2: Copy .beopt files from source_folder to Instances,
    #         each in its own test# folder starting at test2
    copy_beopt_files(source_folder, instances_dir)

    messagebox.showinfo("Done", "Finished archiving existing folders and copying new .beopt files.")

if __name__ == "__main__":
    main()
