"""What happened when: Google's own list of ranking updates and the known breaks in Google's data."""
import datetime as dt
import json
import os
import re

from .config import write_config


def add_event(cfg, path, date, what, kind="site", confidence="reported"):
    """Puts an event or a known break in the config file. Returns the list it's in, or None when it was there already."""
    key = "known_breaks" if kind == "break" else "site_events"
    if any(event.get("date") == date and event.get("what") == what for event in cfg.get(key, [])):
        return None
    cfg.setdefault(key, []).append({"date": date, "what": what, "kind": kind, "confidence": confidence, "added": dt.date.today().isoformat()})
    cfg[key] = sorted((event for event in cfg[key] if not str(event.get("date", "")).startswith("<")), key=lambda event: event["date"])
    write_config(cfg, path)
    return key


def break_day(text, last=False):
    """A known break's date as a date. A month-only date such as 2025-09 means that month: its first day, or its last
    day when last is true."""
    if len(text) == 7:
        first = dt.date.fromisoformat(text + "-01")
        if not last:
            return first
        return (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return dt.date.fromisoformat(text)


def affects(known_break):
    """The numbers a known break makes hard to compare, or None when nothing says. A config from before "affects" gets it from the
    same entry in the example config."""
    if "affects" in known_break:
        return known_break["affects"]
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.example.json"), encoding="utf-8") as file:
        shipped = json.load(file)["known_breaks"]
    return next((entry["affects"] for entry in shipped if all(entry[name] == known_break.get(name) for name in ("date", "what"))), None)


def breaks_in(cfg, windows):
    """The config's known breaks that affect one comparison of the given (start, end) windows. A break with an end
    counts when it overlaps a window. A break without an end is a step change: it counts when it falls anywhere from
    the earliest start to the latest end, because the windows then sit on different sides of it."""
    starts = [dt.date.fromisoformat(window_start) for window_start, _ in windows]
    ends = [dt.date.fromisoformat(window_end) for _, window_end in windows]
    affected = []
    for known_break in cfg.get("known_breaks", []):
        first = break_day(known_break["date"])
        if known_break.get("end"):
            last = break_day(known_break["end"], last=True)
            hit = any(first <= window_end and last >= window_start for window_start, window_end in zip(starts, ends))
        else:
            hit = min(starts) < break_day(known_break["date"], last=True) and first <= max(ends)
        if hit:
            affected.append(known_break)
    return affected


DASHBOARD = "https://status.search.google.com/incidents.json"


def dashboard_updates(fetch=None):
    """Ranking updates from Google's Search Status Dashboard as a list of {type, start, end, name}."""
    import urllib.request
    if fetch:
        data = fetch()
    else:
        with urllib.request.urlopen(DASHBOARD, timeout=30) as response:
            data = json.load(response)
    out = []
    for incident in data:
        name = incident.get("external_desc", "")
        match = re.search(r"\d{4}\s+(.+?)\s+update", name, re.I)
        if incident.get("service_name") != "Ranking" or not match:
            continue
        update_name = match.group(1).lower()
        # For example "link spam" becomes spam and "product reviews" becomes reviews.
        update_type = next((label for label, word in (("core", "core"), ("spam", "spam"), ("discover", "discover"),
                                                      ("helpful", "helpful content"), ("reviews", "review"))
                            if word in update_name), update_name)
        out.append({"type": update_type, "start": incident["begin"][:10], "end": (incident.get("end") or "")[:10] or None,
                    "name": name, "source": "Search Status Dashboard"})
    return sorted(out, key=lambda update: update["start"])


def events_sync(cfg, path, write, fetch=None):
    """Pairs each dashboard update with the nearest config entry of the same type that starts within 21 days, then
    reports the differences and optionally writes them. Names and start months can differ: the "December 2026 core
    update" began on 24 Nov."""
    dashboard = dashboard_updates(fetch)
    configured = cfg.get("events", {}).get("google", [])
    parse_date = dt.date.fromisoformat
    candidates = sorted((abs((parse_date(config_update["start"]) - parse_date(dashboard_update["start"])).days), dashboard_index, config_index)
                        for dashboard_index, dashboard_update in enumerate(dashboard)
                        for config_index, config_update in enumerate(configured)
                        if config_update.get("type") == dashboard_update["type"]
                        and abs((parse_date(config_update["start"]) - parse_date(dashboard_update["start"])).days) <= 21)
    matched, used = {}, set()
    # The nearest pairs come first and each config entry is used once.
    for _distance, dashboard_index, config_index in candidates:
        if dashboard_index not in matched and config_index not in used:
            matched[dashboard_index] = config_index
            used.add(config_index)
    pairs = [(dashboard_update, configured[matched[dashboard_index]] if dashboard_index in matched else None)
             for dashboard_index, dashboard_update in enumerate(dashboard)]
    lines = []
    for dashboard_update, config_update in pairs:
        if not config_update:
            lines.append(f"missing in config: {dashboard_update['name']} {dashboard_update['start']}..{dashboard_update['end'] or 'ongoing'}")
        elif (config_update["start"], config_update.get("end")) != (dashboard_update["start"], dashboard_update["end"]):
            lines.append(f"dates differ: {dashboard_update['name']}: config {config_update['start']}..{config_update.get('end') or 'ongoing'}, "
                         f"dashboard {dashboard_update['start']}..{dashboard_update['end'] or 'ongoing'}")
    unmatched = [config_update for config_index, config_update in enumerate(configured) if config_index not in used]
    for config_update in unmatched:
        lines.append(f"in config, not on the dashboard: {config_update['type']} {config_update['start']} (kept; it may predate the dashboard's list)")
    print("\n".join(lines) or "config matches the dashboard")
    print(f"source: {DASHBOARD}, read {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}")
    if write:
        cfg.setdefault("events", {})["google"] = sorted(unmatched + dashboard, key=lambda update: update["start"])
        cfg["events"]["_note"] = (f"Google ranking updates from the Search Status Dashboard ({DASHBOARD}), synced {dt.date.today()}; "
                                  "entries without a source are earlier notes not on the dashboard.")
        write_config(cfg, path)
        print(f"wrote {len(dashboard)} dashboard updates to the config")
