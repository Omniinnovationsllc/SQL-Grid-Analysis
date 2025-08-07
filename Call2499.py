#!/usr/bin/env python3
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

# ─ ensure we run in a writable directory ───────────────────────────────────────
# Change working directory to the folder where this script lives (or leave as‑is if that fails)
os.chdir(os.path.dirname(__file__) or os.getcwd())

# ──────────────────────────────────────────────────────────────────────────────
USERNAME      = "vboxuser"                # guest account
PASSWORD      = "test"                    # guest password
EXE_PATH      = r"C:\Users\vboxuser\Desktop\scripts\2000_2499.exe"
CMD_WRAPPER   = r"C:\Windows\System32\cmd.exe"
WRITABLE_DIR  = os.path.dirname(EXE_PATH)  # use the EXE’s folder (Desktop)
# ──────────────────────────────────────────────────────────────────────────────

def run_exe_in_vm(vm_name):
    """
    Launch 500.exe in the given VM via VBoxManage guestcontrol,
    but wrap it in cmd.exe so that its working directory is WRITABLE_DIR.
    Returns (vm_name, returncode, stdout, stderr).
    Raises on VBoxManage-level errors.
    """
    # We invoke cmd.exe /C "START /D <WRITABLE_DIR> <EXE_PATH>"
    # That START sets the working directory for 500.exe.
    cmd = [
        "VBoxManage", "guestcontrol", vm_name,
        "run",
        "--username", USERNAME,
        "--password", PASSWORD,
        "--exe", CMD_WRAPPER,
        "--", "cmd.exe", "/C",
        f"START /D {WRITABLE_DIR} {EXE_PATH}"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return vm_name, result.returncode, result.stdout, result.stderr

def main():
    # list of VMs to target: test2, test3, …, test10
    vms = [f"test{i}" for i in range(2, 11)]

    # run all in parallel
    with ThreadPoolExecutor(max_workers=len(vms)) as executor:
        futures = {executor.submit(run_exe_in_vm, vm): vm for vm in vms}

        for future in as_completed(futures):
            vm = futures[future]
            try:
                vm_name, rc, out, err = future.result()
                print(f"--- VM: {vm_name} (exit {rc}) ---")
                if out:
                    print("STDOUT:", out.strip())
                if err:
                    print("STDERR:", err.strip())
                if rc != 0:
                    print(f"⚠️  Command in {vm_name} failed with exit code {rc}")
            except Exception as e:
                print(f"!!! Exception running on {vm}: {e}")

if __name__ == "__main__":
    main()
