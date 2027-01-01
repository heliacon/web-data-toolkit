"""The lines at the top of the dashboard: the largest changes, the pages behind them and what's wrong with the data, before any number."""
import datetime as dt

from . import filters
from .events import breaks_in
from .measures import headline, num, same_weekdays
from .panels import short
from .reports import NO_QUERIES, calendar_days
from .summary import clicks, largest, long_day, signed, sizes

REAL, NOT_REAL, TURNED, PARTLY = "beyond normal variation", "no clear change", "the weekdays differ", "partly the weekdays"
SAYS = {REAL: "That's more than normal day-to-day variation.", NOT_REAL: "That can't be told apart from normal day-to-day variation, so what's below may be nothing either.",
        "too few days to tell": "There are too few days to tell whether that's a real change."}


def matched_weekdays(change):
    """What clicks did with the same weekdays compared, for two periods that don't have the same ones."""
    return f"The two periods have different weekdays. {same_weekdays('clicks', change)}, which is more than normal day-to-day variation."


def unsafe(cfg, window):
    """The numbers that a known break makes hard to compare, and the breaks."""
    dates = [window[name] for name in ("current", "comparison") if window.get(name)]
    try:
        found = breaks_in(cfg, dates) if len(dates) == 2 else []
    except (ValueError, KeyError):                        # a date in the config that can't be read
        found = []
    return found, {number for one in found for number in one.get("affects") or ()}


def changes(series, verdicts, rows, cfg, window, about="site", matched=None):
    """rows is {report: its rows}. matched is {metric: its change with the same weekdays compared}."""
    matched = matched or {}
    out = []
    now, prev = headline(series, "now", "clicks"), headline(series, "prev", "clicks")
    if now is None:
        return ["There's no data for this in the period."]
    if prev is None:
        return ["There's no data for the period before, so there's nothing to compare."]
    _found, barred = unsafe(cfg, window)
    if "clicks" not in barred:
        differ = verdicts.get("clicks") in (TURNED, PARTLY) and "clicks" in matched
        out.append(f"{clicks(prev, now, round((now - prev) / prev * 100, 1) if prev else None)} {matched_weekdays(matched['clicks']) if differ else SAYS.get(verdicts.get('clicks'), '')}".strip())
        if verdicts.get("clicks") == TURNED:                # the parts and the pages are plain averages too, so they'd point the wrong way
            rows = {}
    parts = [dict(row, clicks_change_per_day=num(row["clicks_change_per_day"])) for row in rows.get("contribution", [])]
    if len(parts) > 1 and "clicks" not in barred:
        out.append(largest(sorted(parts, key=lambda row: -abs(row["clicks_change_per_day"] or 0))))
    kind = {"site": "page", "page": "query", "query": "page"}[about]
    moved = [row for row in rows.get("movers", []) if row["level"] == kind and signed(num(row["clicks_change_per_day"]) or 0) != "0.0"]
    if moved and "clicks" not in barred:
        way = 1 if now > prev else -1                       # the side that explains the change comes first
        for side in (way, -way):
            some = sorted((row for row in moved if (num(row["clicks_change_per_day"]) or 0) * side > 0), key=lambda row: -abs(num(row["clicks_change_per_day"])))[:3 if side == way else 1]
            if some:
                word = {"page": "page", "query": "search"}[kind] + ("" if len(some) == 1 else "s" if kind == "page" else "es")
                names = [f"{short(row['key']) if kind == 'page' else row['key']} ({signed(num(row['clicks_change_per_day']))} a day)" for row in some]
                out.append(f"The {word} that {'gained' if side > 0 else 'lost'} most: {', '.join(names)}.")
    if verdicts.get("clicks") == PARTLY and len(out) > 1:
        out.append("The figures for each group, page or search are plain averages, so the weekdays are still in them.")
    for key, name in (("impressions", "Impressions"), ("ctr", "CTR"), ("position", "Average position")):
        first, last = headline(series, "prev", key), headline(series, "now", key)
        if key in barred or verdicts.get(key) not in (REAL, TURNED, PARTLY) or first is None or last is None:
            continue
        texts, also = sizes(first, last), f" {same_weekdays(key, matched[key])}." if verdicts[key] != REAL and key in matched else ""
        if first == last:
            out.append(f"{name} didn't change.{also}")
            continue
        if key == "position":
            out.append(f"{name} {'improved' if last < first else 'worsened'} from {texts[0]} to {texts[1]}.{also}")
        else:
            unit = "%" if key == "ctr" else " a day"
            out.append(f"{name} {'rose' if last > first else 'fell'} from {texts[0]}{unit if key == 'ctr' else ''} to {texts[1]}{unit}.{also}")
    return [line for line in out if line]


def warnings(series, rows, cfg, window, wanted=None, excluded=(), search_type="WEB", today=None):
    """What to know about the data first. today is only given for a page that follows the latest data."""
    out = []
    dates = {name: tuple(dt.date.fromisoformat(day) for day in window[name]) for name in ("current", "comparison") if window.get(name)}
    for name, period, words in (("current", "now", "This period"), ("comparison", "prev", "The period before")):
        if name in dates:
            expected, there = calendar_days(dates[name], excluded), series[period]["_totals"][3]
            if not there and wanted:
                out.append(f"{words} has nothing for these filters.")
            elif there < expected:
                out.append(f"{words} has data for {there} of its {expected} days. The averages use the days with data.")
        shown, placed = (sum(series[period][key]) for key in ("impressions", "placed"))
        if 0 < placed < shown:
            out.append(f"{words} has a position for {min(99.9, round(100 * placed / shown, 1)):g}% of its impressions, and the average position is only for those.")
    if len(dates) == 2 and (dates["current"][0] - dates["comparison"][0]).days % 7:
        out.append("The two periods don't start on the same weekday, so weekends can make a difference. A multiple of 7 days avoids that.")
    found, _barred = unsafe(cfg, window)
    for one in found:
        numbers = one.get("affects") or []
        out.append(f"There's a known break in Google's data ({one['date']}{' to ' + one['end'] if one.get('end') else ''})" + (f", so don't compare {', '.join(numbers)}" if numbers else "") + f". {one['what']}")
    if excluded:
        out.append(f"Left out because of your settings: {', '.join(excluded)}.")
    classes = {row["query_class"]: num(row["clicks_per_day_now"]) or 0 for row in rows.get("query_classes", [])}
    hidden = classes.get("anonymised", 0) / sum(classes.values()) if sum(classes.values()) else 0
    if hidden > .5:
        out.append(f"Google doesn't name the searches behind {hidden:.0%} of these clicks, so the lists of searches are only a part.")
    elif classes and not hidden and search_type not in NO_QUERIES:
        out.append("These clicks are only from the searches that Google names, so Search Console shows more. The coverage report says how many.")
    if search_type in NO_QUERIES:
        out.append("Discover and Google News have no searches" + (" and Discover has no positions." if search_type == "DISCOVER" else "."))
    if today and "current" in dates and (today - dates["current"][1]).days > 5:
        out.append(f"The latest day is {long_day(dates['current'][1])}, which is {(today - dates['current'][1]).days} days ago. Pull the data again for the days since.")
    return out + [text[0].upper() + text[1:] + "." for text in filters.notes(wanted or {})]
