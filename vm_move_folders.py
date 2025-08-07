#!/usr/bin/env python3
r"""
On each VM, prompt for a folder name under scripts and move numeric-named subfolders into it.
Matching pattern: one or more digits, optionally dash+digits (e.g. 500, 500-749, etc.).
"""
import subprocess
import argparse
import getpass
import sys
import base64

# Full guest‐side path to PowerShell
GUEST_PS = r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'

def run_ps(vm, user, pwd, ps_encoded):
    """
    Run an EncodedCommand via guestcontrol (no quoting issues).
    """
    cmd = [
        'VBoxManage', 'guestcontrol', vm, 'run',
        '--username', user, '--password', pwd,
        '--exe', GUEST_PS, '--',
        'powershell.exe',
        '-NoProfile',
        '-NonInteractive',
        '-EncodedCommand',
        ps_encoded
    ]
    return subprocess.run(cmd, capture_output=True, text=True)

def list_running_vms():
    """
    Return a list of currently running VM names.
    """
    try:
        out = subprocess.check_output(
            ['VBoxManage', 'list', 'runningvms'],
            stderr=subprocess.DEVNULL,
            text=True
        )
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] Could not list running VMs: {e}", file=sys.stderr)
        return []
    vms = []
    for line in out.splitlines():
        if line.startswith('"'):
            vms.append(line.split('"')[1])
    return vms

def make_encoded_script(base, folder_name):
    """
    Build the PS script that:
      1) New-Item -Force the target dir
      2) Get-ChildItem | Where-Object Name -match '^\d+(-\d+)?$' | Move-Item
    Then UTF-16LE–encode and Base64 it.
    """
    base_escaped   = base.replace("'", "''")
    target         = f"{base}\\{folder_name}".replace("'", "''")
    script = f"""
New-Item -ItemType Directory -Path '{target}' -Force | Out-Null
Get-ChildItem -Path '{base_escaped}' -Directory |
  Where-Object {{ $_.Name -match '^[0-9]+(-[0-9]+)?$' }} |
  Move-Item -Destination '{target}' -Force
"""
    # PowerShell expects UTF-16LE encoding for -EncodedCommand
    b = script.encode('utf-16-le')
    return base64.b64encode(b).decode('ascii')

def process_vm(vm, user, pwd, base_path, folder_name):
    base = base_path.rstrip('\\')
    print(f"[INFO] {vm}: creating/moving into '{folder_name}' under '{base}'")
    ps_encoded = make_encoded_script(base, folder_name)
    res = run_ps(vm, user, pwd, ps_encoded)
    if res.returncode != 0:
        print(f"[ERROR] {vm}: PowerShell failed:\n{res.stderr.strip()}")
    else:
        print(f"[OK]    {vm}: folder '{folder_name}' ready and numeric subfolders moved")

def main():
    p = argparse.ArgumentParser(
        description="Prompt for a folder name under scripts and move numeric subfolders into it on each VM."
    )
    p.add_argument(
        '-u','--username', default='vboxuser',
        help="Guest username (default: vboxuser)"
    )
    p.add_argument(
        '-p','--password', nargs='?', const=None,
        help="Guest password (will prompt if omitted)"
    )
    p.add_argument(
        '-v','--vms', nargs='*',
        help="VM names to target (default: all running VMs)"
    )
    p.add_argument(
        '--path', default=r'C:\Users\vboxuser\Desktop\scripts',
        help="Base guest path (default: %(default)s)"
    )
    args = p.parse_args()

    # prompt for password if none given
    if args.password is None:
        args.password = getpass.getpass("Guest OS password: ")

    # prompt for folder name
    folder_name = input("Enter the name of the folder to create under scripts: ").strip()
    if not folder_name:
        print("[ERROR] Folder name cannot be empty.", file=sys.stderr)
        sys.exit(1)

    # determine VMs
    vms = args.vms or list_running_vms()
    if not vms:
        print("[WARN] No VMs to process. Exiting.")
        sys.exit(0)

    # process each VM
    for vm in vms:
        process_vm(vm, args.username, args.password, args.path, folder_name)

    print("\n[INFO] All done.")

if __name__ == '__main__':
    main()
