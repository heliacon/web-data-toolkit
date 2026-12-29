"""One HTML page from a run folder. The folder holds a single report, an `ask` playbook or a `refresh`.

The page puts the summary, the findings and the limits first. Then it draws a chart for each run that has one:
  - waterfall: contribution, query_classes
  - weekly trend with Google update bands: weekly
  - stat tiles: overview
  - diverging bars: devices, countries, appearance, query_groups, page_lifecycle, ctr_drivers
  - daily line, the comparison period day for day with Google update bands, and a strip of every day: daily_both
  - arrows from before to now for the top pages and queries: movers, segment_drill
  - scatter per update window: update_drivers
  - area small multiples: daily_segments
  - lines of weekly shares: ai_share, conversational_share
  - diverging bars in percentage points: ai_share_movers
Every section is titled by the question it answers, with the report name beside it. A run over another period than
the main one, such as last year's same change, says so in its title. The daily chart and the change charts
(contribution, query_classes, devices, countries, query_groups, movers, segment_drill) also write chart.csv (tidy
rows) and chart.vl.json (a Vega-Lite spec that reads it), so the chart can be drawn again in another tool.
Every result also gets a table. The page uses the standard library only and makes no external requests.
The colours are the search-charts skill's palette. The diverging blue and red passed a colour blindness and contrast
validator in light and dark mode. That validator is not part of this repository.
Every chart has a table view. Colour is never the only signal: signed labels, the legend and text carry it too."""
import csv, datetime as dt, json, os

from .charts import chart_for, esc
from .colours import LIGHT, fill, web
from .headlines import unsafe
from .files import read_csv, read_json, read_text, write_text
from .measures import daily_series, num
from .reports import all_events
from .saved import excluded_days


CSS, JS = fill(web("report.css")), web("tips.js")


def table(rows, limit=200, label="Table"):
    if not rows:
        return "<p class=sub>No rows.</p>"
    columns = list(dict.fromkeys(name for row in rows for name in row))
    numbers = {column for column in columns if (filled := [row[column] for row in rows[:limit] if row.get(column) not in (None, "")]) and all(num(value) is not None for value in filled)}
    head = "".join(f"<th{' class=n' if column in numbers else ''}>{esc(column)}</th>" for column in columns)
    body = "".join("<tr>" + "".join(f"<td class={'n' if num(row.get(column)) is not None else ''}>{esc(row.get(column))}</td>"
                                    for column in columns) + "</tr>"
                   for row in rows[:limit])
    more = f"<p class=src>{len(rows) - limit} more rows in result.csv</p>" if len(rows) > limit else ""
    return f"<div style='overflow-x:auto' tabindex=0 role=region aria-label='{esc(label)}'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>{more}"


QUESTIONS = {
    "overview": "How did clicks, impressions, CTR and position change?",
    "contribution": "Which page segments drove the change?",
    "query_classes": "Brand, non-brand or anonymised: where did the change come from?",
    "reach": "Is the site showing for more or fewer pages and queries?",
    "outlier_days": "Which days were far from normal?",
    "outlier_drivers": "What was behind the unusual day?",
    "weekly": "How did clicks move week by week?",
    "update_windows": "What moved inside each Google update window?",
    "yoy_monthly": "How does each month compare with the same weekdays last year?",
    "seasonality": "Is the pattern seasonal?",
    "ctr_drivers": "Did CTR change through the mix of positions or at the same position?",
    "update_drivers": "Which pages moved inside the update window and not before it?",
    "page_lifecycle": "Which pages are new, lost, growing or shrinking?",
    "brand_helper": "Does the brand pattern catch the brand queries?",
    "query_groups": "Which query groups moved?",
    "daily_both": "Is the change bigger than the day-to-day spread?",
    "segment_drill": "Which pages and queries inside the segment moved?",
    "daily_segments": "When did each segment change?",
    "movers": "Which pages and queries gained and lost most?",
    "devices": "Which devices moved?",
    "countries": "Which countries moved?",
    "appearance": "Which search appearances moved?",
    "segment_helper": "Which URL patterns could the segments use?",
    "ai_share": "How much of Google Search is AI Overviews and AI Mode?",
    "ai_share_movers": "Where did the AI share move most?",
    "conversational_share": "Are searches getting more conversational?",
    "conversational_queries": "Do the conversational patterns match the right queries?",
    "ctr_curve": "What click rate does each position get on this site?",
    "near_page_one": "Which queries are just off page one?",
    "traffic_scenarios": "What could better positions or click rates bring?",
    "page_expected": "Does this page get the clicks its positions should bring?",
    "page_competing": "Which of your pages show for the same searches?",
    "page_index": "Is this page indexed?",
    "query_related": "Which other searches show the same pages?",
    "ranking_bands": "How many searches are in the top 3 and top 10?",
    "ranking_changes": "Which searches entered or left the top 10?",
    "query_ranking": "Where do your searches rank each week?",
    "query_cohorts": "Did the searches you kept change, or did other ones come and go?",
    "daily_devices": "How did each device move day by day?",
    "same_on_devices": "Did phone and desktop move differently on the same searches?",
    "page_queries": "Which queries bring each page its clicks?",
    "ctr_gap": "Which pages get fewer clicks than their position should bring?",
    "fading_pages": "Which pages have been losing clicks for months?",
    "page_switching": "Which queries keep changing page?",
    "new_pages": "How long do new pages take to get going?",
    "forecast": "How many clicks should we expect next?",
    "topics": "Which topics moved?",
    "query_types": "Which types of query moved?",
    "coverage": "How much of the traffic do the named queries hold?",
    "index_status": "Which pages aren't in Google's index?",
    "index_changes": "Which pages dropped out of Google's index or came in?",
    "sitemap_gaps": "How does your sitemap compare with the pages Google shows?",
    "page_list": "What is known about every page?",
    "audit_pages": "Which group is each page in?",
    "content_gaps": "Which growing topics have no clear page?",
    "internal_links": "Which pages could link to this one?",
    "orphan_pages": "Which pages does nothing link to?",
    "seasonal_calendar": "When is each topic in season?",
    "moved_pages": "What did each moved page keep?",
    "moved_weeks": "When did the clicks come back?",
    "moved_index": "Where did Google go from each old address?",
    "update_recovery": "How much came back after each Google update?",
    "rising_topics": "Which topics keep growing?",
    "where_it_changed": "Which countries and devices changed?",
    "query_type_searches": "Which searches are behind each type?",
    "ai_groups": "Which kinds of page do best in AI search?",
    "ai_and_clicks": "Did click rate fall where AI's share grew?",
    "analytics_compare": "Where are clicks and sessions furthest apart?",
    "wrong_page": "Does Google show the page you want?",
    "page_value": "What did each page cost and bring in?",
    "ai_visits": "How many visits came from AI assistants?",
    "monthly_numbers": "What are the numbers in this report?",
    "test": "Did the pages you changed do better than the control?",
    "pages": "How do the pages compare?",
    "ai_signal_check": "Do the conversational signals pick out AI searches?",
}


def _period_note(manifest, main_window, main_comparison=None):
    """'Last year, for comparison' or 'Another period' when a run covers other dates than the page's main period, so
    a run of last year's same change never reads like the headline."""
    window = ((manifest.get("windows") or [{}])[0] or {}).get("current")
    note = ""
    # A report that reads one period has the same dates for both, so it is the main period and not the comparison.
    if window and main_comparison and list(window) == list(main_comparison) and list(window) != list(main_window or ()):
        note = f"The comparison period ({window[0]} to {window[1]}): "
    elif window and main_window and list(window) != list(main_window):
        days_back = (dt.date.fromisoformat(str(main_window[0])[:10]) - dt.date.fromisoformat(str(window[0])[:10])).days
        note = f"Last year, for comparison ({window[0]} to {window[1]}): " if 360 <= days_back <= 370 else f"Another period ({window[0]} to {window[1]}): "
    if excluded_days(manifest):
        note += "without the outlier days: "
    return note


def chart_data(run, report, rows, window=None):
    """Tidy rows for the run's chart and a Vega-Lite spec that reads them: chart.csv and chart.vl.json in the run
    folder. Returns the file names written, or [] when the report has no chart of this kind."""
    tidy, spec = [], None
    if report == "daily_both":
        chart, calendar = daily_series(rows, window)
        blank = lambda value, digits: "" if value is None else round(value, digits)
        for period in ("prev", "now"):
            for index, date in enumerate(calendar[period]):
                values = {key: chart[period][key][index] for key in ("clicks", "impressions", "ctr", "position")}
                tidy.append({"period": "current" if period == "now" else "comparison", "day_number": index + 1, "date": date,
                             "clicks": blank(values["clicks"], 4), "impressions": blank(values["impressions"], 4),
                             "ctr_percent": blank(values["ctr"], 4), "position": blank(values["position"], 3)})
        spec = {"mark": {"type": "line", "point": True},
                "encoding": {"x": {"field": "day_number", "type": "quantitative", "title": "day of the period"},
                             "y": {"field": "clicks", "type": "quantitative", "title": "clicks"},
                             "color": {"field": "period", "type": "nominal", "scale": {"domain": ["comparison", "current"], "range": [LIGHT["prev"], LIGHT["now"]]}},
                             "tooltip": [{"field": "date"}, {"field": "period"}, {"field": "clicks"}]}}
    else:
        key = {"contribution": "segment", "query_classes": "query_class", "devices": "device", "countries": "country",
               "query_groups": "query_group", "movers": "key", "segment_drill": "key"}.get(report)
        if not key:
            return []
        if key == "key":   # the same rows the arrows chart draws: one level, pages when there are any
            level = "page" if any(row.get("level") == "page" for row in rows) else "query"
            rows = [row for row in rows if row.get("level", level) == level]
        several_windows = len({row.get("window") for row in rows}) > 1
        for row in rows:
            change = num(row.get("clicks_change_per_day"))
            if change is None:
                continue
            name = f"{row.get(key)} ({row.get('window')})" if several_windows else row.get(key)
            tidy.append({"level": row.get("level", key), "name": name, "clicks_per_day_before": num(row.get("clicks_per_day_prev")),
                         "clicks_per_day_now": num(row.get("clicks_per_day_now")), "change": change})
        spec = {"mark": "bar",
                "encoding": {"y": {"field": "name", "type": "nominal", "sort": {"field": "change", "order": "ascending"}, "title": None},
                             "x": {"field": "change", "type": "quantitative", "title": "change in clicks per day"},
                             "color": {"condition": {"test": "datum.change < 0", "value": LIGHT["down"]}, "value": LIGHT["up"]}, "stroke": {"value": LIGHT["edge"]},
                             "tooltip": [{"field": "name"}, {"field": "clicks_per_day_before"}, {"field": "clicks_per_day_now"}, {"field": "change"}]}}
    if not tidy:
        return []
    with open(os.path.join(run, "chart.csv"), "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(tidy[0]))
        writer.writeheader()
        writer.writerows(tidy)
    spec = {"$schema": "https://vega.github.io/schema/vega-lite/v5.json", "description": QUESTIONS.get(report, report),
            "data": {"url": "chart.csv"}, "width": 600, **spec}
    with open(os.path.join(run, "chart.vl.json"), "w") as file:
        json.dump(spec, file, indent=2)
    return ["chart.csv", "chart.vl.json"]


def _runs(folder):
    if os.path.exists(os.path.join(folder, "manifest.json")):
        return [folder]
    return [os.path.join(folder, name) for name in sorted(os.listdir(folder))
            if os.path.exists(os.path.join(folder, name, "manifest.json"))]


def render(folder, cfg=None):
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        raise SystemExit(f"no folder {folder}")
    parts, title, subtitle = [], os.path.basename(folder), ""
    findings_path = os.path.join(folder, "findings.json")
    if os.path.exists(findings_path):
        findings = read_json(findings_path)
        title = findings["title"]
        if findings.get("summary"):                  # a folder from before v1.4 has none
            parts.append("<div class=card><h2>In short</h2><ul>" + "".join(f"<li>{esc(line)}</li>" for line in findings["summary"]) + "</ul></div>")
        kept = {read_json(os.path.join(run, "manifest.json")).get("report") for run in _runs(folder)}
        evidence = lambda source: ", ".join(f"<a href='#{esc(name)}'>{esc(name)}</a>" if name in kept else esc(name) for name in source.split(", "))
        parts.append("<div class=card><h2>Findings</h2><ol>" + "".join(
            f"<li>{esc(finding['text'])} <span class=src>({evidence(finding['source'])})</span></li>" for finding in findings["findings"]) + "</ol>"
            "<h3>Limits</h3><ul class=limits>" + "".join(f"<li>{esc(limit)}</li>" for limit in findings["limits"]) + "</ul></div>")
    summary_path = os.path.join(folder, "SUMMARY.md")
    if os.path.exists(summary_path):
        parts.append(f"<div class=card><h2>Refresh summary</h2><pre style='white-space:pre-wrap'>{esc(read_text(summary_path))}</pre></div>")
    bands = []
    if cfg:
        bands = [(str(start), str(end) if end else None, label) for start, end, label in all_events(cfg) if label.startswith("google")]
    runs = _runs(folder)
    windows = [tuple((read_json(os.path.join(run, "manifest.json")).get("windows") or [{}])[0].get("current") or ()) for run in runs]
    main_window = max(set(windows), key=lambda window: (windows.count(window), window)) if windows else None
    comparisons = [tuple((read_json(os.path.join(run, "manifest.json")).get("windows") or [{}])[0].get("comparison") or ())
                   for run, window in zip(runs, windows) if window == main_window]
    comparisons = [window for window in comparisons if window]
    main_comparison = max(set(comparisons), key=lambda window: (comparisons.count(window), window)) if comparisons else None
    linked, before = set(), len(parts)
    for run in runs:
        manifest = read_json(os.path.join(run, "manifest.json"))
        result_path = os.path.join(run, "result.csv")
        rows = list(read_csv(result_path)) if os.path.exists(result_path) and os.path.getsize(result_path) else []
        report = manifest.get("report", "")
        window = (manifest.get("windows") or [{}])[0] or {}
        chart, rows = chart_for(report, rows, bands, window, unsafe(cfg or {}, window)[1])
        notes = "".join(f"<li>{esc(note)}</li>" for note in manifest.get("notes", []))
        data_files = chart_data(run, report, rows, (manifest.get("windows") or [{}])[0] or {}) if chart else []
        data_note = (f"<p class=src>Chart data: {esc(os.path.basename(run))}/chart.csv, Vega-Lite spec chart.vl.json</p>" if data_files else "")
        question = _period_note(manifest, main_window, main_comparison) + QUESTIONS.get(report, report)
        if len(runs) == 1 and not parts:            # one report by itself: its question is the page's title
            title, heading = question, ""
        else:
            heading = f"<h2>{esc(question)}<span class=rid>{esc(report)}</span></h2>"
        if chart:
            chart = f"<div class=chart tabindex=0 role=region aria-label='Chart: {esc(report)}, {esc(os.path.basename(run))}'>{chart}</div>"
        anchor = "" if report in linked else f" id='{esc(report)}'"
        linked.add(report)
        parts.append(f"<div class=card{anchor}>{heading}<p class=sub>{esc(manifest.get('label', ''))}</p>{chart}{data_note}"
                     + (f"<ul class=limits>{notes}</ul>" if notes else "")
                     + f"<details{' open' if not chart else ''}><summary>Table</summary>{table(rows, label=f'Table: {report}, {os.path.basename(run)}')}</details>"
                     f"<p class=src>{esc(os.path.basename(run))}</p></div>")
    if any(name.endswith("_monthly_numbers") for name in map(os.path.basename, runs)):        # a report to send: the page groups stay in sight and a link opens the rest
        cards = parts[before:]
        seen = [card for card in cards if "<span class=rid>contribution</span>" in card]
        parts[before:] = seen + ["<details class=behind><summary>The reports behind it</summary>" + "".join(card for card in cards if card not in seen) + "</details>"]
    if not parts:
        raise SystemExit(f"nothing to render in {folder}")
    page = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)}</title><style>{CSS}</style><body><main><h1>{esc(title)}</h1><p class=sub>{esc(subtitle)}</p>"
            + "".join(parts) + f"</main><div class=tip></div><script>{JS}</script></body></html>")
    out = os.path.join(folder, "report.html")
    write_text(out, page)
    return out
