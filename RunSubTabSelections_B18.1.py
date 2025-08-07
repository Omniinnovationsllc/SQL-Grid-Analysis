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
            "category": "Wood Stud",
            "select_guids":   ["17758337-736c-43a0-b787-c44289c531c7"],
            "deselect_guids": ["53557d69-7938-4ffe-a052-059c5a207308"],
        },
        {
            "category": "Radiant Barrier",
            "select_guids":   ["90242e73-64e3-49b6-a7c8-2caecdd240c9"],
            "deselect_guids": ["f94996fc-2cfb-4483-89ea-3ee53c32ab76"],
        },
        {
            "category": "Windows",
            "select_guids":   ["d81f226b-94b0-4343-808d-1240fd441da7"],
            "deselect_guids": ["d25876f0-de98-4312-ac61-e9997d184a7f"],
        },
        {
            "category": "Air Leakage",
            "select_guids":   ["e0144d94-0a7d-49d6-8014-8dd634ff563b"],
            "deselect_guids": ["07f5d485-128f-4b60-8f1a-e3dc1dcea64f"],
        },
        {
            "category": "Dishwasher",
            "select_guids":   ["2072a2e8-13a0-41fb-892e-78237cf70084"],
            "deselect_guids": ["023c67dd-e586-4704-96b5-a3b9ffb969a0"],
        },
        {
            "category": "Unfinished Attic",
            "select_guids":   ["520ce42c-7a78-4254-aaa0-ed5afdb3002d"],
            "deselect_guids": ["8e97244a-a172-463e-8fe2-35d952d599db"],
        },
        {
            "category": "Clothes Washer",
            "select_guids":   ["51d7fef8-d3ae-48ad-bc3d-d13c689fdd98"],
            "deselect_guids": ["f50e5bb7-24a3-41a5-9fa1-06a5ffc3444b"],
        },
        {
            "category": "Mechanical Ventilation",
            "select_guids":   ["a117a06b-3d2a-4243-9d18-e3d6fe5c0627"],
            "deselect_guids": ["5ab35e68-890c-4472-ade7-0d12257545b2"],
        },
        {
            "category": "Ducts",
            "select_guids":   ["2587d2dc-1c5e-49ca-a2e3-5468cd356f2b"],
            "deselect_guids": ["f9dfb42d-c6ff-43d1-b8fb-9241f66e0b8e"],
        },
        {
            "category": "Roof Material",
            "select_guids":   ["968cfca6-8c1d-4224-8953-65c86a28e376"],
            "deselect_guids": ["95ad3613-ab6c-420c-ad93-97b9f39b3f74"],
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
        for r, _, fs in os.walk(work):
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
        cur = conn.cursor()
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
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


def choose_folder():
    """GUI prompt to select the root folder containing .beopt files."""
    root = tk.Tk()
    root.withdraw()
    folder = filedialog.askdirectory(
        title="Select folder containing .beopt files"
    )
    if not folder:
        sys.exit("No folder selected.")
    return folder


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
        # Batch‐process: user picks the folder to scan
        instances_dir = choose_folder()
        if not os.path.isdir(instances_dir):
            sys.exit(f"No directory found at {instances_dir!r}")

        beopt_files = []
        for dirpath, dirnames, filenames in os.walk(instances_dir):
            for f in filenames:
                if f.lower().endswith(".beopt"):
                    beopt_files.append(os.path.join(dirpath, f))

        if not beopt_files:
            print(f"No .beopt files found in '{instances_dir}'.")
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
