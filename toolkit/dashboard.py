"""A search performance dashboard: one page, a grid of panels, standard library only, no external requests.

  python3 -m toolkit.run dashboard                                        the latest 28 days against the 28 before
  python3 -m toolkit.run dashboard --serve                                the same with filters, and every page and search opens
  python3 -m toolkit.run dashboard --start 2026-09-10 --end 2026-10-07    a chosen period against the one before
  python3 -m toolkit.run dashboard --page https://www.example.com/a/      everything about one page. --query for one search
  python3 -m toolkit.run dashboard runs/<folder>                          from an existing run folder

It reads whatever the config names, the local database or BigQuery, so it shows the latest data each time it runs.
What changed comes first, with the pages behind it and what's wrong with the data. Then a chart with the four metrics to choose from right
above it, so that it's the first thing you can use on a phone, and a tile for each metric that changes the chart too. The chart has the
7-day average over faint daily values, the gap to the comparison period filled in, Google updates as bars along the top and your own notes
as numbers along the bottom. The tables come after that. Yellow is always something that got worse and nothing else is yellow. Rises and
falls also carry a sign and every chart has its numbers in a tooltip or a table."""
import datetime as dt
import os

from .charts import esc, history, time_chart
from .colours import fill, web
from .files import read_csv, read_json, write_text
from .headlines import changes, unsafe, warnings
from .measures import aligned, headline, num, series_of, tests_of, verdicts_of
from .panels import amount, diverging_table, grid, movers_table, opens, panel, places, short, tile, top_table
from .reports import all_events
from .saved import excluded_days

REPORTS_USED = ["daily_both", "contribution", "query_classes", "ctr_drivers", "devices", "countries", "movers"]
# What each kind of page runs. The ones in LONG cover the last year up to the end of the period.
PAGE_REPORTS = ["daily_both", "weekly", "movers", "query_cohorts", "query_classes", "devices", "countries", "page_expected", "page_competing", "page_index", "update_windows"]
QUERY_REPORTS = ["daily_both", "weekly", "movers", "page_switching", "devices", "countries", "query_related"]
LONG = ("weekly", "page_switching")

CSS, JS = fill(web("dashboard.css")), web("tips.js", "dashboard.js")

# key, label, value format, change format, lower is better
METRICS = [
    ("clicks", "Clicks per day", "{:,.1f}", "{:+,.1f}", False),
    ("impressions", "Impressions per day", "{:,.0f}", "{:+,.0f}", False),
    ("ctr", "CTR", "{:.2f}%", "{:+.2f} pts", False),
    ("position", "Average position", "{:.1f}", "{:+.1f} places", True),
]
PICK = {"clicks": "Clicks", "impressions": "Impressions", "ctr": "CTR", "position": "Position"}          # the buttons above the chart, which has the full name
PERIODS = [("7", "Latest 7 days"), ("28", "Latest 28 days"), ("91", "Latest 3 months"), ("182", "Latest 6 months"), ("364", "Latest 12 months"), ("own", "The dates below")]


def reports_for(wanted):
    return PAGE_REPORTS if wanted.get("page") else QUERY_REPORTS if wanted.get("query") else REPORTS_USED


def _runs(folder):
    out = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        manifest_path = os.path.join(path, "manifest.json")
        if not os.path.exists(manifest_path):
            continue
        manifest = read_json(manifest_path)
        rows_path = os.path.join(path, "result.csv")
        rows = read_csv(rows_path) if os.path.exists(rows_path) and os.path.getsize(rows_path) else []
        out.setdefault(manifest.get("report", name), []).append((manifest, rows))
    return out


def options(pairs, chosen):
    return "".join(f"<option value='{esc(value)}'{' selected' if value == (chosen or '') else ''}>{esc(text)}</option>" for value, text in pairs)


def controls(live, current):
    """The filters of the served dashboard. live is {token, view, groups, brand, countries}. Everything goes in the body of a form."""
    view = live["view"]
    pick = lambda name, label, pairs: f"<label>{label}<select name={name}>{options(pairs, view.get(name))}</select></label>"
    any_one = lambda word, values: [("", word), *((value, value) for value in values)]
    # The refresh button has a form of its own at the end of the page, because a form can't be inside another.
    hidden = f"<input type=hidden name=from value={live['token']}><!--session-->"
    one = view.get("page") or view.get("query")
    back = f"<button class=theme form=go name=whole value=1>{'All pages and searches'}</button>" if one else ""
    group = pick("group", "Page group", any_one("All", live["groups"])) if not view.get("page") else ""
    return (f"<form id=go method=post action=/view>{hidden}</form><form class=controls method=post action=/view>{hidden}"
            + pick("period", "Dates", PERIODS)
            + f"<label>From<input type=date name=start value='{esc(view.get('start') or current[0])}'></label><label>To<input type=date name=end value='{esc(view.get('end') or current[1])}'></label>"
            + pick("compare", "Against", [("previous", "The days before"), ("yoy", "A year earlier")])
            + pick("device", "Device", [("", "All"), ("MOBILE", "Phone"), ("DESKTOP", "Desktop"), ("TABLET", "Tablet")])
            + f"<label>Country<input name=country size=5 maxlength=3 placeholder=all list=countries value='{esc(view.get('country'))}'></label>"
            + f"<datalist id=countries>{''.join(f'<option value={esc(code)}>' for code in live['countries'])}</datalist>"
            + (pick("brand", "Searches", any_one("All", ("brand", "non-brand"))) if live["brand"] and not view.get("query") else "") + group
            + "<button class=theme>Show</button></form>"
            + f"<form class=controls method=post action=/view>{hidden}<label class=wide>Open a page or a search<input name=open placeholder='https://www.example.com/page/ or a search' value='{esc(one)}'></label>"
            + f"<button class=theme>Open</button>{back}<span class=refresh><!--refresh--></span></form>"
            + (f"<details class=add><summary>Add a note to the timeline</summary><form class=controls method=post action=/event>{hidden}<label>Day<input type=date name=date required value='{esc(current[1])}'></label>"
               "<label class=wide>What happened<input name=what required maxlength=120 placeholder='New shop templates went live'></label><button class=theme>Add</button></form></details>" if live.get("events") else ""))


def first(runs, report):
    return runs[report][0][1] if report in runs else []


def failed(runs, report):
    return runs[report][0][0].get("failed") if report in runs else None


def listing(runs, report, make, width, title, badge="", note=""):
    """A panel of a report, or the reason why there's nothing in it."""
    if report not in runs:
        return ""
    why = failed(runs, report)
    return panel(width, title, badge, f"<p class=sub>{esc(why)}</p>" if why else make(first(runs, report)), "" if why else note)


def percent(value):
    return "" if num(value) is None else f"{num(value) * 100:.1f}%"


def expected_table(rows):
    shown = lambda row, live: [(opens("query", row["query"], live), row["query"]) if row["query"] else ("All that can be compared", "all"), amount(num(row["clicks"]), 0),
                               amount(num(row["expected_clicks"]), 0 if (num(row["expected_clicks"]) or 0) >= 10 else 1) or "can't be told", percent(row["ctr"]), percent(row["expected_ctr"]), amount(num(row["position"]), 1)]
    return lambda live: grid(["search", "clicks", "expected clicks", "CTR", "expected CTR", "position"], [shown(row, live) for row in rows[:11]])


def live_brand(runs):
    """Whether the comparison leaves brand searches out, as the report itself says."""
    return any("brand queries are left out" in note for manifest, _rows in runs.get("page_expected", []) for note in manifest.get("notes", []))


def by_kind(runs, clicks_now, wanted):
    out = ""
    for report, column, title in (("countries", "country", "Countries"), ("devices", "device", "Devices"), ("query_classes", "query_class", "Brand and non-brand")):
        if len(first(runs, report)) >= 2:
            out += panel(4, title, "clicks a day", diverging_table(first(runs, report), column, "clicks_per_day_prev", "clicks_per_day_now", "clicks_change_per_day", "", floor=clicks_now * .02, top=6))
    return out


def long_history(runs, bands, notes):
    rows = first(runs, "weekly")
    shown = [row["week_start"][:10] for row in rows]
    notes = [note for note in notes if shown and shown[0] <= note[0] <= (dt.date.fromisoformat(shown[-1]) + dt.timedelta(days=6)).isoformat()]
    charts = "".join(f"<h3>{label}</h3><div class=long>{drawn}</div>" for key, label, invert in (("clicks", "Clicks a day", False), ("position", "Average position, with the top of the page at the top", True))
                     if (drawn := history(rows, key, label, bands, notes, invert)))
    return panel(12, "History", "by week, up to a year", charts or "<p class=sub>It takes three weeks of data to draw this.</p>", " ".join(f"{number}: {day}, {text}." for number, (day, text) in enumerate(notes, 1)))


def site_panels(runs, series, wanted, live, movers, everything, floor, note):
    """movers has the pages and searches that changed most, and everything also has them where outlier days are left in."""
    clicks_now = headline(series, "now", "clicks") or 0
    out = ""
    if len(first(runs, "contribution")) > 1:
        out += panel(6, "What drove the change", "clicks a day by page group", diverging_table(first(runs, "contribution"), "segment", "clicks_per_day_prev", "clicks_per_day_now", "clicks_change_per_day", "", floor=clicks_now * .02))
    part_rows = first(runs, "ctr_drivers")
    if part_rows:
        parts = [{"part": label, "pts": sum(num(row.get(column)) or 0 for row in part_rows) * 100} for label, column in
                 (("position mix", "from_position_mix"), ("click rate at the same position", "from_same_position_ctr"), ("anonymised queries", "from_anonymised"))]
        out += panel(6, "What moved CTR", "position mix or click rate", diverging_table(parts, "part", "none", "none", "pts", "in points of CTR", decimals=2))
    if movers:
        for level, title in (("page", "Pages"), ("query", "Queries")):
            out += panel(6, f"{title} that gained and lost most", f"clicks a day{note}", movers_table(movers, level, floor, live=live),
                         f"Only {'pages' if level == 'page' else 'queries'} with at least {floor:,.0f} impression{'' if round(floor) == 1 else 's'} a day in either period.")
    out += panel(6 if movers else 12, "Top queries", "a day in this period", top_table(everything, "query", live=live))
    if movers:
        out += panel(6, "Top pages", "a day in this period", top_table(movers, "page", live=live))
    return out + by_kind(runs, clicks_now, wanted)


def page_panels(runs, series, wanted, live, movers):
    out = panel(6, "Searches gained and lost", "clicks a day", movers_table(movers, "query", 0, top=8, live=live), counted(runs))
    out += listing(runs, "page_expected", lambda rows: expected_table(rows)(live), 6, "CTR against your own usual", "this period",
                   "Expected is what your other searches get at the same position. It's empty where there are too few of them near it." + (" Brand searches are left out." if live_brand(runs) else ""))
    out += listing(runs, "page_competing", lambda rows: grid(["page", "shared searches", "ahead on", "impressions", "clicks", "position"],
                   [[(opens("page", row["page"], live), row["page"]), row["shared_searches"], row["ahead_on"], amount(num(row["impressions"]), 0), amount(num(row["clicks"]), 0), row["position"]] for row in rows[:8]]) if rows
                   else "<p class=sub>None of your other pages show for the same searches.</p>", 6, "Your other pages for the same searches", "this period", "Two pages for one search is normal. It's a problem when they keep swapping or the wrong one leads.")
    out += listing(runs, "page_index", lambda rows: grid(["", "when it was checked"], [[label, esc(rows[0][name]) or "not given"] for label, name in
                   (("Google says", "state"), ("problem", "problem"), ("last crawl", "last_crawl"), ("canonical on the page", "page_canonical"), ("canonical Google chose", "google_canonical"), ("checked", "checked"))
                   if name != "problem" or rows[0]["problem"]]), 6, "Index status")
    updates = [row for row in first(runs, "update_windows") if row["level"] == "segment"]          # the page is all there is in its group, with any #parts of it added up
    decimals = places([num(row[name]) for row in updates for name in ("clicks_per_day_prev", "clicks_per_day_now")])
    out += listing(runs, "update_windows", lambda rows: grid(["update", "clicks a day before", "clicks a day during", "position before", "position during"],
                   [[esc(row["window"]), amount(num(row["clicks_per_day_prev"]), decimals), amount(num(row["clicks_per_day_now"]), decimals), amount(num(row["position_prev"]), 1), amount(num(row["position_now"]), 1)] for row in updates]),
                   6, "Google updates in these dates", "", "The days of the update against as many days before it. That's timing and doesn't show a cause.")
    return out + by_kind(runs, headline(series, "now", "clicks") or 0, wanted)


def counted(runs):
    states = {row["state"]: int(num(row["items"]) or 0) for row in first(runs, "query_cohorts") if row["level"] == "site"}
    kept = sum(count for state, count in states.items() if state.startswith("both"))
    return f"Searches Google names, in both periods: {kept:,}. New: {states.get('new', 0):,}. Gone: {states.get('lost', 0):,}." if states else ""


def query_panels(runs, series, wanted, live, movers):
    out = panel(6, "Its pages", "a day in this period", top_table(movers, "page", live=live))
    out += panel(6, "How its pages changed", "clicks a day", movers_table(movers, "page", 0, live=live))
    out += listing(runs, "page_switching", lambda rows: grid(["page", "weeks ahead", "clicks", "position"],
                   [[(opens("page", rows[0][name], live), rows[0][name]), rows[0][f"{prefix}_weeks"], amount(num(rows[0][f"{prefix}_clicks"]), 0), rows[0][f"{prefix}_position"]] for name, prefix in (("page", "page"), ("other_page", "other"))])
                   + f"<p class=sub>The page ahead changed {rows[0]['switches']} time{'' if rows[0]['switches'] == '1' else 's'} in {rows[0]['weeks']} weeks" + (", and one of them came back." if rows[0]["kind"] == "swapping" else " and the old one didn't come back.") + "</p>" if rows
                   else "<p class=sub>" + ("Google kept to one page for this search, or there are too few impressions to tell." if movers else "This search wasn't seen in these dates.") + "</p>", 6, "Did Google switch pages?", "up to a year")
    out += listing(runs, "query_related", lambda rows: grid(["search", "clicks", "impressions", "position"],
                   [[(opens("query", row["query"], live), row["query"]), amount(num(row["clicks"]), 0), amount(num(row["impressions"]), 0), row["position"]] for row in rows[:10]]) if rows
                   else "<p class=sub>No other named search shows the same pages.</p>", 6, "Related searches", "this period", "Other searches that show the same pages of yours.")
    return out + by_kind(runs, headline(series, "now", "clicks") or 0, wanted)


def dashboard(folder, cfg=None, live=None):
    """live is given by the server: the filters, which view this is and what can be chosen. Without it the page is a file to keep."""
    folder, cfg = os.path.abspath(folder), cfg or {}
    runs = _runs(folder)
    if "daily_both" not in runs:
        raise SystemExit("dashboard needs a folder with daily data: run `dashboard`, or use an `ask diagnose` folder")
    findings_path = os.path.join(folder, "findings.json")
    findings = read_json(findings_path) if os.path.exists(findings_path) else None
    manifest, daily = runs["daily_both"][0]
    wanted, window, label_text = manifest.get("filters") or {}, manifest.get("windows", [{}])[0], manifest.get("label", "")
    search_type = manifest.get("search_type") or (label_text.split("search type ", 1)[1].split(";", 1)[0] if "search type " in label_text else "WEB")
    excluded = excluded_days(manifest)
    current, comparison = window.get("current", ["", ""]), window.get("comparison", ["", ""])
    by_period = {period: sorted((row for row in daily if row["period"] == period), key=lambda row: row["day"]) for period in ("now", "prev")}
    days = {period: [row["day"][:10] for row in by_period[period]] for period in by_period}
    series = series_of(by_period)
    chart, calendar = aligned(series, days, window)
    timeline = [(str(start), str(end) if end else None, label) for start, end, label in all_events(cfg)] if cfg.get("events") or cfg.get("site_events") else []
    bands = [event for event in timeline if event[2].startswith("google")]
    notes = [(start, label) for start, _end, label in timeline if not label.startswith("google")]
    tested = tests_of(series, days)
    verdicts = verdicts_of(series, days, cfg.get("stats", {}).get("alpha", .05), tested)
    matched = {key: test["diff"] for key, test in tested[0].items()}
    about = "page" if wanted.get("page") else "query" if wanted.get("query") else "site"

    movers_runs = runs.get("movers") or runs.get("segment_drill") or []
    movers = movers_runs[0][1] if movers_runs else []
    chosen = next(((m, r) for m, r in movers_runs if excluded_days(m)), movers_runs[0] if movers_runs else ({}, []))
    lines = findings["summary"] if findings and findings.get("summary") else changes(series, verdicts, {"contribution": first(runs, "contribution"), "movers": chosen[1]}, cfg, window, about, matched)
    told = warnings(series, {"query_classes": first(runs, "query_classes")}, cfg, window, wanted, excluded, search_type, dt.date.today() if live and not live["view"].get("end") else None)
    _found, barred = unsafe(cfg, window)
    bullets = lambda items: "<ul>" + "".join(f"<li>{esc(line)}</li>" for line in items) + "</ul>"
    panels = [f"<section class='panel w{8 if told else 12} short'><h2>{'In short' if findings else 'What changed'}</h2>{bullets(lines)}</section>"]
    if told:
        panels.append(f"<section class='panel w4 warn'><h2>About the data</h2>{bullets(told)}</section>")
    if headline(series, "now", "clicks") is not None:
        heroes, picks = [], []
        inside = [note for note in notes if calendar["now"] and calendar["now"][0] <= note[0] <= calendar["now"][-1]]
        for key, label, _value, _change, lower in METRICS:
            if key == "position" and headline(series, "now", key) is None:
                continue
            picks.append(f"<button type=button data-metric={key} aria-pressed={'true' if key == 'clicks' else 'false'}>{PICK[key]}</button>")
            heroes.append(f"<div class='hero{' on' if key == 'clicks' else ''}' data-metric={key}><h2>{esc(label)}</h2>"
                          + time_chart(key, label, calendar["now"], calendar["prev"], chart, bands, invert=lower, notes=inside) + "</div>")
        legend = ("<div class=legend><span><span class=key style='border-color:var(--now)'></span>7-day average, this period</span>"
                  "<span><span class=key style='border-color:var(--prev);border-width:2px'></span>the same for the period before</span>"
                  "<span><span class=sw style='background:var(--down)'></span>worse than before</span>"
                  "<span><span class=sw style='background:var(--gained)'></span>better</span><span>thin lines: each day</span>"
                  "<span>○ a day outside the scale</span></div>")
        said = "".join(f"<p class=sub>{number}: {day}, {esc(text)}</p>" for number, (day, text) in enumerate(inside, 1))
        panels.append(f"<section class='panel w8 main' id=chart><div class=choose><div class=metrics role=group aria-label='Metric in the chart'>{''.join(picks)}</div>"
                      f"<a class=full href='#chart'>Full size</a><a class=close href='#top'>Close</a></div>{''.join(heroes)}{legend}{said}</section>")
        tiles = [tile(key, label, value_format, change_format, lower, series, "not compared" if key in barred else verdicts.get(key, "no test"), key == "clicks", chart, matched.get(key))
                 for key, label, value_format, change_format, lower in METRICS]
        panels.append(f"<div class='w4 tiles'>{''.join(tiles)}</div>")
    if about == "site":
        note = ", outlier days left out" if excluded_days(chosen[0]) and findings else ""
        if movers_runs and "movers" not in runs:
            note += ", inside the segment that changed most"
        floor = max(1.0, (headline(series, "now", "impressions") or 0) * .0005)
        panels.append(site_panels({name: found for name, found in runs.items() if name != "ctr_drivers" or "ctr" not in barred}, series, wanted, live, chosen[1], movers, floor, note))
    else:
        panels.append(long_history(runs, bands, notes) if "weekly" in runs else "")
        panels.append((page_panels if about == "page" else query_panels)(runs, series, wanted, live, movers))
    if findings:
        panels.append("<section class='panel w12'><h2>Findings</h2><ol class=findings>"
                      + "".join(f"<li>{esc(item['text'])}</li>" for item in findings.get("findings", [])) + f"</ol><h2>Limits</h2>{bullets(findings.get('limits', []))}</section>")

    site = cfg.get("site_url", "").replace("sc-domain:", "")
    name = short(wanted["page"]) if about == "page" else wanted["query"] if about == "query" else site or "Search performance"
    chips = [f"{current[0]} to {current[1]}", f"against {comparison[0]} to {comparison[1]}", search_type, *(f"{key}: {value}" for key, value in wanted.items() if key not in ("page", "query"))]
    toggles = ("<span class=toggles><label><input type=checkbox data-toggle=updates checked> Google updates</label>"
               "<label><input type=checkbox data-toggle=outliers checked> Outliers</label>" + ("<label><input type=checkbox data-toggle=notes checked> Notes</label>" if notes else "")
               + "<button class=theme type=button data-theme-button>Change the theme</button></span>")
    # The title of the tab goes into the browser's history, so a search or page isn't in it.
    page = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{esc(site or 'Search performance')}: {'one page' if about == 'page' else 'one search' if about == 'query' else 'search performance'}</title><style>{CSS}</style><body id=top><main>"
            f"<header><h1>{esc(name)}</h1>" + "".join(f"<span class=chip>{esc(chip)}</span>" for chip in chips) + f"{toggles}</header>"
            + (controls(live, current) if live else "") + f"<div class=grid>{''.join(panels)}</div></main><div class=tip></div><script>{JS}</script></body></html>")
    out = os.path.join(folder, "dashboard.html")
    write_text(out, page)
    return out
