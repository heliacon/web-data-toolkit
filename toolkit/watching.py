"""Alerts that aren't about a page group: a pull that's late or has gaps, pages that dropped out of the index, and pages that keep falling.
A short message can go to a webhook, only when the config has one and --notify is used. It has counts in it and never a page or a search."""
import datetime as dt
import json
import urllib.parse
import urllib.request

from .opportunities import start_for

CHECKS = ("pulls", "index", "falls")
LATE, RECENT, FALLING = 5, 28, 84               # days behind today, days of index checks, and how recent the start of a lasting fall is


def chosen(text):
    names = [name.strip() for name in (text or "").split(",") if name.strip()]
    if names == ["all"]:
        return list(CHECKS)
    wrong = next((name for name in names if name not in CHECKS), None)
    if wrong:
        raise ValueError(f"--also can have {', '.join(CHECKS)} or all, and not {wrong!r}")
    return [name for name in CHECKS if name in names]


def late(run, end, today, excluded=()):
    """The last day with data against today, and days with none in the four weeks before it."""
    behind = (today - dt.date.fromisoformat(end)).days if today else 0
    if behind > LATE:
        yield "pulls", "the last day", f"the last day with data is {end}, {behind} days ago. Search Console is usually two or three days behind, so look at the pull"
    since = str(dt.date.fromisoformat(end) - dt.timedelta(days=RECENT - 1))
    have = {str(row["day"])[:10] for row in run("daily_both", since, end)["rows"] if row["period"] == "now"}
    gone = [day for day in (str(dt.date.fromisoformat(since) + dt.timedelta(days=n)) for n in range(RECENT)) if day not in have and day not in excluded and have and day > min(have)]
    for day in gone:
        yield "pulls", day, "no data on this day, so pull it again"


def dropped(run, end):
    since = str(dt.date.fromisoformat(end) - dt.timedelta(days=RECENT - 1))
    for row in run("index_changes", since, end)["rows"]:
        if row["what"] == "dropped out":
            yield "index", row["page"], f"out of Google's index between {row['checked_before']} and {row['checked_now']}: {row['state_now']}. It had {row['clicks']} clicks in the last {RECENT} days"


def lasting(run, end):
    """Pages whose clicks fell and stayed down, when the largest fall was lately and last year doesn't explain it."""
    since = str(dt.date.fromisoformat(end) - dt.timedelta(days=FALLING))
    for row in run("fading_pages", start_for("fading_pages", since, end), end)["rows"]:
        if row["kind"] == "fading" and row["last_year_clicks_per_day"] is not None and row["biggest_drop"] >= since:
            yield "falls", row["page"], f"from {row['clicks_per_day_peak']} clicks a day at its best to {row['clicks_per_day_now']}, and the largest fall started around {row['biggest_drop']}"


def look(names, run, end, today=None, excluded=()):
    """(rows of {check, subject, detail}, notes). run(report, start, end) gives a report. A check that can't be made is a note and never a clean result."""
    rows, notes = [], []
    for name in names:
        try:
            found = list({"pulls": lambda: late(run, end, today, excluded), "index": lambda: dropped(run, end), "falls": lambda: lasting(run, end)}[name]())
        except (SystemExit, ValueError) as error:
            notes.append(f"CHECK: {name} wasn't checked: {error}")
            continue
        rows += [{"check": check, "subject": subject, "detail": detail} for check, subject, detail in found]
        notes.append(f"{name}: {len(found) or 'nothing'} found")
    return rows, notes


def message(cfg, groups, rows):
    """Counts only. The name is the one in notify, so the site is only in it when you put it there."""
    words = {"pulls": ("problem with the data", "problems with the data"), "index": ("page out of the index", "pages out of the index"), "falls": ("page that keeps falling", "pages that keep falling")}
    counts = [f"{groups} page group{'' if groups == 1 else 's'} below what was expected"] if groups else []
    for check, (one, many) in words.items():
        found = sum(row["check"] == check for row in rows)
        if found:
            counts.append(f"{found} {one if found == 1 else many}")
    name = str(cfg.get("notify", {}).get("name") or "").strip()
    return f"Search alerts{' for ' + name if name else ''}: {', '.join(counts)}. The details are on the computer that runs the toolkit."


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args):
        return None


def notify(cfg, groups, rows, opener=None):
    """Sends the message to the webhook in the config. Returns what happened, for the screen."""
    address = str(cfg.get("notify", {}).get("webhook") or "")
    if not address:
        raise SystemExit('--notify needs "notify": {"webhook": "https://..."} in the config')
    if urllib.parse.urlsplit(address).scheme != "https":
        raise SystemExit("the webhook has to start with https://")
    if not groups and not rows:
        return "nothing was sent, because there are no alerts"
    request = urllib.request.Request(address, json.dumps({"text": message(cfg, groups, rows)}).encode(), {"Content-Type": "application/json", "User-Agent": "web-data-toolkit"})
    try:
        with (opener or urllib.request.build_opener(Stay)).open(request, timeout=20) as answer:
            return f"sent to your webhook ({answer.status})"
    except OSError as error:                                # the address is a secret, so it's never in a message
        return f"CHECK: the message couldn't be sent ({getattr(error, 'code', None) or type(error).__name__})"
