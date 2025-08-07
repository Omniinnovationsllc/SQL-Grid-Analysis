#!/usr/bin/env python3
import subprocess
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

# ─ ensure we run in the script’s own directory ────────────────────────────────
os.chdir(os.path.dirname(__file__) or os.getcwd())

# ──────────────────────────────────────────────────────────────────────────────
USER      = "vboxuser"
PASSWORD  = "test"
EXE_PATH  = r"C:\Windows\System32\taskkill.exe"
# ──────────────────────────────────────────────────────────────────────────────

def kill_with_taskkill(vm_name, exe_name):
    """
    Uses VBoxManage guestcontrol to run taskkill.exe inside the given VM,
    forcing termination of all processes matching exe_name.
    Returns (vm_name, returncode, stdout, stderr).
    Raises on VBoxManage-level errors.
    """
    cmd = [
        "VBoxManage", "guestcontrol", vm_name,
        "run",
        "--username", USER,
        "--password", PASSWORD,
        "--exe", EXE_PATH,
        "--",                # separator: next tokens are args to taskkill.exe
        "/IM", exe_name,
        "/F"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return vm_name, result.returncode, result.stdout, result.stderr

def main():
    # list of VMs: test2, test3, …, test10
    vms = [f"test{i}" for i in range(2, 11)]
    # the process image name to kill in each VM
    target_exe = "BEopt.exe"

    # run kills in parallel across all VMs
    with ThreadPoolExecutor(max_workers=len(vms)) as executor:
        futures = {
            executor.submit(kill_with_taskkill, vm, target_exe): vm
            for vm in vms
        }

        for future in as_completed(futures):
            vm = futures[future]
            try:
                vm_name, rc, out, err = future.result()
                print(f"--- VM: {vm_name} (taskkill exit {rc}) ---")
                if out:
                    print("STDOUT:", out.strip())
                if err:
                    print("STDERR:", err.strip())
                if rc != 0:
                    print(f"⚠️ taskkill in {vm_name} failed with exit code {rc}")
            except Exception as e:
                print(f"!!! Exception on {vm}: {e}")

if __name__ == "__main__":
    main()
