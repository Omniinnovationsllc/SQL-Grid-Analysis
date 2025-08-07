#!/usr/bin/env python3
import sys
import os
import tempfile
import shutil
import sqlite3
import subprocess
from datetime import datetime
import tkinter as tk
from tkinter import filedialog
import concurrent.futures

# ─── CONFIGURE YOUR EXACT GUID MAPPINGS ──────────────────────────────────────
# For each tab name (lowercase), list:
#   category       – the CategoryName in the DB
#   select_guids   – the one GUID you want ON
#   deselect_guids – any GUIDs you want OFF (usually the gas one)
# The script will also clear out *all* other options in that category first.
MAPPINGS = {
    "induction cooktop": {
        "category": "Cooking Range",
        "select_guids":   ["e8656c28-3e0a-4cd5-b949-c6f52ad00498"],
        "deselect_guids": ["25de59b4-b9f5-400e-a744-092765e60261"],
    },
    "electric dryer": {
        "category": "Clothes Dryer",
        "select_guids":   ["aaf79c0d-c008-48e8-a20b-970b15b306a2"],
        "deselect_guids": ["f5becca1-2012-43c7-b3b9-52dbeb6545a7"],
    },
    "hp dryer, ventless": {
        "category": "Clothes Dryer",
        "select_guids":   ["95b53916-9013-4eb7-a6d0-846a28b2cbb3"],
        "deselect_guids": ["f5becca1-2012-43c7-b3b9-52dbeb6545a7"],
    },
}
# ─────────────────────────────────────────────────────────────────────────────

def extract_beopt(beopt_file, out_dir):
    """Try zip; if not, fallback to 7z."""
    import zipfile
    try:
        with zipfile.ZipFile(beopt_file, "r") as z:
            z.extractall(out_dir)
    except zipfile.BadZipFile:
        subprocess.run(["7z", "x", beopt_file, f"-o{out_dir}", "-y"], check=True)

def pack_beopt(src_dir, out_beopt):
    """Re-pack src_dir into out_beopt with 7z."""
    if os.path.exists(out_beopt):
        os.remove(out_beopt)
    subprocess.run(["7z", "a", "-t7z", out_beopt, "."], cwd=src_dir, check=True)

def process_beopt(in_beopt, out_beopt=None):
    if not os.path.isfile(in_beopt):
        raise FileNotFoundError(f"Cannot find {in_beopt!r}")
    if out_beopt is None:
        out_beopt = in_beopt

    work = tempfile.mkdtemp(prefix="beopt_")
    try:
        # 1) extract
        extract_beopt(in_beopt, work)

        # 2) locate .Project.sqlite
        proj = None
        for r,_,fs in os.walk(work):
            for f in fs:
                if f.lower().endswith(".project.sqlite"):
                    proj = os.path.join(r, f)
                    break
            if proj:
                break
        if not proj:
            raise FileNotFoundError("No *.Project.sqlite found inside the .beopt")

        # 3) connect & toggle
        conn = sqlite3.connect(proj)
        cur  = conn.cursor()
        now  = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # scan every design
        cur.execute("SELECT DesignID, DesignName FROM BEoptDesign")
        for did, dname in cur.fetchall():
            key = dname.strip().lower()
            if key not in MAPPINGS:
                continue
            cfg = MAPPINGS[key]
            cat = cfg["category"]

            # a) clear out *all* options in this category
            cur.execute(f"""
                UPDATE BEoptDesignOption
                   SET IsSelected = 0,
                       ChangeDate = ?
                 WHERE DesignID = ?
                   AND OptionGUID IN (
                     SELECT o.OptionGUID
                       FROM "Option" o
                       JOIN Category c ON o.CategoryID = c.CategoryID
                      WHERE c.CategoryName = ?
                   )
            """, (now, did, cat))

            # b) explicitly clear any unwanted GUIDs
            for g in cfg["deselect_guids"]:
                cur.execute("""
                    UPDATE BEoptDesignOption
                       SET IsSelected = 0,
                           ChangeDate = ?
                     WHERE DesignID = ?
                       AND OptionGUID = ?
                """, (now, did, g))

            # c) explicitly select the one you want
            for g in cfg["select_guids"]:
                cur.execute("""
                    UPDATE BEoptDesignOption
                       SET IsSelected = 1,
                           ChangeDate = ?
                     WHERE DesignID = ?
                       AND OptionGUID = ?
                """, (now, did, g))

        conn.commit()
        conn.close()

        # 4) re-pack into .beopt
        pack_beopt(work, out_beopt)
        print(f"✔ Updated .beopt written to: {out_beopt}")

    finally:
        shutil.rmtree(work)

def choose_via_gui():
    root = tk.Tk(); root.withdraw()
    inp = filedialog.askopenfilename(
        title="Select .beopt to automate",
        filetypes=[("BEopt files","*.beopt"),("All files","*.*")]
    )
    if not inp:
        sys.exit("No input selected.")
    default = os.path.splitext(os.path.basename(inp))[0] + "_updated.beopt"
    out = filedialog.asksaveasfilename(
        title="Save updated .beopt as…",
        initialfile=default,
        filetypes=[("BEopt files","*.beopt"),("All files","*.*")]
    )
    if not out:
        out = inp
    return inp, out

if __name__ == "__main__":
    # No args → batch‐process everything under Instances/ (except Archives), in parallel
    if len(sys.argv) == 1:
        # get the directory that contains this script
        script_dir = os.path.dirname(os.path.abspath(__file__))
        # go one level up to the project root
        project_root = os.path.dirname(script_dir)
        # now look for Instances alongside that
        instances_dir = os.path.join(project_root, "Instances")

        if not os.path.isdir(instances_dir):
            sys.exit(f"No Instances directory found at {instances_dir!r}")

        beopt_files = []
        for dirpath, dirnames, filenames in os.walk(instances_dir):
            rel_path = os.path.relpath(dirpath, instances_dir)
            # skip any top‐level 'archives' folder
            if rel_path.split(os.sep)[0] == "archives":
                continue
            for f in filenames:
                if f.lower().endswith(".beopt"):
                    beopt_files.append(os.path.join(dirpath, f))

        if not beopt_files:
            print(f"No .beopt files found in '{instances_dir}' (excluding 'archives').")
            sys.exit(0)

        print(f"Found {len(beopt_files)} .beopt files; processing with up to 9 parallel workers...")
        with concurrent.futures.ProcessPoolExecutor(max_workers=9) as executor:
            future_to_file = {executor.submit(process_beopt, bf): bf for bf in beopt_files}
            for future in concurrent.futures.as_completed(future_to_file):
                bf = future_to_file[future]
                try:
                    future.result()
                except Exception as exc:
                    print(f"❌ Error processing {bf}: {exc}", file=sys.stderr)
        print("✔ All processing complete.")

    # One or two args → behave exactly as before
    elif len(sys.argv) == 2:
        inp, out = sys.argv[1], None
        process_beopt(inp, out)
    elif len(sys.argv) == 3:
        inp, out = sys.argv[1], sys.argv[2]
        process_beopt(inp, out)
    else:
        inp, out = choose_via_gui()
        process_beopt(inp, out)
