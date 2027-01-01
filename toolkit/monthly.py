"""The month on one page: against the days before and last year, without your brand, the pages that moved, what happened in it and what to do next."""
import datetime as dt
import re

from .events import breaks_in
from .findings import Findings, as_number
from .headlines import REAL, SAYS, matched_weekdays, unsafe
from .measures import series_of, tests_of, uneven
from .opportunities import coverage as of_days, days_asked, enough, opportunities
from .reports import NO_QUERIES, events_between, D

AGAINST = {"previous": "the same number of days before", "yoy": "the same weekdays last year"}


def long_days(start, end):
    """1 to 29 November 2026."""
    first, last = D(start), D(end)
    if first == last:
        return f"{first.day} {first:%B %Y}"
    front = "" if first.month == last.month and first.year == last.year else f" {first:%B}" + (f" {first.year}" if first.year != last.year else "")
    return f"{first.day}{front} to {last.day} {last:%B %Y}"


def words(row, name="Clicks"):
    before, now, change = (row[f"clicks_per_day_{one}"] for one in ("prev", "now")), row["clicks_per_day_now"], as_number(row["clicks_change_pct"])
    before = next(before)
    return f"{name} went from {before:,} to {now:,} a day" + (f" ({change:+}%)" if change is not None else "")


def monthly_report(ctx, top=3):
    start, end, search_type, cfg = ctx["start"], ctx["end"], ctx["search_type"], ctx["cfg"]
    findings, numbers, results, refused = Findings(f"Report for {start}..{end} (search type {search_type})"), [], {}, {}

    def get(report, compare):
        try:
            results[report, compare] = ctx["run"](report, start, end, compare)
            findings.sources.append(results[report, compare]["folder"])
        except (SystemExit, ValueError) as error:
            refused[report, compare] = str(error)
            findings.limit(f"{report} against {AGAINST[compare]} couldn't be worked out: {error}")
        return results.get((report, compare), {"rows": []})["rows"]

    def usual(site, barred):
        """Whether the change in clicks against the days before is more than normal, in a sentence. Months have different weekdays
        and the test matches them, so when they make a difference it gives the matched change too."""
        if "clicks" in barred:
            return " Clicks can't be compared, because of a known fault in Google's data in these dates."
        daily = get("daily_both", "previous")
        by_period = {period: sorted((row for row in daily if row["period"] == period), key=lambda row: row["day"]) for period in ("now", "prev")}
        if not all(by_period.values()):
            return ""
        days = {period: [str(row["day"])[:10] for row in rows] for period, rows in by_period.items()}
        (tests, lowest), alpha = tests_of(series_of(by_period), days), cfg.get("stats", {}).get("alpha", .05)
        if not tests:
            return " It can't be tested on these dates, because the two periods don't have the same weekdays with data."
        if lowest >= alpha:
            return " " + SAYS["too few days to tell"]
        if tests["clicks"]["p"] >= alpha:
            return " That can't be told apart from normal day-to-day variation."
        matched = tests["clicks"]["diff"]
        if uneven(site["clicks_per_day_now"] - site["clicks_per_day_prev"], matched):
            return " " + matched_weekdays(matched)
        return " " + SAYS[REAL]

    # Discover and Google News are only in the page table.
    table = "searchdata_url_impression" if search_type in NO_QUERIES else "searchdata_site_impression"
    last = (D(end).replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    missing = (last - D(end)).days if start.endswith("-01") and start[:7] == end[:7] else 0
    if missing:
        findings.limit(f"this is up to {end}, so the last {f'{missing} days' if missing > 1 else 'day'} of the month {'are' if missing > 1 else 'is'}n't in it")

    def coverage(notes, error):
        """Which days the figures are for, before the figures themselves, when it isn't every day of the month."""
        found = next((hit for note in notes if (hit := re.match(rf"{table}: current period .* has data on (\d+) of (\d+) days", note))), None)
        there, days = map(int, found.groups()) if found else (None, None)
        before = next((hit for note in notes if (hit := re.match(rf"{table}: comparison period .* has data on (\d+) of (\d+) days", note))), None)
        left_out = sum(start <= str(day)[:10] <= end for day in ctx.get("exclude") or [])
        only = re.search(r"\(current (\d+), comparison 0\)", error)            # there's nothing before the first month to compare with, so the report stops there
        if only and 0 < int(only[1]) < (whole := (D(end) - D(start)).days + 1 - left_out):
            there, days = int(only[1]), whole
        if missing or there or before or left_out:
            text = f"This is for {long_days(start, end)}."
            if missing:
                text += f" The last {f'{missing} days' if missing > 1 else 'day'} of the month {'are' if missing > 1 else 'is'}n't in it."
            if there:
                text += f" There's data on {there} of these {days} days" + (f", not counting the {f'{left_out} days' if left_out > 1 else 'day'} you left out." if left_out else ".")
            elif left_out:
                text += f" You left out {f'{left_out} days' if left_out > 1 else 'one day'}."
            if before:
                text += f" The days before that it's compared with have data on {before[1]} of {before[2]}."
            findings.add(text, "overview", "month_dates", start=start, end=end, days_missing_at_the_end=missing, days_with_data=there, days=days)

    if search_type in NO_QUERIES:
        findings.limit("whether the change is more than normal day-to-day variation isn't tested for Discover and Google News")
    faults = {}
    for compare in ("previous", "yoy"):
        site = next((row for row in get("overview", compare) if row["source_table"] == table), None)
        if compare == "previous":
            coverage(results.get(("overview", compare), {"notes": []})["notes"], refused.get(("overview", compare), ""))
        if site and site["clicks_per_day_prev"]:
            window = results["overview", compare]["windows"][0]
            _found, barred = unsafe(cfg, window)
            faults[AGAINST[compare]] = barred
            shown = ("Impressions can't be compared, because of a known fault in Google's data in these dates." if "impressions" in barred else
                     f"Impressions went from {site['impressions_per_day_prev']:,} to {site['impressions_per_day_now']:,} a day.")
            tested = usual(site, barred) if compare == "previous" and table.endswith("site_impression") else ""
            findings.add(f"{words(site)} against {AGAINST[compare]}, {window['comparison'][0]} to {window['comparison'][1]}.{tested} {shown}", "overview", "month_total", against=compare, tested=tested.strip(),
                         before=site["clicks_per_day_prev"], now=site["clicks_per_day_now"], pct=site["clicks_change_pct"])
        elif site:
            findings.limit(f"there are no clicks in {AGAINST[compare]} to compare with")
        kinds = [] if search_type in NO_QUERIES or not cfg.get("query_classes", {}).get("brand_regex") else get("query_classes", compare)
        for row in kinds:
            if row["query_class"] == "non-brand" and row["clicks_per_day_prev"]:
                findings.add(f"{words(row, 'Clicks without your brand')} against {AGAINST[compare]}.", "query_classes", "month_non_brand", against=compare, before=row["clicks_per_day_prev"], now=row["clicks_per_day_now"], pct=row["clicks_change_pct"])
        groups = get("contribution", compare)
        for what, rows, key in (("site", [site] if site else [], None), ("brand", kinds, "query_class"), ("page group", groups, "segment")):
            for row in rows:
                numbers.append({"what": what, "name": row[key] if key else "all", "against": AGAINST[compare], **{name: row.get(name) for name in ("clicks_per_day_now", "clicks_per_day_prev", "clicks_change_per_day", "clicks_change_pct", "impressions_per_day_now",
                                "impressions_per_day_prev", "ctr_now", "ctr_prev", "position_now", "position_prev")}, "source": "overview" if what == "site" else "query_classes" if what == "brand" else "contribution"})
    if search_type not in NO_QUERIES and ctx.get("engine", "sqlite") == "sqlite":           # the BigQuery export has the unnamed searches in it
        try:
            full = ctx["run"]("coverage", start, end)
            findings.sources.append(full["folder"])
            named, everything, days = (sum(row[name] for row in full["rows"]) for name in ("named_clicks", "all_clicks", "days"))
        except (SystemExit, ValueError):
            everything = 0
        if everything:
            findings.add(f"Search Console itself shows {everything / days:,.0f} clicks a day in these dates. The clicks in this report are from the searches that Google names, which is {100 * named / everything:.1f}% of them.", "coverage", "month_coverage",
                         clicks=round(everything / days), pct=round(100 * named / everything, 1))
        else:
            findings.limit("the clicks are only from the searches that Google names, so Search Console shows more. Run GSC-setup/basic_totals.py and this says how many")
    pages = [row for row in get("movers", "previous") if row["level"] == "page" and as_number(row["clicks_change_per_day"])]
    moved = results.get(("movers", "previous"))
    if moved and search_type not in NO_QUERIES:
        window, excluded = moved["windows"][0], ctx.get("exclude")
        seen = window["days_with_data"].get("searchdata_url_impression", {})
        sides = [(seen.get("now", 0), days_asked(start, end, excluded), ""), (seen.get("prev", 0), days_asked(*window["comparison"], excluded), " in the days before")]
        short = next((side for side in sides if not enough(*side[:2])), None)
        if short:
            pages = []
            findings.add(f"Page data for {short[0]} of {short[1]} days{short[2]}. The pages that gained and lost most are withheld.", "movers", "month_movers_withheld", **of_days(*short[:2]), period="comparison" if short[2] else "current")
    for name, up in (("winners", True), ("losers", False)):
        found = sorted((row for row in pages if (row["clicks_change_per_day"] > 0) == up), key=lambda row: (-abs(row["clicks_change_per_day"]), row["key"]))[:top]
        if found:
            findings.add(f"Pages that {'gained' if up else 'lost'} most: " + "; ".join(f"{row['key']} ({row['clicks_per_day_prev']} to {row['clicks_per_day_now']} a day)" for row in found) + ".", "movers", f"month_{name}",
                         pages=[{"page": row["key"], "change": row["clicks_change_per_day"]} for row in found])
            numbers += [{"what": name[:-1], "name": row["key"], "against": AGAINST["previous"], **{one: row.get(one) for one in list(numbers[0])[3:-1]}, "source": "movers"} for row in found] if numbers else []
    happened = events_between(cfg, D(start), D(end))
    if happened:
        findings.add("In these dates: " + "; ".join(happened) + ". That's timing and doesn't show a cause.", "config", "month_events", events=happened)
    tests = [test for test in cfg.get("tests", []) if test.get("name") and str(test.get("start", "9")) <= end and str(test.get("end") or "9") >= start]
    if tests:
        findings.add("Page tests in these dates: " + "; ".join(f"{test['name']}, from {test['start']}" + (f" to {test['end']}" if test.get("end") else "") for test in tests) + ". `test NAME` has the result of each.", "config", "month_tests", tests=[test["name"] for test in tests])
    work = opportunities(ctx, top)
    findings.sources += [folder for folder in work.sources if folder not in findings.sources]
    for (text, source), entry in zip(work.items, work.data):
        if entry["name"] == "page_to_work_on":
            findings.add(f"To look at next: {text}", source, entry["name"], **entry["figures"])
        elif entry["name"] == "opportunities_withheld":
            findings.add(text, source, entry["name"], **entry["figures"])
        elif entry["name"] == "not_measured" and not work.figures("opportunities_withheld"):
            findings.limit(f"what to look at next is without one of its reports: {text}")
    if numbers:
        for row in numbers:
            row["not_compared"] = ", ".join(sorted("CTR" if name == "ctr" else name for name in faults.get(row["against"], ())))
        findings.sources.append(ctx["table"]("monthly_numbers", numbers, ["not_compared has the numbers that a known fault in Google's data makes unsafe to compare", "every row is per day, so months of different lengths can be compared", "source is the report the row comes from, and its folder is next to this one"], start, end))
    windows = [(window[0], window[1]) for result in results.values() for window in (result["windows"][0]["current"], result["windows"][0]["comparison"])]
    for known in breaks_in(cfg, windows) if windows else []:
        numbers = ["CTR" if name == "ctr" else name for name in known.get("affects") or []]
        findings.limit(f"known break in the data ({known['date']}{' to ' + known['end'] if known.get('end') else ''}): {known['what'].rstrip('.')}" + (f". Don't compare {', '.join(numbers)} across it, in the tables either" if numbers else ""))
    for result in results.values():
        for note in result["notes"]:
            if search_type in NO_QUERIES and "searchdata_site_impression" in note:              # it never has Discover in it
                continue
            if note.startswith("CHECK") or "days with data" in note or "with no data" in note:
                findings.limit(note[len("CHECK: "):] if note.startswith("CHECK: ") else note)
    findings.limit("the days before aren't the same season, so read last year next to them when there is one")
    return findings
