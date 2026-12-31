"""Run folders: every result is saved with its rows, its SQL and a manifest, and shown in the terminal or as JSON."""
import csv
import datetime as dt
import hashlib
import json
import os
import re

from .config import ROOT
from .files import write_json, write_text


def new_folder(out_root, name):
    """Create and return out_root/name, or name-2, name-3 ... when it exists. Creating the folder is the check, so two
    runs started in the same second, even at the same moment, never share one."""
    os.makedirs(out_root, exist_ok=True)
    base = os.path.join(out_root, name)
    folder, suffix = base, 1
    while True:
        try:
            os.makedirs(folder)
            return folder
        except FileExistsError:
            suffix += 1
            folder = f"{base}-{suffix}"


def excluded_days(manifest):
    """The days a run left out. A run from before 1.4 only has them at the end of its label, which had no search in it then."""
    if "excluded_days" in manifest:
        return manifest["excluded_days"]
    found = re.search(r"; excluded days ([\d, -]+)$", manifest.get("label", ""))
    return found.group(1).split(", ") if found and not manifest.get("filters") else []


def save(res, out_root, name, extra):
    folder = new_folder(out_root, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "_" + name)
    rows = res["rows"]
    with open(os.path.join(folder, "result.csv"), "w", newline="") as file:
        if rows:
            columns = list(dict.fromkeys(column for row in rows for column in row))
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
    write_text(os.path.join(folder, "query.sql"), res["sql"] + "\n")
    manifest = {key: res[key] for key in ("report", "label", "notes", "windows", "bytes_processed", "search_type", "excluded_days", "filters") if key in res}
    manifest.update(extra)
    manifest["rows"] = len(rows)
    manifest["query_sha256"] = hashlib.sha256(res["sql"].encode()).hexdigest()
    write_json(os.path.join(folder, "manifest.json"), manifest)
    return folder


def show(res, out, as_json):
    if as_json:
        print(json.dumps({"label": res["label"], "notes": res["notes"], "rows": res["rows"], **{key: res[key] for key in ("also", "unchecked") if key in res}, "saved": out}, default=str))
        return
    print(res["label"])
    for note in res["notes"]:
        print("note:", note)
    rows = res["rows"]
    if rows:
        columns = list(dict.fromkeys(column for row in rows for column in row))
        print("\t".join(columns))
        for row in rows[:60]:
            print("\t".join("" if row.get(column) is None else str(row.get(column)) for column in columns))
        if len(rows) > 60:
            print(f"... {len(rows) - 60} more rows in result.csv")
    print(f"\nsaved: {os.path.relpath(out, ROOT)}")
