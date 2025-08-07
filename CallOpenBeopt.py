#!/usr/bin/env python3
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

# ─ ensure we run in a writable directory ───────────────────────────────────────
# Change working directory to the folder where this script lives (or leave as‑is if that fails)
os.chdir(os.path.dirname(__file__) or os.getcwd())

# ─ configure these ─────────────────────────────────────────────────────────────
USER       = "vboxuser"                # a user account in the Windows guest
PASSWORD   = "test"                    # that account’s password
EXE_PATH   = r"C:\Users\vboxuser\Desktop\scripts\OpenBeopt.bat"
# ─ end config ───────────────────────────────────────────────────────────────────

def run_exe_in_vm(vm_name):
    """
    Launches the EXE inside the given VM via VBoxManage guestcontrol.
    Returns (vm_name, returncode, stdout, stderr).
    """
    cmd = [
        "VBoxManage", "guestcontrol", vm_name,
        "run",
        "--username", USER,
        "--password", PASSWORD,
        "--exe", EXE_PATH,
        "--", EXE_PATH
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return vm_name, result.returncode, result.stdout, result.stderr

def main():
    vms = [f"test{i}" for i in range(2, 11)]

    # Use ThreadPoolExecutor to fire off all the runs in parallel
    with ThreadPoolExecutor(max_workers=len(vms)) as executor:
        # schedule all tasks
        futures = {executor.submit(run_exe_in_vm, vm): vm for vm in vms}

        # as each finishes, print its output or error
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
