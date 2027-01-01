"""The second half of setup.sh and setup.ps1: the environment, the packages, the sample data and what to do next.

  ./setup.sh                                      finds a Python and then runs this file
  python3 -m toolkit.install                      the same, with the Python that you start it with

It changes no system software. It says that the installation is complete after every package imports and the sample gives the right answer."""
import argparse
import json
import os
import subprocess
import sys

from . import environment as E
from .mcp_server import VERSION

START, END = "2026-11-10", "2026-11-30"                    # demo.SINCE_DROP
CONFIG = "demo/config.json"
OVERVIEW = "queries/site/site_overview.sql"
DATES = ("--set", f"2026-09-01={START}", "--set", f"2026-09-30={END}")
DIAGNOSIS = "Clicks fell from 29.3 to 9.0 a day."
TOTALS = {"clicks": 189, "impressions": 3150}


def toolkit(*words):
    """Runs one of the toolkit's commands in the environment and returns what it printed."""
    env = {name: value for name, value in os.environ.items() if name not in ("PYTHONPATH", "PYTHONHOME")}
    done = subprocess.run([str(E.env_python()), "-m", *words], cwd=str(E.ROOT), env=dict(env, PYTHONUTF8="1"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    if done.returncode != 0:
        raise E.Problem("WDT110", f"the sample data did not work: {' '.join(words[:3])} stopped with {done.stderr.strip()[-500:]}",
                        "Download the toolkit again into a new folder and run the setup there")
    return done.stdout


def sample():
    """Makes the sample, asks it two questions and compares the answers with the known ones. Returns the short summary of the diagnosis."""
    toolkit("toolkit.demo")
    said = toolkit("toolkit.run", "ask", "diagnose", "--start", START, "--end", END, "--config", CONFIG, "--out", "demo/runs")
    short = said.split("## In short")[-1].split("## Findings")[0].strip()
    rows = json.loads(toolkit("toolkit.run", "sqlfile", OVERVIEW, *DATES, "--config", CONFIG, "--out", "demo/runs", "--json"))["rows"]
    if DIAGNOSIS not in short or {name: rows[0][name] for name in TOTALS} != TOTALS:
        raise E.Problem("WDT110", "the sample data gave another answer than it should", "Download the toolkit again into a new folder and run the setup there")
    return short


def finish(short):
    python = E.shown_python()
    run = f"{python} -m toolkit.run"
    files = sum(1 for folder in ("site", "url") for _ in (E.ROOT / "queries" / folder).rglob("*.sql"))
    return f"""
The installation is complete.

The sample works. Its data is made up and covers one small site. 10 to 30 November 2026 against the 21 days before:
{short}
The SQL report for the same dates has {TOTALS['clicks']} clicks from {TOTALS['impressions']:,} impressions.

SQL files: {files} reports in queries/site and queries/url. To run one on the sample:
  {run} sqlfile {OVERVIEW} {' '.join(DATES)} --config {CONFIG}

Dashboard. Start it with this command and open the address that it prints:
  {run} dashboard --serve --config {CONFIG}
It keeps running in this terminal. Press Ctrl+C to stop it.
To open it again later, go back to the folder and use the same command:
  cd {E.quoted(E.ROOT)}

You can stop here. The sample needs no Google account.
To connect your own Search Console data later, see docs/quick-start.md.
To check this installation at any time: {python} -m toolkit.doctor"""


def main(argv=None):
    parser = argparse.ArgumentParser(prog="toolkit.install", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--this-python", action="store_true", help="use the version of this Python, also when .venv has another one")
    args = parser.parse_args(argv)
    say = lambda text: print(f"\n==> {text}", flush=True)
    try:
        if E.too_old():
            raise E.too_old()
        print(f"Web Data Toolkit {VERSION}\nPython {E.dotted(sys.version_info[:3])} at {E.base_python()}", flush=True)
        found = E.make_ready(say, sys.version_info[:2] if args.this_python else None)
        say(f"The environment in .venv is ready. It has Python {E.dotted(found['version'])}, all {len(E.requirements())} packages import and pip check found no conflict.")
        say("Try the sample data.")
        print(finish(sample()), flush=True)
    except E.Problem as problem:
        return E.stop(problem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
