#!/usr/bin/env python3
"""
start_all_vms_parallel.py

Start VirtualBox VMs named test2 through test10 in GUI mode on Windows,
launching them all in parallel.
"""

import subprocess
import sys
import os

def main():
    # Path to VBoxManage; adjust if you installed VirtualBox elsewhere
    VBOXMANAGE = r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"

    # Verify VBoxManage exists
    if not os.path.isfile(VBOXMANAGE):
        print(f"Error: VBoxManage not found at {VBOXMANAGE}", file=sys.stderr)
        sys.exit(1)

    # Generate VM names test2, test3, …, test10
    vm_names = [f"test{i}" for i in range(2, 11)]

    # Launch all startvm commands without waiting
    processes = []
    for vm in vm_names:
        cmd = [VBOXMANAGE, "startvm", vm, "--type", "gui"]
        print(f"Launching VM {vm}…")
        try:
            p = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            processes.append((vm, p))
        except Exception as e:
            print(f"✘ Failed to launch start for {vm}: {e}", file=sys.stderr)

    # Now wait for each to finish and report status
    for vm, p in processes:
        out, err = p.communicate()
        if p.returncode == 0:
            print(f"✔ {vm} started")
        else:
            print(f"✘ {vm} failed to start:", file=sys.stderr)
            print(err.strip(), file=sys.stderr)

if __name__ == "__main__":
    main()
