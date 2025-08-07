#!/usr/bin/env python3
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

# ─ ensure we run in the script’s own directory ────────────────────────────────
os.chdir(os.path.dirname(__file__) or os.getcwd())

# ──────────────────────────────────────────────────────────────────────────────
USERNAME  = "vboxuser"                # guest account
PASSWORD  = "test"                    # guest password
EXE_PATH  = r"C:\Users\vboxuser\Desktop\scripts\Clear.exe"
# ──────────────────────────────────────────────────────────────────────────────

def run_exe_in_vm(vm_name):
    """
    Launch Clear.exe in the given VM via VBoxManage guestcontrol.
    Returns (vm_name, guest_return_code).
    Raises on VBoxManage-level errors.
    """
    cmd = [
        "VBoxManage", "guestcontrol", vm_name,
        "run",
        "--username", USERNAME,
        "--password", PASSWORD,
        "--exe", EXE_PATH,
        "--", EXE_PATH
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    print(f"--- VM: {vm_name} ---")
    print("STDOUT:", result.stdout.strip())
    print("STDERR:", result.stderr.strip())

    rc = result.returncode

    # VBoxManage adds 32 to the guest program’s exit code
    if rc >= 32:
        guest_rc = rc - 32
        print(f"→ Guest application exited with code {guest_rc}")
        if guest_rc != 0:
            raise RuntimeError(f"Guest application failed (exit {guest_rc})")
        return vm_name, guest_rc

    # Anything 1–31 is a VBoxManage failure
    if rc != 0:
        raise RuntimeError(f"VBoxManage failed (exit {rc})")

    return vm_name, 0

def main():
    vms = [f"test{i}" for i in range(2, 11)]

    # Use ThreadPoolExecutor to run all VMs in parallel
    with ThreadPoolExecutor(max_workers=len(vms)) as executor:
        future_to_vm = {executor.submit(run_exe_in_vm, vm): vm for vm in vms}

        for future in as_completed(future_to_vm):
            vm = future_to_vm[future]
            try:
                vm_name, guest_rc = future.result()
                print(f"*** Completed {vm_name} with guest exit code {guest_rc} ***")
            except Exception as exc:
                print(f"!!! Error in VM {vm}: {exc}")

if __name__ == "__main__":
    main()
