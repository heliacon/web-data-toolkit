"""Run folders: every result is saved with its rows, its SQL and a manifest, and shown in the terminal or as JSON."""
import csv
import datetime as dt
import hashlib
import json
import os
import re

from .config import ROOT
from .files import read_json, write_json, write_text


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


def property_name(site_url):
    """A property as part of a file name, such as example.com-1a2b3c4d. The letters at the end come from the whole property, so
    sc-domain:example.com, https://example.com/ and https://example.com/shop/ each have a name of their own."""
    words = re.sub(r"(?:[^a-z0-9.]|\.\.)+", "-", re.sub(r"^(sc-domain:|https?://)", "", site_url.lower())).strip("-.")[:40].strip("-.")
    return f"{words or 'site'}-{hashlib.sha256(site_url.encode()).hexdigest()[:8]}"


def about_another_site(folder, cfg):
    """The property a saved run is about, when it isn't the one in the config. Nothing for a run from before 1.5, which doesn't say."""
    inside = [folder, *(os.path.join(folder, name) for name in sorted(os.listdir(folder)))] if os.path.isdir(folder) else []
    for run in inside:
        if os.path.exists(os.path.join(run, "manifest.json")):
            site = read_json(os.path.join(run, "manifest.json")).get("site_url")
            if site and site != cfg["site_url"]:
                return site
    return None


REFRESH = "refresh.json"


def refreshes(root, scope, end):
    """(the refreshes in root with this scope up to end, oldest first, how many don't say which property they're for). Each one is its
    record with its folder. The property is read from the record and never from the name of the folder."""
    found, unknown = [], 0
    for name in os.listdir(root) if os.path.isdir(root) else ():
        folder = os.path.join(root, name)
        if not re.match(r"refresh-\d{4}-\d\d-\d\d-", name) or not os.path.isdir(folder):
            continue
        try:
            record = read_json(os.path.join(folder, REFRESH))
            right = all(record[key] == value for key, value in scope.items())
            dt.date.fromisoformat(record["end"]), record["start"] + record["engine"] + record["made"], list(record["excluded_days"])
        except (OSError, ValueError, KeyError, TypeError):           # from before 1.5, or not whole
            unknown += bool(re.match(rf"refresh-\d{{4}}-\d\d-\d\d-{re.escape(scope['search_type'])}-{scope['days']}d(-|$)", name))
            continue
        if right and record["end"] <= end:
            found.append(dict(record, name=name, folder=folder))
    return sorted(found, key=lambda one: (one["end"], one["made"], one["name"])), unknown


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
    manifest = {key: res[key] for key in ("report", "label", "notes", "windows", "bytes_processed", "search_type", "excluded_days", "filters", "site_url") if key in res}
    manifest.update(extra)
    manifest["rows"] = len(rows)
    manifest["query_sha256"] = hashlib.sha256(res["sql"].encode()).hexdigest()
    write_json(os.path.join(folder, "manifest.json"), manifest)
    return folder


def sql_files(sites):
    """(what goes in query.sql, {file name: SQL}) for a table over several sites. Each site gets its name in "sql", and a hash. A property can
    be in two configs, so a second one gets a number."""
    files, every = {}, []
    for one in sites:
        name = base = f"query-{property_name(one['site_url'])}"
        while name + ".sql" in files:
            name = f"{base}-{sum(other.startswith(base) for other in files) + 1}"
        sql = one.pop("queries")
        one.update(sql=name + ".sql", query_sha256=hashlib.sha256(sql.encode()).hexdigest())
        files[one["sql"]] = sql
        every.append(f"-- {one['site_url']}, also in {one['sql']}\n{sql}")
    return "\n;\n".join(every), files


def save_sql(folder, files):
    for name, sql in files.items():
        write_text(os.path.join(folder, name), sql + "\n")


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
