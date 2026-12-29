"""Analysis playbooks. A question maps to a fixed sequence of reports and fixed logic, so the same question gets the
same analysis and the same structured findings every time. Each finding carries its numbers and the report it came
from. Limits are listed next to the findings. The logic only describes and ranks, largest first. It applies no
invented thresholds and it never claims a cause from timing.

  python3 -m toolkit.run ask traffic_change --start 2026-11-01 --end 2026-11-28 [--compare previous|yoy]
  python3 -m toolkit.run ask update_impact --start 2026-10-01 --end 2026-12-14
  python3 -m toolkit.run ask yoy_health --start 2026-09-01 --end 2026-11-30
  python3 -m toolkit.run ask visibility --start 2026-11-01 --end 2026-11-28
  python3 -m toolkit.run ask opportunities --start 2026-11-01 --end 2026-11-28
  python3 -m toolkit.run ask explain_metrics --start 2026-11-01 --end 2026-11-28 [--compare previous|yoy]
  python3 -m toolkit.run ask content_audit --start 2026-11-01 --end 2026-11-28 [--file pages.csv]
  python3 -m toolkit.run ask monthly_report --month 2026-11
  python3 -m toolkit.run ask migration --start DAY-AFTER-THE-MOVE --end 2026-11-28 --file moves.csv
"""
import datetime as dt

from .audit import content_audit
from .diagnose import diagnose
from .explain import explain_metrics
from .findings import Findings, add_headline, add_ranked, against_dates, as_number, changed, ctr_parts, moves, pct_change, percent, reach_figures
from .migration import migration
from .monthly import monthly_report
from .opportunities import opportunities
from .reports import calendar_days

PLAYBOOKS = {
    "diagnose": "Top-down drill: did clicks really change (tested, weekday-matched)? Through impressions or click rate? Why on "
                "that route? Where (segments tested and Holm-adjusted, then inside the largest)? When (change point and events)? "
                "Seasonal? Goes deeper only where the data shows a real change.",
    "traffic_change": "Why did clicks go up or down? Headline, brand vs non-brand, page segments, impressions vs click "
                      "rate, reach, outlier days (with a sensitivity check), Google updates in the window, last year's same change.",
    "update_impact": "Did a Google update coincide with a change? Weekly trend with update markers, each update window "
                     "against the days before it (segments and top pages), outlier days. Timing only, never cause.",
    "yoy_health": "How are we doing against last year? Weekday-aligned year over year, the monthly series, brand split, "
                  "segments, and seasonality across years (needs three years to say anything).",
    "visibility": "Are we showing for fewer pages and searches? Reach by segment against the previous period and last year, "
                  "with impressions by segment.",
    "opportunities": "Which pages should we work on first? One list by page from low click rates, queries just off page one, fading pages "
                     "and pages that swap places, ordered by extra clicks a month. Reads up to 16 months back.",
    "explain_metrics": "Why do the numbers disagree, such as impressions up and clicks down? Names the pattern, then gives the evidence for and "
                       "against each explanation from the searches seen in both periods, the new ones and the lost ones.",
    "content_audit": "What should we do with each page? Sorts every page into protect, refresh, improve, consolidate, check indexing, seasonal, too early, review "
                     "and a few more, with the reason. --file adds a sitemap or a CMS list. Reads up to 16 months back.",
    "migration": "Did the move to new addresses work? Clicks and searches kept, the week they were back, searches that show another page, by page group. "
                 "Needs --file with old and new addresses, and --start is the first day after the move.",
    "monthly_report": "What do I tell people about this month? Clicks against the days before and last year, without your brand, winners and losers, releases, updates and page tests in it, "
                      "and what to look at next. --month 2026-11 sets the dates. Reads up to 16 months back.",
}
# The fixed reports each playbook runs, used for cost estimates. A compare of None means the playbook's --compare.
STEPS = {
    "diagnose": [("daily_both", None), ("contribution", None), ("query_classes", None), ("reach", None), ("ctr_drivers", None),
                 ("devices", None), ("appearance", None), ("daily_segments", None), ("overview", "previous")],
    "traffic_change": [("overview", None), ("query_classes", None), ("contribution", None), ("ctr_drivers", None),
                       ("reach", None), ("outlier_days", "previous"), ("overview", "previous")],
    "update_impact": [("weekly", "previous"), ("update_windows", "previous"), ("update_drivers", "previous"), ("outlier_days", "previous")],
    "yoy_health": [("overview", "yoy"), ("yoy_monthly", "yoy"), ("query_classes", "yoy"), ("contribution", "yoy"), ("seasonality", "previous")],
    "visibility": [("reach", "previous"), ("reach", "yoy"), ("page_lifecycle", "previous"), ("contribution", "previous")],
    "opportunities": [("ctr_gap", "previous"), ("near_page_one", "previous"), ("page_queries", "previous"), ("fading_pages", "previous"), ("page_switching", "previous")],
    "explain_metrics": [("daily_devices", None), ("query_cohorts", None), ("same_on_devices", None)],
    "content_audit": [("page_list", "previous"), ("fading_pages", "previous"), ("page_switching", "previous"), ("ctr_gap", "previous"), ("near_page_one", "previous")],
    "migration": [("moved_pages", None), ("moved_weeks", None)],
    "monthly_report": [("overview", "previous"), ("daily_both", "previous"), ("query_classes", "previous"), ("contribution", "previous"), ("overview", "yoy"), ("query_classes", "yoy"), ("contribution", "yoy"), ("movers", "previous"),
                       ("ctr_gap", "previous"), ("near_page_one", "previous"), ("page_queries", "previous"), ("fading_pages", "previous"), ("page_switching", "previous")],
}
# How an agent routes a user's question. The first match is the playbook to run.
QUESTIONS = {
    "diagnose": ["is this change real", "drill down into why traffic changed", "where exactly did we lose", "when did it start"],
    "traffic_change": ["why did traffic/clicks drop", "what drove the change", "why are we down", "what happened last month"],
    "update_impact": ["did the core update hit us", "was it a Google update", "what changed during the update"],
    "yoy_health": ["how are we doing vs last year", "year over year", "is it seasonal"],
    "visibility": ["are we showing for fewer pages", "is our footprint shrinking", "are we losing rankings breadth"],
    "opportunities": ["what should I work on first", "which pages have the most to gain", "where are the quick wins"],
    "explain_metrics": ["why are impressions up but clicks down", "why did position improve while clicks fell", "why did CTR go up and clicks go down", "why is mobile down and desktop not"],
    "content_audit": ["which pages should I update, merge or leave alone", "run a content audit", "which pages get no traffic"],
    "migration": ["did our migration work", "how much traffic did we keep after the redesign", "are the redirects right"],
    "monthly_report": ["make the monthly report", "how did we do this month", "what do I tell my client or my boss"],
}


def run_playbook(name, ctx):
    """ctx holds run(report, start, end, compare="previous", exclude=(), **opts), which returns a result dict with
    rows, notes and folder. It also holds start, end, compare, search_type and cfg. Returns Findings."""
    return {"traffic_change": traffic_change, "update_impact": update_impact, "yoy_health": yoy_health,
            "visibility": visibility, "diagnose": diagnose, "opportunities": opportunities, "explain_metrics": explain_metrics,
            "content_audit": content_audit, "migration": migration, "monthly_report": monthly_report}[name](ctx)


def traffic_change(ctx):
    start, end, compare = ctx["start"], ctx["end"], ctx["compare"]
    findings = Findings(f"Why clicks changed: {start}..{end} against {against_dates(start, end, compare, ctx['cfg'])} "
                        f"(search type {ctx['search_type']})")
    overview = ctx["run"]("overview", start, end, compare)
    findings.sources.append(overview["folder"])
    site = add_headline(findings, overview, "overview")
    if site is None:
        return findings
    query_classes = ctx["run"]("query_classes", start, end, compare)
    findings.sources.append(query_classes["folder"])
    add_ranked(findings, query_classes, "query_class", "query class", "query_classes")
    if not ctx["cfg"].get("query_classes", {}).get("brand_regex"):
        findings.limit("no brand pattern in the config: brand queries are counted as non-brand")
    contribution = ctx["run"]("contribution", start, end, compare)
    findings.sources.append(contribution["folder"])
    rows = add_ranked(findings, contribution, "segment", "page segment", "contribution")
    from_impressions = sum(as_number(row["from_impressions"]) or 0 for row in rows)
    from_click_rate = sum(as_number(row["from_click_rate"]) or 0 for row in rows)
    total_change = from_impressions + from_click_rate
    if total_change:
        findings.add(f"Of the click change ({total_change:+.2f}/day), {from_impressions:+.2f} comes from impressions and {from_click_rate:+.2f} from click rate "
                     f"({round(100 * from_impressions / total_change)}% / {round(100 * from_click_rate / total_change)}%).", "contribution", "routes",
                     clicks_change_per_day=total_change, from_impressions=from_impressions, from_click_rate=from_click_rate,
                     from_impressions_pct=round(100 * from_impressions / total_change), from_click_rate_pct=round(100 * from_click_rate / total_change))
    ctr_drivers = ctx["run"]("ctr_drivers", start, end, compare)
    findings.sources.append(ctr_drivers["folder"])
    if ctr_drivers["notes"]:
        findings.add(ctr_drivers["notes"][0] + (". By position bucket: " + "; ".join(ctr_move(row) for row in ctr_drivers["rows"]) if ctr_drivers["rows"] else "") + ".", "ctr_drivers", "position_buckets", **ctr_parts(ctr_drivers["rows"]), rows=[{column: row[column] for column in (
                "bucket", "ctr_prev", "ctr_now", "impression_share_prev", "impression_share_now", "from_position_mix")} for row in ctr_drivers["rows"]])
    reach = ctx["run"]("reach", start, end, compare)
    findings.sources.append(reach["folder"])
    pages_now = sum(int(row["pages_now"]) for row in reach["rows"])
    pages_prev = sum(int(row["pages_prev"]) for row in reach["rows"])
    findings.add(f"Distinct pages with impressions: {pages_prev} -> {pages_now} ({percent(pct_change(pages_now, pages_prev))}). Per segment: " +
                 "; ".join(f"{row['segment']} pages {percent(row['pages_change_pct'])}, queries {percent(row['queries_change_pct'])}" for row in reach["rows"]) + ".", "reach",
                 "reach", **reach_figures(reach, pages_prev, pages_now))
    findings.limit("reach compares distinct counts; a period with fewer days of data shows fewer distinct pages and queries")
    outlier_days = []
    for label, (window_start, window_end) in (("current", (start, end)), ("comparison", tuple(overview["windows"][0]["comparison"]))):
        outliers = ctx["run"]("outlier_days", window_start, window_end)
        findings.sources.append(outliers["folder"])
        days = [row for row in outliers["rows"] if str(row["outlier"]) in ("True", "true", "1")]
        outlier_days += [row["day"] for row in days]
        if days:
            findings.add(f"Outlier days in the {label} period: " + "; ".join(f"{row['day']} ({row['clicks']} clicks, robust z {row['robust_z']}"
                         + (f", {row['events']}" if row["events"] else "") + ")" for row in days) + ".", "outlier_days", f"outlier_days_{label}",
                         days=[{column: row[column] for column in ("day", "clicks", "robust_z", "events")} for row in days])
    if outlier_days:
        sensitivity = ctx["run"]("overview", start, end, compare, exclude=outlier_days)
        findings.sources.append(sensitivity["folder"])
        site_without_outliers = next((row for row in sensitivity["rows"] if row.get("source_table") == "searchdata_site_impression"), None)
        if site_without_outliers:
            findings.add(f"Sensitivity: without those outlier days the change is {percent(site_without_outliers['clicks_change_pct'])} (with them "
                         f"{percent(site['clicks_change_pct'])}). Exclude them in the final figures only if the cause is named. "
                         f"Clicks per day without them: {site_without_outliers['clicks_per_day_prev']} -> {site_without_outliers['clicks_per_day_now']}.", "overview --exclude", "without_outlier_days",
                         clicks_change_pct=site_without_outliers["clicks_change_pct"], with_them_pct=site["clicks_change_pct"], days=outlier_days,
                         clicks_per_day_prev=site_without_outliers["clicks_per_day_prev"], clicks_per_day_now=site_without_outliers["clicks_per_day_now"])
    else:
        findings.add("No outlier days in either period.", "outlier_days", "no_outlier_days")
    updates = [update for update in ctx["cfg"].get("events", {}).get("google", [])
               if any(update["start"] <= last and (update.get("end") or "9999") >= first for first, last in ((start, end), overview["windows"][0]["comparison"]))
               and (update.get("type") == "discover") == (ctx["search_type"] == "DISCOVER")]
    if updates:
        findings.add("Google updates overlapping the two periods: " + "; ".join(f"{update['type']} {update['start']}..{update.get('end') or 'ongoing'}" for update in updates)
                     + ". Run the update_impact playbook to see what moved inside each window.", "config events", "google_updates",
                     updates=[{"type": update["type"], "start": update["start"], "end": update.get("end")} for update in updates])
        findings.limit("Google update dates come from the config: run `events sync` to check them against the Search Status Dashboard; overlap is timing, not cause")
    if compare == "previous":
        last_year_end = (dt.date.fromisoformat(end) - dt.timedelta(days=364)).isoformat()
        try:
            last_year = ctx["run"]("overview", (dt.date.fromisoformat(start) - dt.timedelta(days=364)).isoformat(), last_year_end, "previous")
            findings.sources.append(last_year["folder"])
            last_year_site = next((row for row in last_year["rows"] if row.get("source_table") == "searchdata_site_impression"), None)
            if last_year_site:
                findings.add(f"The same two periods last year {changed(last_year_site['clicks_change_pct'])} (this year "
                             f"{percent(site['clicks_change_pct'])}). One earlier year cannot settle seasonality; run yoy_health with 3 years.", "overview (last year)",
                             "last_year", clicks_change_pct=last_year_site["clicks_change_pct"], this_year_pct=site["clicks_change_pct"])
        except SystemExit as error:
            findings.add(f"No comparison with last year: {error}", "overview (last year)", "not_measured", what="last_year", why=str(error))
    findings.limit(f"all figures are search type {ctx['search_type']}, per day over the days with data")
    for note in overview["notes"]:
        if not note.startswith("cross-check"):
            findings.limit(note)
    for known_break in ctx["cfg"].get("known_breaks", []):
        if known_break["date"] <= end:
            findings.limit(f"known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}")
    return findings


def update_impact(ctx):
    start, end = ctx["start"], ctx["end"]
    findings = Findings(f"Google updates and traffic: {start}..{end} (search type {ctx['search_type']})")
    weekly = ctx["run"]("weekly", start, end)
    findings.sources.append(weekly["folder"])
    marked = [row for row in weekly["rows"] if row.get("events")]
    findings.add(f"{len(weekly['rows'])} weeks; {len(marked)} with a Google update or site event. Clicks per day by week: " +
                 "; ".join(f"{row['week_start']} {row['clicks_per_day']}" + (" [" + row["events"] + "]" if row.get("events") else "") for row in weekly["rows"]) + ".", "weekly", "weekly",
                 weeks=[{"week_start": row["week_start"], "clicks_per_day": row["clicks_per_day"], "events": row.get("events")} for row in weekly["rows"]])
    try:
        update_windows = ctx["run"]("update_windows", start, end)
        findings.sources.append(update_windows["folder"])
        for window in update_windows["windows"]:
            if window.get("error"):
                findings.add(f"{window['label']}: not measured ({window['error']}).", "update_windows", "not_measured", what=window["label"], why=window["error"])
                continue
            segment_rows = [row for row in update_windows["rows"] if row.get("window") == window["label"] and row.get("level") == "segment"]
            total_change = sum(as_number(row["clicks_change_per_day"]) or 0 for row in segment_rows)
            top_pages = [row for row in update_windows["rows"] if row.get("window") == window["label"] and row.get("level") == "page"][:5]
            findings.add(f"{window['label']}: clicks per day {total_change:+.2f} against the {window['comparison'][0]}..{window['comparison'][1]} days before; "
                         "segments: " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in segment_rows) +
                         "; top pages: " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in top_pages) + ".", "update_windows",
                         "update_window", update=window["label"], comparison=list(window["comparison"]), clicks_change_per_day=total_change,
                         segments=moves(segment_rows, "key"), pages=moves(top_pages, "key"))
        for note in update_windows["notes"]:
            if "explain" in note or "no net change" in note:
                findings.add(note, "update_windows", "update_note")
            elif "not measured" not in note:
                findings.limit(note)
    except SystemExit as error:
        findings.add(f"No update window: {error}", "update_windows", "not_measured", what="update_windows", why=str(error))
    try:
        update_drivers = ctx["run"]("update_drivers", start, end)
        findings.sources.append(update_drivers["folder"])
        for window in [window for window in update_drivers["windows"] if window["label"].endswith("| inside")]:
            update_label = window["label"][: -len(" | inside")]
            control_label = update_label + " | control"
            if window.get("error"):
                findings.add(f"{update_label}: drivers not measured ({window['error']}).", "update_drivers", "not_measured", what=update_label, why=window["error"])
                continue
            control_rows = {(row["level"], row["key"]): row for row in update_drivers["rows"] if row.get("window") == control_label}
            control_error = next((other.get("error") for other in update_drivers["windows"] if other["label"] == control_label), None)
            moved, movers = [], []
            inside = [row for row in update_drivers["rows"] if row.get("window") == window["label"]]
            for row in [row for row in inside if row["level"] == "page"][:5] + [row for row in inside if row["level"] == "query"][:5]:
                control_row = control_rows.get((row["level"], row["key"]))
                before = "not measured" if control_error else (f"{control_row['clicks_change_per_day']:+g} before" if control_row else "not in the control's top movers")
                moved.append(f"{row['level']} {row['key']} {row['clicks_change_per_day']:+g} inside ({before})")
                movers.append({"level": row["level"], "key": row["key"], "inside": row["clicks_change_per_day"],
                               "before": control_row["clicks_change_per_day"] if control_row and not control_error else None})
            findings.add(f"{update_label}: largest movers inside the window, with their change in the control (the days before against the days "
                         "before those): " + "; ".join(moved) + ".", "update_drivers", "update_movers", update=update_label, movers=movers)
        findings.limit("a mover that also moved in the control was already moving before the update; one that did not is the timing evidence, still not proof of cause")
    except SystemExit as error:
        findings.add(f"No update drivers: {error}", "update_drivers", "not_measured", what="update_drivers", why=str(error))
    outliers = ctx["run"]("outlier_days", start, end)
    findings.sources.append(outliers["folder"])
    days = [row for row in outliers["rows"] if str(row["outlier"]) in ("True", "true", "1")]
    findings.add("Outlier days: " + ("; ".join(f"{row['day']} ({row['clicks']} clicks{', ' + row['events'] if row['events'] else ''})" for row in days) or "none") + ".", "outlier_days",
                 "outlier_days", days=[{column: row[column] for column in ("day", "clicks", "events")} for row in days])
    findings.limit("timing only: a change inside a rollout window does not show the update caused it; check which queries "
                   "and pages moved, and whether the same pages moved outside the window")
    findings.limit("Google update dates come from the config: run `events sync` to check them against the Search Status Dashboard")
    return findings


def ctr_move(row):
    """One position group in words. It has no click rate in a period when it wasn't shown."""
    before, now = ("not shown" if row[column] is None else row[column] for column in ("ctr_prev", "ctr_now"))
    return f"{row['bucket']} CTR {before} -> {now} (share of impressions {row['impression_share_prev']} -> {row['impression_share_now']})"


def yoy_health(ctx):
    start, end = ctx["start"], ctx["end"]
    findings = Findings(f"Year over year: {start}..{end} against {against_dates(start, end, 'yoy', ctx['cfg'])} (search type {ctx['search_type']})")
    overview = ctx["run"]("overview", start, end, "yoy")
    findings.sources.append(overview["folder"])
    add_headline(findings, overview, "overview --compare yoy")
    monthly = ctx["run"]("yoy_monthly", start, end)
    findings.sources.append(monthly["folder"])
    findings.add("By month: " + ("; ".join(f"{row['window']} {percent(row['clicks_change_pct'])}" for row in monthly["rows"]) or "none measured") + ".", "yoy_monthly",
                 "by_month", months=[{"month": row["window"], "clicks_change_pct": row["clicks_change_pct"]} for row in monthly["rows"]])
    for window in monthly["windows"]:
        if window.get("error"):
            findings.add(f"{window['label']}: not compared ({window['error']}).", "yoy_monthly", "not_measured", what=window["label"], why=window["error"])
    for note in monthly["notes"]:
        if "not measured" not in note:
            findings.limit(note)
    query_classes = ctx["run"]("query_classes", start, end, "yoy")
    findings.sources.append(query_classes["folder"])
    add_ranked(findings, query_classes, "query_class", "query class", "query_classes --compare yoy")
    contribution = ctx["run"]("contribution", start, end, "yoy")
    findings.sources.append(contribution["folder"])
    add_ranked(findings, contribution, "segment", "page segment", "contribution --compare yoy")
    try:
        seasonality = ctx["run"]("seasonality", start, end, years=3)
        findings.sources.append(seasonality["folder"])
        complete_years = []
        # Only years whose window has data on every day count towards the three.
        for window in seasonality["windows"]:
            window_start, window_end = (dt.date.fromisoformat(day) for day in window["current"])
            # Named excluded days are not missing data.
            days_needed = calendar_days((window_start, window_end), ctx.get("exclude", []))
            if window["days_with_data"].get("searchdata_site_impression", {}).get("now", 0) >= days_needed:
                complete_years.append(window["label"])
            else:
                findings.limit(f"seasonality: {window['label']} ({window['current'][0]}..{window['current'][1]}) has missing days and is not counted")
        last_week = {year: [row for row in seasonality["rows"] if row["window"] == year][-1] for year in complete_years}
        if complete_years:
            findings.add("Seasonality (each year indexed to its first full week = 100, last week shown): " +
                         "; ".join(f"{year} {'n/a' if last_week[year]['index_to_first_full_week'] is None else last_week[year]['index_to_first_full_week']}" for year in complete_years) + ".", "seasonality",
                         "seasonality", years={year: last_week[year]["index_to_first_full_week"] for year in complete_years})
        if len(complete_years) < 3:
            findings.add(f"Only {len(complete_years)} year(s) with complete data in this window: seasonality cannot be settled (needs three).", "seasonality",
                         "too_few_years", complete_years=len(complete_years))
    except SystemExit as error:
        findings.add(f"No seasonality view: {error}", "seasonality", "not_measured", what="seasonality", why=str(error))
    findings.limit("year over year uses the same dates 364 days back, so weekdays match")
    for known_break in ctx["cfg"].get("known_breaks", []):
        findings.limit(f"known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}")
    return findings


def visibility(ctx):
    start, end = ctx["start"], ctx["end"]
    findings = Findings(f"Visibility (distinct pages and queries with impressions): {start}..{end} (search type {ctx['search_type']})")
    for compare in ("previous", "yoy"):
        try:
            reach = ctx["run"]("reach", start, end, compare)
            findings.sources.append(reach["folder"])
        except SystemExit as error:
            findings.add(f"No {compare} comparison: {error}", "reach", "not_measured", what=f"reach_{compare}", why=str(error))
            continue
        before = "previous period" if compare == "previous" else "same weekdays last year"
        if not reach["windows"][0]["days_with_data"].get("searchdata_url_impression", {}).get("prev"):
            findings.add(f"No comparison with the {before}: there is no data for {' to '.join(reach['windows'][0]['comparison'])}.", f"reach --compare {compare}", "not_measured",
                         what=f"reach_{compare}", why="no data in the comparison period")
            continue
        pages_now = sum(int(row["pages_now"]) for row in reach["rows"])
        pages_prev = sum(int(row["pages_prev"]) for row in reach["rows"])
        findings.add(f"Against the {before}: pages with impressions "
                     f"{pages_prev} -> {pages_now} ({percent(pct_change(pages_now, pages_prev))}); by segment: " +
                     "; ".join(f"{row['segment']} pages {percent(row['pages_change_pct'])}, queries {percent(row['queries_change_pct'])}" for row in reach["rows"]) + ".", f"reach --compare {compare}",
                     f"reach_{compare}", **reach_figures(reach, pages_prev, pages_now))
    try:
        lifecycle = ctx["run"]("page_lifecycle", start, end, "previous")
    except SystemExit as error:
        findings.add(f"No new and lost pages: {error}", "page_lifecycle", "not_measured", what="reach_previous", why=str(error))
        return findings
    findings.sources.append(lifecycle["folder"])
    findings.add("Pages by state against the previous period: " + "; ".join(
        f"{row['segment']} {row['state']} {row['pages']} ({row['clicks_change_per_day']:+g} clicks/day)" for row in lifecycle["rows"]) + ".", "page_lifecycle",
                 "pages_by_state", rows=[{column: row[column] for column in ("segment", "state", "pages", "clicks_change_per_day")} for row in lifecycle["rows"]])
    contribution = ctx["run"]("contribution", start, end, "previous")
    findings.sources.append(contribution["folder"])
    findings.add("Impressions per day by segment (previous -> current): " +
                 "; ".join(f"{row['segment']} {row['impressions_per_day_prev']} -> {row['impressions_per_day_now']}" for row in contribution["rows"]) + ".", "contribution",
                 "impressions_by_segment", rows=[{column: row[column] for column in ("segment", "impressions_per_day_prev", "impressions_per_day_now")} for row in contribution["rows"]])
    findings.limit("flat impressions can hide a shrinking footprint, and a growing footprint can hide falling clicks")
    findings.limit("query counts are distinct within each segment and do not add up across segments")
    return findings
