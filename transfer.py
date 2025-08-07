#!/usr/bin/env python3
import sys
import os
import json
import re
import subprocess
import shutil
from concurrent.futures import ThreadPoolExecutor
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QFormLayout,
    QLineEdit, QPushButton, QListWidget, QListWidgetItem,
    QTextEdit, QFileDialog, QHBoxLayout, QLabel
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal

# Path to the config JSON in the same directory as this script
CONFIG_FILE = os.path.join(
    os.path.abspath(os.path.dirname(__file__)),
    'vm_scripts_config.json'
)

class TaskRunner(QThread):
    log = pyqtSignal(str)
    finished = pyqtSignal()

    def __init__(self, vms, username, password,
                 host_root, guest_scripts_path,
                 unique_folder_name, max_workers=None):
        super().__init__()
        self.vms = vms
        self.username = username
        self.password = password
        # normalize paths
        self.host_root = os.path.normpath(host_root)
        self.guest_scripts_path = guest_scripts_path.replace('/', '\\')
        self.unique_folder_name = unique_folder_name
        self.max_workers = max_workers

    def run(self):
        # 0) Ensure host_root exists
        try:
            os.makedirs(self.host_root, exist_ok=True)
        except Exception as e:
            self.log.emit(f"[ERROR] Could not create host root '{self.host_root}': {e}")
            self.finished.emit()
            return

        if not self.vms:
            self.log.emit("[WARN] No VMs selected. Nothing to do.")
            self.finished.emit()
            return

        self.log.emit(f"[INFO] Starting processing of {len(self.vms)} VM(s)...")

        # 1) Prepare the single unique output folder
        root_dest = os.path.join(self.host_root, self.unique_folder_name)
        try:
            if os.path.isdir(root_dest):
                shutil.rmtree(root_dest)
                self.log.emit(f"[CLEANUP] Removed existing '{root_dest}'")
            os.makedirs(root_dest, exist_ok=True)
            self.log.emit(f"[INFO] Created output folder '{root_dest}'")
        except Exception as e:
            self.log.emit(f"[ERROR] Could not prepare output folder '{root_dest}': {e}")
            self.finished.emit()
            return

        def process_vm(vm_name):
            self.log.emit(f"\n--- Processing VM: {vm_name} ---")

            # 2) Create per‑VM subfolder inside the unique folder
            dest_vm_dir = os.path.join(root_dest, vm_name)
            if os.path.isdir(dest_vm_dir):
                try:
                    shutil.rmtree(dest_vm_dir)
                    self.log.emit(f"[CLEANUP] Removed '{dest_vm_dir}'")
                except Exception as e:
                    self.log.emit(f"[WARN] Could not remove '{dest_vm_dir}': {e}")
            try:
                os.makedirs(dest_vm_dir, exist_ok=True)
                self.log.emit(f"[INFO] Created VM folder '{dest_vm_dir}'")
            except Exception as e:
                self.log.emit(f"[ERROR] Could not create '{dest_vm_dir}': {e}")
                return

            # 3) List subfolders via cmd.exe
            list_cmd = [
                "VBoxManage", "guestcontrol", vm_name, "run",
                "--username", self.username, "--password", self.password,
                "--exe", "cmd.exe", "--",
                "cmd.exe", "/C", "dir", self.guest_scripts_path, "/b", "/ad"
            ]
            try:
                proc = subprocess.run(list_cmd, capture_output=True, text=True, timeout=60)
            except Exception as e:
                self.log.emit(f"[ERROR] Could not list dirs in {vm_name}: {e}")
                return
            if proc.stderr.strip():
                self.log.emit(f"[ERROR] Listing dirs failed for {vm_name}:\n{proc.stderr.strip()}")
                return

            # 4) Filter to names like '500' or '500-749'
            dir_names = [n.strip() for n in proc.stdout.splitlines() if n.strip()]
            dir_names = [n for n in dir_names if re.fullmatch(r'\d+(?:-\d+)?', n)]
            if not dir_names:
                self.log.emit(f"[INFO] No matching subfolders under '{self.guest_scripts_path}' in {vm_name}.")
                return
            self.log.emit(f"[INFO] Will copy {len(dir_names)} subfolder(s): {', '.join(dir_names)}")

            # 5) Copy each matching folder into dest_vm_dir
            for sub in dir_names:
                guest_dir   = os.path.join(self.guest_scripts_path, sub)
                host_subdir = os.path.join(dest_vm_dir, sub)
                cmd_copy = [
                    "VBoxManage", "guestcontrol", vm_name, "copyfrom",
                    "--username", self.username, "--password", self.password,
                    "--recursive",
                    guest_dir,
                    host_subdir
                ]
                try:
                    c = subprocess.run(cmd_copy, capture_output=True, text=True, timeout=300)
                except Exception as e:
                    self.log.emit(f"[ERROR] copyfrom '{sub}' failed: {e}")
                    continue
                if c.stderr.strip():
                    self.log.emit(f"[ERROR] copyfrom stderr for '{sub}': {c.stderr.strip()}")
                    continue
                if c.returncode != 0:
                    self.log.emit(f"[ERROR] copyfrom returned {c.returncode} for '{sub}'")
                    continue
                self.log.emit(f"[OK] Pulled '{sub}' → '{host_subdir}'")

        # 6) Run in parallel
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(process_vm, vm): vm for vm in self.vms}
            for fut in futures:
                try:
                    fut.result()
                except Exception as e:
                    vm = futures[fut]
                    self.log.emit(f"[EXCEPTION] VM {vm}: {e}")

        self.log.emit("\n[INFO] All tasks completed.")
        self.finished.emit()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("VM Scripts Folder Collector")
        self.resize(700, 700)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # --- Configuration Form ---
        form = QFormLayout()
        self.username_edit = QLineEdit()
        self.password_edit = QLineEdit(); self.password_edit.setEchoMode(QLineEdit.Password)
        self.host_root_edit = QLineEdit()
        host_btn = QPushButton("Browse…"); host_btn.clicked.connect(self.browse_host_root)
        host_layout = QHBoxLayout(); host_layout.addWidget(self.host_root_edit); host_layout.addWidget(host_btn)
        self.guest_path_edit = QLineEdit()
        # New: unique folder name
        self.unique_folder_edit = QLineEdit()

        form.addRow("Username:", self.username_edit)
        form.addRow("Password:", self.password_edit)
        form.addRow("Host Root Folder:", host_layout)
        form.addRow("Guest Scripts Path (in VM):", self.guest_path_edit)
        form.addRow("Unique Folder Name:", self.unique_folder_edit)

        layout.addLayout(form)

        # --- Buttons ---
        btn_layout = QHBoxLayout()
        self.save_btn    = QPushButton("Save Settings")
        self.save_btn.clicked.connect(self.save_config)
        self.refresh_btn = QPushButton("Refresh VMs")
        self.refresh_btn.clicked.connect(self.refresh_vms)
        self.start_btn   = QPushButton("Start Collecting Folders")
        self.start_btn.clicked.connect(self.start_collect)
        btn_layout.addWidget(self.save_btn)
        btn_layout.addWidget(self.refresh_btn)
        btn_layout.addWidget(self.start_btn)
        layout.addLayout(btn_layout)

        # --- VM List & Log ---
        layout.addWidget(QLabel("Running VMs (multi‑select):"))
        self.vm_list = QListWidget()
        self.vm_list.setSelectionMode(QListWidget.MultiSelection)
        layout.addWidget(self.vm_list)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        layout.addWidget(self.log_output)

        self.runner = None
        self.load_config()
        self.refresh_vms()

    def load_config(self):
        if os.path.isfile(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r') as f:
                    cfg = json.load(f)
                self.username_edit.setText(cfg.get('username', ''))
                self.password_edit.setText(cfg.get('password', ''))
                self.host_root_edit.setText(cfg.get('host_root', ''))
                self.guest_path_edit.setText(cfg.get('guest_path', ''))
                self.unique_folder_edit.setText(cfg.get('unique_folder', ''))
                self.log_output.append("[INFO] Loaded previous settings.")
            except Exception as e:
                self.log_output.append(f"[WARN] Could not load config: {e}")

    def save_config(self):
        cfg = {
            'username':      self.username_edit.text(),
            'password':      self.password_edit.text(),
            'host_root':     self.host_root_edit.text(),
            'guest_path':    self.guest_path_edit.text(),
            'unique_folder': self.unique_folder_edit.text(),
        }
        try:
            with open(CONFIG_FILE, 'w') as f:
                json.dump(cfg, f, indent=2)
            self.log_output.append("[INFO] Settings saved.")
        except Exception as e:
            self.log_output.append(f"[ERROR] Could not save config: {e}")

    def browse_host_root(self):
        path = QFileDialog.getExistingDirectory(self, "Select Host Root Folder")
        if path:
            self.host_root_edit.setText(path)

    def refresh_vms(self):
        self.vm_list.clear()
        try:
            out = subprocess.check_output(
                ["VBoxManage", "list", "runningvms"],
                stderr=subprocess.DEVNULL, text=True
            )
            for line in out.splitlines():
                if line.startswith('"'):
                    name = line.split('"')[1]
                    item = QListWidgetItem(name)
                    item.setSelected(True)
                    self.vm_list.addItem(item)
            if not self.vm_list.count():
                self.log_output.append("[INFO] No running VMs found.")
        except Exception as e:
            self.log_output.append(f"[ERROR] Could not list VMs: {e}")

    def start_collect(self):
        user          = self.username_edit.text().strip()
        pwd           = self.password_edit.text()
        host          = self.host_root_edit.text().strip()
        guest         = self.guest_path_edit.text().strip()
        unique_folder = self.unique_folder_edit.text().strip()

        # require unique folder name as well
        if not all([user, pwd, host, guest, unique_folder]):
            self.log_output.append("[WARN] Fill in all fields (including Unique Folder Name) before starting.")
            return

        vms = [it.text() for it in self.vm_list.selectedItems()]
        if not vms:
            self.log_output.append("[WARN] No VMs selected.")
            return

        # ensure config is saved before running
        self.save_config()

        self.start_btn.setEnabled(False)
        self.log_output.append("[INFO] Launching folder collection…")

        self.runner = TaskRunner(
            vms=vms,
            username=user,
            password=pwd,
            host_root=host,
            guest_scripts_path=guest,
            unique_folder_name=unique_folder,
            max_workers=None
        )
        self.runner.log.connect(self.log_output.append)
        self.runner.finished.connect(self.on_finished)
        self.runner.start()

    def on_finished(self):
        self.log_output.append("[INFO] Operation complete.")
        self.start_btn.setEnabled(True)

def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
