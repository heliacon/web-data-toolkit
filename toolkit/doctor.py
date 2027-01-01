"""Checks the installation and changes nothing.

  python3 -m toolkit.doctor                     every check, with a code and one repair step for each problem
  python3 -m toolkit.doctor --config FILE       with another configuration than toolkit/config.json
  python3 -m toolkit.doctor --json              the same as JSON

It never opens a credential file and never prints your property, so you can show its answer to somebody. The exit status is 0 without
problems and 1 with one or more. docs/install.md has the codes."""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

from . import environment as E
from .mcp_server import VERSION

CREDENTIALS = ("client_secret.json", "service_account.json")


def private(text):
    """The text without the name of the user's home folder."""
    return str(text).replace(str(E.ROOT) + os.sep, "").replace(str(pathlib.Path.home()), "~")


def strings(value):
    """Every text of the user's own in the configuration."""
    if isinstance(value, dict):
        return [text for name, entry in value.items() if name not in ("engine", "default_search_type") for text in strings(entry)]
    if isinstance(value, list):
        return [text for entry in value for text in strings(entry)]
    return [str(value)] if value not in (None, "") else []


def python_now(_config):
    if E.too_old():
        raise E.too_old()
    return f"{E.dotted(sys.version_info[:3])} at {sys.executable}"


def environment(_config):
    problem, found = E.examine()
    if problem:
        raise problem
    return f".venv has Python {E.dotted(found['version'])}, all {len(E.requirements())} packages import and pip check found no conflict"


def load(path):
    """The configuration, or a Problem. The message never has a value of the user's in it."""
    from .config import load_config
    from .files import read_json
    try:
        return load_config(path)
    except (SystemExit, OSError, UnicodeDecodeError) as error:
        said = str(error)
        try:
            values = strings(read_json(path))
        except (OSError, ValueError):
            values = []
        for value in sorted(values, key=len, reverse=True):
            said = said.replace(value, "(hidden)").replace(repr(value)[1:-1], "(hidden)") if len(value) > 3 else said
        raise E.Problem("WDT201", f"the configuration can't be used: {said}", "Correct that entry in the configuration")


def configuration(config):
    if config is None:
        return None, "no configuration yet. The sample data doesn't need one"
    load(config)
    return f"{private(config)} can be used"


def data(config):
    from .database import examine
    if config is None:
        return None, "no database yet"
    try:
        cfg = load(config)
    except E.Problem:
        return None, "not checked, because the configuration can't be used"
    if cfg.get("engine") == "bigquery":
        return "the reports read BigQuery" + ("" if shutil.which("bq") else ". The bq command is not on PATH, and the reports need it")
    version, first, last = examine(os.path.join(str(E.ROOT), cfg.get("sqlite_db", "GSC-setup/gsc.db")))
    return f"schema version {version}, " + (f"days from {first} to {last}" if first else "no data in it yet")


def catalogue(_config):
    from .playbooks import PLAYBOOKS
    from .reports import REPORTS
    listed = json.loads((E.ROOT / "site" / "reports.json").read_text(encoding="utf-8")) if (E.ROOT / "site" / "reports.json").exists() else {}
    there = [name for name in listed if (E.ROOT / name).is_file() and "SELECT" in (E.ROOT / name).read_text(encoding="utf-8").upper()]
    if not listed or len(there) < len(listed):
        raise E.Problem("WDT301", f"SQL files are missing: {', '.join(sorted(set(listed) - set(there))) or 'the list of them too'}", "Download this release again and put the files back")
    return f"{len(there)} SQL files, {len(REPORTS)} reports and {len(PLAYBOOKS)} playbooks"


def dashboard(_config):
    """Builds a dashboard from a new sample, in a folder that goes away."""
    with tempfile.TemporaryDirectory() as folder:
        for words in (("toolkit.demo", folder), ("toolkit.run", "dashboard", "--config", os.path.join(folder, "config.json"), "--out", os.path.join(folder, "runs"))):
            done = subprocess.run([sys.executable, "-m", *words], cwd=str(E.ROOT), env=dict(os.environ, PYTHONUTF8="1"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
            if done.returncode != 0:
                raise E.Problem("WDT302", f"a dashboard can't be made from the sample data: {done.stderr.strip()[-300:]}", "Download this release again and put the files back")
        pages = list(pathlib.Path(folder, "runs").rglob("dashboard.html"))
        if not pages or "<svg" not in pages[0].read_text(encoding="utf-8"):
            raise E.Problem("WDT302", "the dashboard of the sample data has no chart in it", "Download this release again and put the files back")
    return "a dashboard of the sample data can be made"


def connection(_config):
    """Only whether the files are there. They're never opened and nothing connects to Google."""
    folder = E.ROOT / "GSC-setup"
    there = [name for name in CREDENTIALS if (folder / name).exists()]
    empty = [name for name in there if not (folder / name).stat().st_size]
    if empty:
        raise E.Problem("WDT401", f"GSC-setup/{empty[0]} is empty", "Download the file from Google Cloud again, as in docs/credentials.md")
    if not there:
        return None, "no Google credential file. Only the pull scripts need one"
    signed_in = ", and an earlier sign-in is saved" if (folder / "token.json").exists() else ""
    return f"GSC-setup/{' and '.join(there)} is there{signed_in}. This check doesn't connect to Google"


CHECKS = [("Python", python_now), ("Environment", environment), ("Configuration", configuration), ("Database", data), ("Reports", catalogue),
          ("Dashboard", dashboard), ("Google", connection)]


def config_or_sample(path):
    """The configuration to check: the one that was named, toolkit/config.json or the one of the sample. None when there is none."""
    if path:
        return path
    return next((str(file) for file in (E.ROOT / "toolkit" / "config.json", E.ROOT / "demo" / "config.json") if file.exists()), None)


def check(config=None):
    """One dict for each check: its name, its status (ok, not set up or problem), what it found and for a problem the code and the repair."""
    config, results = config_or_sample(config), []
    for name, run in CHECKS:
        try:
            said = run(config)
            optional = isinstance(said, tuple)
            results.append({"name": name, "status": "not set up" if optional else "ok", "what": private(said[1] if optional else said)})
        except E.Problem as problem:
            results.append({"name": name, "status": "problem", "code": problem.code, "what": private(problem.what), "repair": private(problem.repair)})
            if problem.code == "WDT101":                  # the other checks need a newer Python
                break
    return results


def show(results):
    for result in results:
        print(f"{result['status']:<11} {result['name']:<14} " + (f"{result['code']}: " if "code" in result else "") + result["what"] + ".")
        if "repair" in result:
            print(f"{'':<27}Repair: {result['repair']}.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="toolkit.doctor", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="the configuration to check")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args(argv)
    results = check(args.config)
    problems = sum(result["status"] == "problem" for result in results)
    if args.json:
        print(json.dumps({"version": VERSION, "problems": problems, "checks": results}, indent=2))
    else:
        print(f"Web Data Toolkit {VERSION}\n")
        show(results)
        print(f"\n{problems} problem{'' if problems == 1 else 's'} found." if problems else "\nNo problems found.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
