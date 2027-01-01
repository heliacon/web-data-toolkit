"""Brings an installation up to date after you get a newer release. Without --write it only says what it would do.

  python3 -m toolkit.update --backup            only copy the configuration and your settings to backups/, before you get the new files
  python3 -m toolkit.update                     what it would change
  python3 -m toolkit.update --write             change it

It doesn't download a release. docs/install.md has the steps. The order is fixed: check the schema version of the database, copy the
configuration, update the packages, and only then migrate the database."""
import argparse
import os
import pathlib
import shutil
import sys
import time

from . import database, doctor, environment as E
from .mcp_server import VERSION

SETTINGS = ("GSC-setup/basic_gsc_pull.py", "GSC-setup/basic_big_query_pull.py")          # you put your property and dates in these


def own_config(path):
    """The user's configuration, or None. The sample's isn't worth a copy."""
    path = pathlib.Path(path) if path else E.ROOT / "toolkit" / "config.json"
    return path if path.exists() else None


def backup(config):
    """Copies the configuration and the pull scripts to a new folder in backups/. It never copies credentials or data."""
    folder = E.ROOT / "backups" / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    for path in [config] * bool(config) + [E.ROOT / name for name in SETTINGS]:
        shutil.copy2(str(path), str(folder / path.name))
    return folder


def main(argv=None):
    parser = argparse.ArgumentParser(prog="toolkit.update", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="the configuration to use, in place of toolkit/config.json")
    parser.add_argument("--backup", action="store_true", help="only make the copies")
    parser.add_argument("--write", action="store_true", help="make the changes")
    args = parser.parse_args(argv)
    try:
        if E.too_old():
            raise E.too_old()
        if args.config and not os.path.exists(args.config):
            raise E.Problem("WDT201", f"there is no configuration at {args.config}", "Correct the path after --config")
        config = own_config(args.config)
        if args.backup:
            print(f"Copied to {doctor.private(backup(config))}.")
            return 0
        path = version = None
        if config:
            cfg = doctor.load(str(config))
            file = E.ROOT / cfg.get("sqlite_db", "GSC-setup/gsc.db")
            if cfg.get("engine") != "bigquery" and file.exists():
                path, version = file, database.examine(str(file))[0]
        migrate = version is not None and version < database.SCHEMA_VERSION
        if not args.write:
            print(f"The update to {VERSION} would do this:\n- Copy " + ("the configuration and " if config else "") + "the settings in the pull scripts to backups/.\n"
                  "- Make the environment in .venv ready and install the latest versions of the packages in requirements.txt.")
            print(f"- Copy the database to backups/ and migrate it from schema version {version} to {database.SCHEMA_VERSION}." if migrate
                  else f"- Leave the database as it is. It has schema version {version}, which is the current one." if path else "- There is no database to migrate.")
            print("\nNothing has changed yet. To do it, add --write.")
            return 0
        folder = backup(config)
        print(f"Copied to {doctor.private(folder)}.", flush=True)
        E.make_ready(lambda text: print(f"==> {text}", flush=True))
        print("==> Install the latest versions of the packages.", flush=True)
        E.pip_install("--upgrade", "-r", "requirements.txt")
        problem, _found = E.examine()
        if problem:
            raise problem
        if migrate:
            print(f"==> Migrate the database to schema version {database.migrate(str(path), str(folder / path.name))}.", flush=True)
    except E.Problem as problem:
        return E.stop(problem)
    print()
    results = doctor.check(args.config)
    doctor.show(results)
    if any(result["status"] == "problem" for result in results):
        return 1
    print(f"\nThe update to {VERSION} is complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
