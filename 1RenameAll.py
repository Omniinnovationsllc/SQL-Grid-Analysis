#!/usr/bin/env python3
"""
BEopt .beopt Batch Processor with Full Debugging (console version, parallel up to 4 workers)

Automatically processes all .beopt archives under the "Instances" folder
one level up from this script, ignoring any subfolders named "archive".  
Unpacks each, logs detailed debug info at every step, appends " (Basic)"
to every CaseName in its BEoptCase table inside Projects.sqlite, and repacks
back to the same .beopt file—processing up to 4 archives in parallel.
"""

import os
import sys
import tempfile
import shutil
import logging
import sqlite3
import py7zr
import concurrent.futures

# set up root logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
# file handler
fh = logging.FileHandler('beopt_batch_processor.log', mode='a')
fh.setLevel(logging.DEBUG)
fh.setFormatter(logging.Formatter('%(asctime)s %(levelname)s: %(message)s'))
logger.addHandler(fh)
# console handler
ch = logging.StreamHandler()
ch.setLevel(logging.INFO)
ch.setFormatter(logging.Formatter('%(asctime)s %(levelname)s: %(message)s'))
logger.addHandler(ch)

def process_beopt(beopt_path):
    """Extract, modify, and repack a .beopt (7z) archive in place, with detailed debug logging."""
    temp_dir = None
    try:
        logger.info("=== Processing %s ===", beopt_path)

        # 1) Extract archive
        temp_dir = tempfile.mkdtemp(prefix="beopt_")
        logger.debug("Extracting archive to temporary directory: %s", temp_dir)
        with py7zr.SevenZipFile(beopt_path, mode='r') as archive:
            all_infolist = archive.list()
            logger.debug("Archive contents before extraction (%d entries):", len(all_infolist))
            for info in all_infolist[:10]:
                logger.debug("  %s", info.filename)
            if len(all_infolist) > 10:
                logger.debug("  ... and %d more entries", len(all_infolist) - 10)
            archive.extractall(path=temp_dir)

        # log extracted file tree
        extracted_files = []
        for root, dirs, files in os.walk(temp_dir):
            for f in files:
                rel = os.path.relpath(os.path.join(root, f), temp_dir)
                extracted_files.append(rel)
        logger.debug("Total extracted files: %d", len(extracted_files))
        for rel in extracted_files[:10]:
            logger.debug("  extracted: %s", rel)
        if len(extracted_files) > 10:
            logger.debug("  ... and %d more files", len(extracted_files) - 10)

        # 2) Find the SQLite DB
        sqlite_path = None
        for root, _, files in os.walk(temp_dir):
            for f in files:
                if f.lower().endswith("projects.sqlite") or f.lower().endswith("project.sqlite"):
                    sqlite_path = os.path.join(root, f)
                    break
            if sqlite_path:
                break
        if not sqlite_path:
            raise FileNotFoundError("Could not find Projects.sqlite in the archive.")
        logger.debug("Found SQLite database at %s", sqlite_path)

        # 3) Update BEoptCase table with debug of before/after values
        conn = sqlite3.connect(sqlite_path)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='BEoptCase';")
        if cur.fetchone() is None:
            conn.close()
            raise RuntimeError("Table 'BEoptCase' not found.")
        # log count
        cur.execute("SELECT COUNT(*) FROM BEoptCase;")
        count = cur.fetchone()[0]
        logger.debug("Number of rows in BEoptCase before update: %d", count)
        # sample before
        cur.execute("SELECT CaseName FROM BEoptCase LIMIT 5;")
        before_samples = [row[0] for row in cur.fetchall()]
        logger.debug("Sample CaseName before update: %r", before_samples)
        # perform update
        cur.execute("UPDATE BEoptCase SET CaseName = CaseName || ' (Basic)';")
        conn.commit()
        # sample after
        cur.execute("SELECT CaseName FROM BEoptCase LIMIT 5;")
        after_samples = [row[0] for row in cur.fetchall()]
        logger.debug("Sample CaseName after update: %r", after_samples)
        conn.close()

        # 4) Repack into a new .beopt and replace original
        tmp_out = beopt_path + ".tmp"
        logger.debug("Repacking files into temporary archive %s", tmp_out)
        with py7zr.SevenZipFile(tmp_out, mode='w') as archive:
            to_pack = []
            for root, _, files in os.walk(temp_dir):
                for f in files:
                    full = os.path.join(root, f)
                    rel = os.path.relpath(full, temp_dir)
                    to_pack.append((full, rel))
            logger.debug("Total files to repack: %d", len(to_pack))
            for full, rel in to_pack[:10]:
                logger.debug("  adding: %s", rel)
                archive.write(full, rel)
            if len(to_pack) > 10:
                logger.debug("  ... and %d more files", len(to_pack) - 10)
        shutil.move(tmp_out, beopt_path)
        logger.info("Repacked and replaced original archive: %s", beopt_path)

        return True, None

    except Exception as e:
        logger.exception("Error during processing of %s", beopt_path)
        return False, str(e)

    finally:
        if temp_dir and os.path.isdir(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)
            logger.debug("Cleaned up temporary directory %s", temp_dir)

def main():
    # determine the "Instances" folder one level up from this script
    script_dir = os.path.dirname(os.path.abspath(__file__))
    parent_dir = os.path.dirname(script_dir)
    instances_dir = os.path.join(parent_dir, "Instances")
    if not os.path.isdir(instances_dir):
        logger.error("Instances directory not found: %s", instances_dir)
        sys.exit(1)

    # gather all .beopt files under Instances, skipping any "archive" subfolders
    beopt_paths = []
    for dirpath, dirnames, filenames in os.walk(instances_dir, topdown=True):
        # remove any "archive" directories so os.walk will skip them
        dirnames[:] = [d for d in dirnames if d.lower() != "archive"]
        for fname in filenames:
            if fname.lower().endswith(".beopt"):
                beopt_paths.append(os.path.join(dirpath, fname))

    logger.info("Found %d .beopt file(s) to process under %s", len(beopt_paths), instances_dir)

    # process up to 4 at a time
    success_count = 0
    fail_details = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=9) as executor:
        futures = {executor.submit(process_beopt, path): path for path in beopt_paths}
        for fut in concurrent.futures.as_completed(futures):
            path = futures[fut]
            ok, err = fut.result()
            if ok:
                success_count += 1
            else:
                fail_details.append((path, err))

    # print summary
    if not fail_details:
        logger.info("Batch complete: %d succeeded, 0 failed", success_count)
        print(f"Successfully processed {success_count} .beopt file(s).")
    else:
        logger.warning("Batch complete with errors: %d succeeded, %d failed", success_count, len(fail_details))
        print(f"Processed: {success_count} succeeded, {len(fail_details)} failed.")
        for path, err in fail_details:
            print(f"{os.path.basename(path)}: {err}")

if __name__ == "__main__":
    main()
