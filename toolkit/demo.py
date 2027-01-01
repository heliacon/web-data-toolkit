"""A synthetic Search Console history to try the toolkit on before you connect your own data.

  python3 -m toolkit.demo [folder]      writes <folder>/demo.db and <folder>/config.json (default folder: demo)

The history is the one the tests use, so every number in docs/tutorial.md can be checked:
  - 2024-11-01 to 2026-11-30, one property sc-domain:example.com, web search, desktop, United Kingdom
  - two pages and a brand query: /a with 10 clicks a day, /a/b with 5 clicks a day and "acme shoes"
  - one spike: 300 extra clicks on 2026-10-20 from a page and query called "spike"
  - one real drop: from 2026-11-10 page /a falls from 10 to 4 clicks a day at the same position
The data is made up. It is not a sample of any real site."""
import ast
import datetime as dt
import json
import pathlib
import sqlite3
import sys

from .environment import python_command, quoted

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "sc-domain:example.com"
FIRST, LAST = dt.date(2024, 11, 1), dt.date(2026, 11, 30)
SPIKE, DROP = dt.date(2026, 10, 20), dt.date(2026, 11, 10)
# The periods the tutorial, the website and the examples ask about
MONTH, AUTUMN = ("2026-11-03", "2026-11-30"), ("2026-10-01", "2026-11-30")
SINCE_DROP = (DROP.isoformat(), LAST.isoformat())


def schema(script="basic_gsc_pull.py"):
    """The SCHEMA string from a pull script, read without importing the Google client."""
    tree = ast.parse((ROOT / "GSC-setup" / script).read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "SCHEMA":
            return node.value.value
    raise RuntimeError(f"SCHEMA not found in GSC-setup/{script}")


def make_history(path):
    db = sqlite3.connect(path)
    db.executescript(schema())
    current_date = FIRST
    while current_date <= LAST:
        day = current_date.isoformat()
        page_a_clicks = 4 if current_date >= DROP else 10
        add_url_row = lambda url, query, clicks, impressions: db.execute(
            "INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (day, SITE, url, query, 0, 0, "gbr", "WEB", "DESKTOP", impressions, clicks, 3.0 * impressions))
        add_site_row = lambda query, anonymised, clicks, impressions: db.execute(
            "INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)",
            (day, SITE, query, anonymised, "gbr", "WEB", "DESKTOP", impressions, clicks, 3.0 * impressions))
        add_url_row("https://example.com/a", "q", page_a_clicks, 100)
        add_url_row("https://example.com/a/b", "q", 5, 50)
        add_site_row("acme shoes", 0, 4, 20)
        add_site_row("red shoes", 0, page_a_clicks + 1, 120)
        add_site_row("", 1, 0, 10)
        if current_date == SPIKE:
            add_url_row("https://example.com/spike", "spike", 300, 600)
            add_site_row("spike", 0, 300, 600)
        current_date += dt.timedelta(days=1)
    db.commit()
    db.close()


def demo_config(db_path):
    config = json.loads((ROOT / "toolkit" / "config.example.json").read_text())
    config.update({"engine": "sqlite", "sqlite_db": str(db_path), "site_url": SITE, "host": "example.com"})
    config["query_classes"]["brand_regex"] = "acme"
    return config


def main(folder="demo"):
    out = pathlib.Path(folder).resolve()
    out.mkdir(parents=True, exist_ok=True)
    db_path = out / "demo.db"
    # A fresh database each time gives the same history, so the tutorial's numbers hold.
    if db_path.exists():
        db_path.unlink()
    make_history(str(db_path))
    # In the toolkit's folder the paths are relative, so the demo still works when that folder moves and the command has no spaces to quote.
    inside = lambda path: path.relative_to(ROOT).as_posix() if ROOT in path.parents else path
    (out / "config.json").write_text(json.dumps(demo_config(inside(db_path)), indent=2) + "\n")
    print(f"wrote {db_path}\nwrote {out / 'config.json'}\n"
          f"next: {python_command()} -m toolkit.run ask diagnose --start {SINCE_DROP[0]} --end {SINCE_DROP[1]} --config {quoted(inside(out / 'config.json'))}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
