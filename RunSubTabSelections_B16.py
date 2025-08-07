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

# ─── FULL DEBUG LOGGING ENABLED ──────────────────────────────────────────────

# ─── CONFIGURE YOUR EXACT GUID MAPPINGS ──────────────────────────────────────
# For each design name (lowercase), list one or more mapping dicts.
# Then we pull out the “reference” mappings into default_cfgs
MAPPINGS = {
    "induction cooktop": [
        {
            "category": "Cooking Range",
            "select_guids":   ["e8656c28-3e0a-4cd5-b949-c6f52ad00498"],
            "deselect_guids": ["25de59b4-b9f5-400e-a744-092765e60261"],
        },
    ],
    "electric dryer": [
        {
            "category": "Clothes Dryer",
            "select_guids":   ["aaf79c0d-c008-48e8-a20b-970b15b306a2"],
            "deselect_guids": ["f5becca1-2012-43c7-b3b9-52dbeb6545a7"],
        },
    ],
    "hp dryer, ventless": [
        {
            "category": "Clothes Dryer",
            "select_guids":   ["95b53916-9013-4eb7-a6d0-846a28b2cbb3"],
            "deselect_guids": ["f5becca1-2012-43c7-b3b9-52dbeb6545a7"],
        },
    ],
    # these are your “reference” adjustments
    "reference": [
        {
            "category": "Windows",
            "select_guids":   ["0e9a779d-44f4-4032-93ba-0aa7bf751e8f"],
            "deselect_guids": ["89719723-aff1-44cc-b1b9-65b84e300b89"],
        },
        {
            "category": "Air Leakage",
            "select_guids":   ["23c19ad8-5634-43c4-b1c3-6550e83db0d9"],
            "deselect_guids": ["aff21bce-05ef-43e0-a372-b58b66cd87e4"],
        },
        {
            "category": "Central Air Conditioner",
            "select_guids":   ["8c1547d9-c100-4a58-b486-9d7f5dddc5ad"],
            "deselect_guids": ["897f5198-2c44-4248-8833-3acbc3311b1b"],
        },
        {
            "category": "Ducts",
            "select_guids":   ["b08febbb-b5ac-4dd2-8910-c36a1186b077"],
            "deselect_guids": ["3374bfdf-7d5b-42b8-8782-d596738483ca"],   
        },
        {
            "category": "Refrigerator",
            "select_guids":   ["9466f213-a283-45e2-a154-928f7486257f"],
            "deselect_guids": ["2964638e-1241-4f97-ae3a-59f884d9543c"],
        },
    ],
}

# Pull out your “reference” defaults so we can apply them to *every* case
default_cfgs = MAPPINGS.pop("reference", [])

def extract_beopt(beopt_file, out_dir):
    """Try zip; if not, fallback to 7z."""
    import zipfile
    try:
        print(f"[DEBUG] Extracting '{beopt_file}' with zipfile …")
        with zipfile.ZipFile(beopt_file, "r") as z:
            z.extractall(out_dir)
    except zipfile.BadZipFile:
        print(f"[DEBUG] zipfile failed; extracting '{beopt_file}' with 7z …")
        subprocess.run(["7z", "x", beopt_file, f"-o{out_dir}", "-y"], check=True)

def pack_beopt(src_dir, out_beopt):
    """Re-pack src_dir into out_beopt with 7z."""
    print(f"[DEBUG] Re-packing directory '{src_dir}' → '{out_beopt}' …")
    if os.path.exists(out_beopt):
        os.remove(out_beopt)
    subprocess.run(["7z", "a", "-t7z", out_beopt, "."], cwd=src_dir, check=True)

def process_beopt(in_beopt, out_beopt=None):
    print(f"\n[DEBUG] ===== Processing BEopt =====")
    print(f"[DEBUG] Input file : {in_beopt}")
    if out_beopt:
        print(f"[DEBUG] Output file: {out_beopt}")
    else:
        print(f"[DEBUG] In-place update")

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
        print(f"[DEBUG] Found SQLite DB at '{proj}'")

        # 3) connect & toggle
        conn = sqlite3.connect(proj)
        cur  = conn.cursor()
        now  = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[DEBUG] Current timestamp for ChangeDate: {now}")

        # show all designs
        cur.execute("SELECT DesignID, DesignName FROM BEoptDesign")
        designs = cur.fetchall()
        print(f"[DEBUG] Found {len(designs)} designs:")
        for did, dname in designs:
            print(f"         • ID {did}: '{dname}'")
        print(f"[DEBUG] Case-specific keys in MAPPINGS: {list(MAPPINGS.keys())}")
        print(f"[DEBUG] Default ('reference') mappings count: {len(default_cfgs)}")

        for did, dname in designs:
            key = dname.strip().lower()
            print(f"\n[DEBUG] -- DesignID={did}, Name='{dname}', key='{key}'")

            # only process if we have a case-specific mapping
            if key not in MAPPINGS:
                print(f"[DEBUG]    No case-specific mapping for '{key}'. Skipping.")
                continue

            # combine the case-specific + the default/reference mappings
            cfgs = MAPPINGS[key] + default_cfgs

            for cfg in cfgs:
                cat = cfg["category"]
                print(f"[DEBUG]   Applying category '{cat}' …")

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
                print(f"[DEBUG]     Cleared {cur.rowcount} rows for category '{cat}'")

                # b) explicitly deselect unwanted GUIDs
                for g in cfg.get("deselect_guids", []):
                    cur.execute("""
                        UPDATE BEoptDesignOption
                           SET IsSelected = 0,
                               ChangeDate = ?
                         WHERE DesignID = ?
                           AND OptionGUID = ?
                    """, (now, did, g))
                    print(f"[DEBUG]     Deselected GUID {g} ({cur.rowcount} row{'s' if cur.rowcount!=1 else ''})")

                # c) explicitly select the one(s) you want
                for g in cfg.get("select_guids", []):
                    cur.execute("""
                        UPDATE BEoptDesignOption
                           SET IsSelected = 1,
                               ChangeDate = ?
                         WHERE DesignID = ?
                           AND OptionGUID = ?
                    """, (now, did, g))
                    print(f"[DEBUG]     Selected GUID {g} ({cur.rowcount} row{'s' if cur.rowcount!=1 else ''})")

        conn.commit()
        print(f"[DEBUG] Changes committed to DB")
        conn.close()

        # 4) re-pack into .beopt
        pack_beopt(work, out_beopt)
        print(f"[DEBUG] ✔ Updated .beopt written to: {out_beopt}")

    finally:
        shutil.rmtree(work)
        print(f"[DEBUG] Cleaned up temp dir '{work}'")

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
    if len(sys.argv) == 1:
        # batch‐process everything under Instances/ in parallel
        script_dir   = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.dirname(script_dir)
        instances_dir = os.path.join(project_root, "Instances")

        if not os.path.isdir(instances_dir):
            sys.exit(f"No Instances directory found at {instances_dir!r}")

        beopt_files = []
        for dirpath, dirnames, filenames in os.walk(instances_dir):
            rel = os.path.relpath(dirpath, instances_dir)
            if rel.split(os.sep)[0].lower() == "archives":
                continue
            for f in filenames:
                if f.lower().endswith(".beopt"):
                    beopt_files.append(os.path.join(dirpath, f))

        if not beopt_files:
            print(f"No .beopt files found in '{instances_dir}' (excluding 'archives').")
            sys.exit(0)

        print(f"[DEBUG] Found {len(beopt_files)} .beopt files; launching up to 9 workers …")
        with concurrent.futures.ProcessPoolExecutor(max_workers=9) as executor:
            future_to_file = {executor.submit(process_beopt, bf): bf for bf in beopt_files}
            for future in concurrent.futures.as_completed(future_to_file):
                bf = future_to_file[future]
                try:
                    future.result()
                except Exception as exc:
                    print(f"[ERROR] Error processing {bf}: {exc}", file=sys.stderr)
        print("[DEBUG] ✔ All processing complete.")

    elif len(sys.argv) == 2:
        inp, out = sys.argv[1], None
        process_beopt(inp, out)
    elif len(sys.argv) == 3:
        inp, out = sys.argv[1], sys.argv[2]
        process_beopt(inp, out)
    else:
        inp, out = choose_via_gui()
        process_beopt(inp, out)
