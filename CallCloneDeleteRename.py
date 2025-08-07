#!/usr/bin/env python3
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

# ─ ensure we run in a writable directory ───────────────────────────────────────
# Change working directory to the folder where this script lives (or leave as-is if that fails)
os.chdir(os.path.dirname(__file__) or os.getcwd())

# ─ configure these ─────────────────────────────────────────────────────────────
USER        = "vboxuser"  # a user account in the Windows guest
PASSWORD    = "test"      # that account’s password
# path to the Windows command interpreter inside the guest
CMD_EXE     = r"C:\Windows\System32\cmd.exe"
# the .py script you want to “double-click”
SCRIPT_PATH = r"C:\Users\vboxuser\Desktop\scripts\basetabs.py"
# ─ end config ───────────────────────────────────────────────────────────────────

def run_script_in_vm(vm_name):
    """
    Launches the .py script inside the given VM via VBoxManage guestcontrol.
    Uses cmd.exe /c start to open the .py with its associated application.
    Returns (vm_name, returncode, stdout, stderr).
    """
    cmd = [
        "VBoxManage", "guestcontrol", vm_name,
        "run",
        "--username", USER,
        "--password", PASSWORD,
        "--exe", CMD_EXE,
        "--",
        CMD_EXE,
        "/c", "start",  # start is a cmd built-in that opens the file
        "",             # empty window title for start
        SCRIPT_PATH
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return vm_name, result.returncode, result.stdout, result.stderr

def main():
    # list of your VMs
    vms = [f"test{i}" for i in range(2, 11)]

    # fire off all the runs in parallel
    with ThreadPoolExecutor(max_workers=len(vms)) as executor:
        futures = {executor.submit(run_script_in_vm, vm): vm for vm in vms}

        for future in as_completed(futures):
            vm = futures[future]
            try:
                vm_name, returncode, out, err = future.result()
                print(f"--- VM {vm_name} finished (exit {returncode}) ---")
                if out:
                    print("STDOUT:", out.strip())
                if err:
                    print("STDERR:", err.strip())
                if returncode != 0:
                    print(f"⚠️ Command in {vm_name} failed with exit code {returncode}")
            except Exception as exc:
                print(f"!!! Exception running on {vm}: {exc}")

if __name__ == "__main__":
    main()
