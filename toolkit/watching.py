"""Alerts that aren't about a page group: a pull that's late or has gaps, pages that dropped out of the index, and pages that keep falling.
A short message can go to a webhook, only when the config has one and --notify is used. It has counts in it and never a page or a search."""
import datetime as dt
import http.client
import json
import re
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


def late(run, end, today, excluded=(), only_pages=False):
    """The last day with data against today, and days with none in the four weeks before it."""
    behind = (today - dt.date.fromisoformat(end)).days if today else 0
    if behind > LATE:
        yield "pulls", "the last day", f"the last day with data is {end}, {behind} days ago. Search Console is usually two or three days behind, so look at the pull"
    since = str(dt.date.fromisoformat(end) - dt.timedelta(days=RECENT - 1))
    span = [str(dt.date.fromisoformat(since) + dt.timedelta(days=n)) for n in range(RECENT)]
    pages = {str(row["day"])[:10] for row in run("daily_segments", since, end)["rows"]}
    if only_pages:                                                                                       # Discover and Google News have no searches
        before = str(dt.date.fromisoformat(since) - dt.timedelta(days=RECENT))
        have, earlier = pages, bool(run("daily_segments", before, str(dt.date.fromisoformat(since) - dt.timedelta(days=1)))["rows"])
    else:
        rows = run("daily_both", since, end)["rows"]
        have, earlier = {str(row["day"])[:10] for row in rows if row["period"] == "now"}, any(row["period"] != "now" for row in rows)
    first = since if earlier else min(have, default=end)              # a new site has no gap before its first day
    gone = [day for day in span if day >= first and day not in have and day not in excluded]
    for day in gone:
        yield "pulls", day, "no data on this day, so pull it again"
    for day in sorted(have - pages):
        yield "pulls", f"{day}, pages", "the searches are there and the pages aren't, so pull this day again"


def dropped(run, end):
    since = str(dt.date.fromisoformat(end) - dt.timedelta(days=RECENT - 1))
    got = run("index_changes", since, end)
    partly = ", and page data is missing for some of them, so it can be more" if any(note.startswith("CHECK: page data is missing") for note in got.get("notes", ())) else ""
    for row in got["rows"]:
        if row["what"] == "dropped out":
            how = "it redirects now" if row["state_now"] == "Page with redirect" else "Google shows another page in its place" if re.match("Duplicate|Alternate", row["state_now"]) else "out of Google's index"
            yield "index", row["page"], f"{how}, between {row['checked_before']} and {row['checked_now']}: {row['state_now']}. " + ("There's no page data for the days it's in, so its clicks aren't known" if row["clicks"] is None else f"It had {row['clicks']} clicks in the last {RECENT} days{partly}")


def lasting(run, end):
    """Pages whose clicks fell and stayed down, when the largest fall was lately and last year doesn't explain it."""
    since = str(dt.date.fromisoformat(end) - dt.timedelta(days=FALLING))
    for row in run("fading_pages", start_for("fading_pages", since, end), end)["rows"]:
        if row["kind"] == "fading" and row["last_year_clicks_per_day"] is not None and row["biggest_drop"] >= since:
            yield "falls", row["page"], f"from {row['clicks_per_day_peak']} clicks a day at its best to {row['clicks_per_day_now']}, and the largest fall started around {row['biggest_drop']}"


def look(names, run, end, today=None, excluded=(), only_pages=False):
    """(rows of {check, subject, detail}, notes). run(report, start, end) gives a report. A check that can't be made is a note and never a clean result."""
    rows, notes = [], []
    for name in names:
        try:
            found = list({"pulls": lambda: late(run, end, today, excluded, only_pages), "index": lambda: dropped(run, end), "falls": lambda: lasting(run, end)}[name]())
        except (SystemExit, ValueError) as error:
            notes.append(f"CHECK: {name} wasn't checked: {error}")
            continue
        rows += [{"check": check, "subject": subject, "detail": detail} for check, subject, detail in found]
        notes.append(f"{name}: {len(found) or 'nothing'} found")
    return rows, notes


def message(cfg, groups, rows, whole_site=False, unchecked=False):
    """Counts only. whole_site is for when no page group fell and the site as a whole did. The name is the one in notify, so the site is only in it when you put it there."""
    words = {"pulls": ("problem with the data", "problems with the data"), "index": ("page out of the index", "pages out of the index"), "falls": ("page that keeps falling", "pages that keep falling")}
    counts = [f"{groups} page group{'' if groups == 1 else 's'} below what was expected"] if groups else ["the whole site below what was expected"] if whole_site else []
    for check, (one, many) in words.items():
        found = sum(row["check"] == check for row in rows)
        if found:
            counts.append(f"{found} {one if found == 1 else many}")
    if unchecked:
        counts.append("a check that couldn't be made")
    name = str(cfg.get("notify", {}).get("name") or "").strip()
    return f"Search alerts{' for ' + name if name else ''}: {', '.join(counts)}. The details are on the computer that runs the toolkit."


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args):
        return None


def notify(cfg, groups, rows, opener=None, whole_site=False, unchecked=False):
    """Sends the message to the webhook in the config. Returns what happened, for the screen."""
    address = str(cfg.get("notify", {}).get("webhook") or "")
    if not address:
        raise SystemExit('--notify needs "notify": {"webhook": "https://..."} in the config')
    try:
        parts = urllib.parse.urlsplit(address)
        right = parts.scheme == "https" and parts.hostname and (parts.port or 1) and not re.search(r"[\s\x00-\x1f]|[^\x00-\x7f]", address)
    except ValueError:
        right = False
    if not right:
        raise SystemExit("the webhook has to be a whole address that starts with https:// and has no spaces in it")
    if not groups and not rows and not whole_site and not unchecked:
        return "nothing was sent, because there are no alerts"
    request = urllib.request.Request(address, json.dumps({"text": message(cfg, groups, rows, whole_site, unchecked)}).encode(), {"Content-Type": "application/json", "User-Agent": "web-data-toolkit"})
    try:
        with (opener or urllib.request.build_opener(Stay)).open(request, timeout=20) as answer:
            return f"sent to your webhook ({answer.status})"
    except (OSError, ValueError, http.client.HTTPException) as error:                                # the address is a secret, so it's never in a message
        if getattr(error, "fp", None):
            error.close()                                   # an answer such as 404 is still open
        return f"CHECK: the message couldn't be sent ({getattr(error, 'code', None) or type(error).__name__})"
