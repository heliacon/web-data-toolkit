"""One HTML page from a run folder. The folder holds a single report, an `ask` playbook or a `refresh`.

The page puts the findings and limits first. Then it draws a chart for each run that has one:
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
import csv, html, json, math, os

from .colours import DARK, LIGHT, css


def _read_json(path):
    with open(path) as json_file:
        return json.load(json_file)


def _read_csv(path):
    with open(path, newline='') as csv_file:
        return list(csv.DictReader(csv_file))

CSS = """
svg{max-width:100%;height:auto}figure{max-width:100%}li,p,.sub,figcaption{overflow-wrap:anywhere}
:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
""" + f"""
:root{{--surface:#fff;--page:#f4f4f2;--ink:#141413;--ink2:#53524e;--ring:#d6d5d0;--panel:var(--surface);{css(LIGHT)}}}
@media (prefers-color-scheme:dark){{:root{{--surface:#1f1f1e;--page:#161615;--ink:#f0efec;--ink2:#b5b3ab;--ring:#393835;color-scheme:dark;{css(DARK)}}}}}
""" + """body{background:var(--page);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;padding:0 24px 24px}main>:not(h1){max-width:1080px}
h1{font-size:24px;font-weight:800;margin:0 -24px 8px;padding:14px 24px;background:#ffd21f;color:#141413}h2{font-size:17px;margin:28px 0 8px}h3{font-size:15px;margin:20px 0 6px}
.sub{color:var(--ink2);margin:0 0 16px}.card{background:var(--surface);border:1px solid var(--ring);padding:16px;margin:12px 0}
ol li{margin:0 0 8px}.src{color:var(--muted);font-size:13px}ul.limits li{color:var(--ink2)}
table{border-collapse:collapse;font-size:13px;width:100%}th,td{text-align:left;padding:4px 8px;border-bottom:1px solid var(--grid)}
th{color:var(--ink2);font-weight:600}th.n,td.n{text-align:right}td.n{font-variant-numeric:tabular-nums}td:first-child{white-space:nowrap}
h2 .rid{color:var(--muted);font-size:13px;font-weight:400;margin-left:8px}
details summary{cursor:pointer;color:var(--ink2)}svg text{fill:var(--ink2);font-size:13px}
.tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--ring);
padding:6px 8px;font-size:12px;display:none;box-shadow:0 2px 8px rgba(0,0,0,.12)}.legend{font-size:13px;color:var(--ink2)}
.tiles{display:flex;flex-wrap:wrap;gap:12px}.tile{flex:1 1 180px;background:var(--page);padding:10px 12px}
.tl{color:var(--ink2);font-size:13px}.tv{font-size:24px;font-weight:600;font-variant-numeric:tabular-nums}
.sw{display:inline-block;width:12px;height:12px;margin:0 5px 0 12px;vertical-align:-2px}
.chart{overflow-x:auto}@media (max-width:640px){.chart svg[width="100%"]{min-width:620px}}
"""
JS = """
const tip=document.querySelector('.tip');
document.querySelectorAll('[data-tip]').forEach(el=>{el.addEventListener('mousemove',e=>{tip.textContent=el.dataset.tip;
tip.style.display='block';tip.style.left=(e.clientX+12)+'px';tip.style.top=(e.clientY+12)+'px'});
el.addEventListener('mouseleave',()=>{tip.style.display='none'})});
document.querySelectorAll('svg[data-series]').forEach(svg=>{
  const d=JSON.parse(svg.dataset.series), line=svg.querySelector('.cross');
  svg.addEventListener('mousemove',e=>{const r=svg.getBoundingClientRect(), vb=svg.viewBox.baseVal;
    const x=(e.clientX-r.left)*vb.width/r.width; let i=Math.round((x-d.left)/d.step); i=Math.max(0,Math.min(d.rows.length-1,i));
    line.setAttribute('x1',d.left+i*d.step); line.setAttribute('x2',d.left+i*d.step); line.style.display='';
    tip.textContent=d.rows[i]; tip.style.whiteSpace='pre'; tip.style.display='block'; tip.style.left=(e.clientX+12)+'px'; tip.style.top=(e.clientY+12)+'px'});
  svg.addEventListener('mouseleave',()=>{line.style.display='none';tip.style.display='none'})});
"""


def esc(x):
    return html.escape("" if x is None else str(x))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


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
    "ctr_gap": "Which pages get fewer clicks than their position should bring?",
    "fading_pages": "Which pages have been losing clicks for months?",
    "page_switching": "Which queries keep changing page?",
    "new_pages": "How long do new pages take to get going?",
    "forecast": "How many clicks should we expect next?",
    "topics": "Which topics moved?",
    "query_types": "Which types of query moved?",
    "coverage": "How much of the traffic do the named queries hold?",
    "index_status": "Which pages aren't in Google's index?",
    "test": "Did the pages you changed do better than the control?",
    "pages": "How do the pages compare?",
    "ai_signal_check": "Do the conversational signals pick out AI searches?",
}


def _period_note(manifest, main_window, main_comparison=None):
    """'Last year, for comparison' or 'Another period' when a run covers other dates than the page's main period, so
    a run of last year's same change never reads like the headline."""
    import datetime as dt
    window = ((manifest.get("windows") or [{}])[0] or {}).get("current")
    note = ""
    # A report that reads one period has the same dates for both, so it is the main period and not the comparison.
    if window and main_comparison and list(window) == list(main_comparison) and list(window) != list(main_window or ()):
        note = f"The comparison period ({window[0]} to {window[1]}): "
    elif window and main_window and list(window) != list(main_window):
        days_back = (dt.date.fromisoformat(str(main_window[0])[:10]) - dt.date.fromisoformat(str(window[0])[:10])).days
        note = f"Last year, for comparison ({window[0]} to {window[1]}): " if 360 <= days_back <= 370 else f"Another period ({window[0]} to {window[1]}): "
    if "excluded days" in manifest.get("label", ""):
        note += "without the outlier days: "
    return note


def _daily_series(rows, window):
    """Both periods' daily clicks on their full calendars, paired by date: (values, dates) per period, None on a day
    with no data. The same alignment as the dashboard, so a missing day never shifts the comparison."""
    from .dashboard import _series, _aligned
    by_period = {period: sorted((row for row in rows if row.get("period") == period), key=lambda row: row["day"]) for period in ("now", "prev")}
    days = {period: [row["day"][:10] for row in by_period[period]] for period in by_period}
    chart, calendar = _aligned(_series(by_period), days, window or {})
    return chart, calendar


def chart_data(run, report, rows, window=None):
    """Tidy rows for the run's chart and a Vega-Lite spec that reads them: chart.csv and chart.vl.json in the run
    folder. Returns the file names written, or [] when the report has no chart of this kind."""
    tidy, spec = [], None
    if report == "daily_both":
        chart, calendar = _daily_series(rows, window)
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


def daily(rows, bands=(), window=None):
    """Clicks per day, the current period over the comparison period day for day, with Google update bands; then a
    strip of every day in each period with its median, so a few days or one outlier stay visible."""
    from .dashboard import time_chart   # one chart code path for the report and the dashboard
    if sum(row.get("period") == "now" for row in rows) < 2 or sum(row.get("period") == "prev" for row in rows) < 2:
        return ""
    chart, calendar = _daily_series(rows, window)
    line = time_chart("clicks", "Clicks per day", calendar["now"], calendar["prev"], chart, bands)
    clicks = {period: [value for value in chart[period]["clicks"] if value is not None] for period in ("now", "prev")}
    legend = ("<div class=legend><span class=sw style='background:var(--up)'></span>7-day average now, each day faint"
              "<span class=sw style='background:var(--prev)'></span>the period before"
              "<span class=sw style='background:var(--down)'></span>fewer clicks than before"
              "<span class=sw style='background:var(--gained)'></span>more</div>")
    return legend + line + strip(clicks)


def strip(clicks_by_period):
    """Every day as a dot on one clicks axis, comparison above current, with a median tick. Days far above the rest
    sit at the edge with their values, so they never squash the others."""
    width, height, left, right = 900, 120, 110, 60
    values = sorted(clicks_by_period["prev"] + clicks_by_period["now"])
    from .dashboard import _nice_ceiling
    typical = values[int(0.95 * (len(values) - 1))]
    highest = _nice_ceiling(max(typical * 1.15, 1))
    x = lambda value: left + (width - left - right) * min(value, highest) / highest
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Every day of each period on one clicks axis'>"]
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={x(value):.1f} x2={x(value):.1f} y1=8 y2={height - 24} stroke='var(--grid)' stroke-width=1 />"
                   f"<text x={x(value):.1f} y={height - 8} text-anchor=middle>{value:g}</text>")
    for index, (period, label) in enumerate((("prev", "before"), ("now", "now"))):
        days = sorted(clicks_by_period[period])
        centre_y = 30 + index * 40
        median = days[len(days) // 2] if len(days) % 2 else (days[len(days) // 2 - 1] + days[len(days) // 2]) / 2
        out.append(f"<text x={left - 10} y={centre_y + 4} text-anchor=end>{label}</text>")
        for day in days:
            out.append(f"<circle cx={x(day):.1f} cy={centre_y} r=5 fill='{'var(--up)' if period == 'now' else 'var(--muted)'}' fill-opacity=.5 "
                       f"stroke='var(--surface)' stroke-width=1 data-tip='{esc(f'{label}: {day:g} clicks')}' />")
        out.append(f"<line x1={x(median):.1f} x2={x(median):.1f} y1={centre_y - 11} y2={centre_y + 11} stroke='var(--ink)' stroke-width=2 "
                   f"data-tip='{esc(f'{label}: median {median:g} clicks a day, {len(days)} days')}' />")
        off_scale = [day for day in days if day > highest]
        if off_scale:
            shown = ", ".join(f"{day:g}" for day in off_scale[-2:]) + (f" +{len(off_scale) - 2}" if len(off_scale) > 2 else "")
            out.append(f"<text x={width - right + 6} y={centre_y + 4} data-tip='{esc(label + ' days beyond the scale: ' + ', '.join(f'{day:g}' for day in off_scale))}'>"
                       f"▸ {esc(shown)}</text>")
    out.append("</svg><div class=legend>clicks per day: each dot is a day, the upright line is the median; ▸ days beyond the scale, with their values</div>")
    return "".join(out)


FALL = "background:var(--down);box-shadow:inset 0 0 0 1px var(--edge)"
RISE = "background:var(--up)"


def _name(text, longest=42):
    """A label that fits: a page without its host, cut at the front because the end of a path says more."""
    text = str(text)
    if "://" in text:
        rest = text.split("://", 1)[1]
        text = "/" + rest.split("/", 1)[1] if "/" in rest else "/"
    return text if len(text) <= longest else "…" + text[-(longest - 1):]


def _name_room(names):
    return min(max(7.3 * max(len(name) for name in names) + 20, 90), 320)


def before_after(rows, top=10):
    """The top pages, or queries when there are no pages, by size of change: a hollow dot for clicks per day before, a
    full one for now and the change at the end of the row. The table below lists every row."""
    level = "page" if any(row.get("level") == "page" for row in rows) else "query"
    items = [row for row in rows if row.get("level", level) == level and num(row.get("clicks_change_per_day")) is not None]
    items = sorted(items, key=lambda row: abs(num(row["clicks_change_per_day"])), reverse=True)[:top]
    if len(items) < 3:
        return ""
    width, right, row_height = 900, 90, 28
    left = _name_room([_name(row.get("key", "")) for row in items])
    height = row_height * len(items) + 30
    from .dashboard import _nice_ceiling
    highest = _nice_ceiling(max(max(num(row["clicks_per_day_prev"]) or 0, num(row["clicks_per_day_now"]) or 0) for row in items) * 1.05 or 1)
    x = lambda value: left + 8 + (width - left - right - 8) * value / highest
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Clicks per day before and now for the top {level}s by change'>"]
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={x(value):.1f} x2={x(value):.1f} y1=4 y2={height - 22} stroke='var(--grid)' stroke-width=1 />"
                   f"<text x={x(value):.1f} y={height - 6} text-anchor=middle>{value:,.10g}</text>")
    for index, row in enumerate(items):
        before, now = num(row["clicks_per_day_prev"]) or 0, num(row["clicks_per_day_now"]) or 0
        centre_y = 18 + index * row_height
        name, change = str(row.get("key", "")), _signed(now - before, "{:+,.1f}")
        fill, edge = ("up", "up") if now >= before else ("down", "edge")
        out.append(f"<text x={left - 8:.0f} y={centre_y + 4} text-anchor=end>{esc(_name(name))}</text>"
                   f"<line x1={x(before):.1f} x2={x(now):.1f} y1={centre_y} y2={centre_y} stroke='var(--neutral)' stroke-width=3 />"
                   f"<circle cx={x(before):.1f} cy={centre_y} r=5 fill='var(--surface)' stroke='var(--neutral)' stroke-width=2 />"
                   f"<circle class={'rose' if now >= before else 'fell'} cx={x(now):.1f} cy={centre_y} r=7 fill='var(--{fill})' stroke='var(--{edge})' stroke-width=1.5 "
                   f"data-tip='{esc(f'{name}: {before:g} to {now:g} clicks/day ({change})')}' />"
                   f"<text x={width - 6} y={centre_y + 4} text-anchor=end style='font-weight:700'>{change}</text>")
    out.append("</svg>")
    legend = ("<div class=legend><span>clicks per day</span><span class=sw style='box-shadow:inset 0 0 0 2px var(--neutral);border-radius:50%'></span>before"
              f"<span class=sw style='{RISE};border-radius:50%'></span>now, up<span class=sw style='{FALL};border-radius:50%'></span>now, down</div>")
    return legend + "".join(out)


def waterfall(rows, key):
    """Clicks per day from the period before to now, one row for each part of the change, largest loss first. It reads
    down the page, so long names fit and a few parts do not become wide slabs."""
    rows = [row for row in rows if num(row.get("clicks_change_per_day")) is not None]
    if not rows:
        return ""
    start = sum(num(row["clicks_per_day_prev"]) for row in rows)
    end = sum(num(row["clicks_per_day_now"]) for row in rows)
    steps, level = [("before", 0, start, None)], start
    for row in sorted(rows, key=lambda row: num(row["clicks_change_per_day"])):
        change = num(row["clicks_change_per_day"])
        steps.append((str(row[key]), level, level + change, change))
        level += change
    steps.append(("now", 0, end, None))
    width, row_height, bar_height = 900, 34, 22
    left, right = _name_room([_name(step[0]) for step in steps]), 80
    height = row_height * len(steps) + 6
    highest = max(max(low, high) for _name_of, low, high, _change in steps) or 1
    x = lambda value: left + (width - left - right) * value / highest
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Waterfall of clicks per day by {esc(key)}'>"]
    for index, (name, low, high, change) in enumerate(steps):
        y = 6 + index * row_height
        bar_left, bar_width = x(min(low, high)), max(abs(x(high) - x(low)), 1.5)
        fill, edge = ("neutral", "neutral") if change is None else ("up", "up") if change >= 0 else ("down", "edge")
        label = f"{high:,.1f}" if change is None else _signed(change, "{:+,.1f}")
        tip_text = f"{name}: {label} clicks/day" + ("" if change is None else f" (from {low:,.1f} to {high:,.1f})")
        weight = " style='font-weight:700'" if change is None else ""
        out.append(f"<text x={left - 10:.0f} y={y + 16} text-anchor=end{weight}>{esc(_name(name))}</text>"
                   f"<rect x={bar_left:.1f} y={y} width={bar_width:.1f} height={bar_height} fill='var(--{fill})' stroke='var(--{edge})' data-tip='{esc(tip_text)}' />"
                   f"<text x={bar_left + bar_width + 8:.1f} y={y + 16}{weight}>{esc(label)}</text>")
        if index + 1 < len(steps):
            out.append(f"<line x1={x(high):.1f} x2={x(high):.1f} y1={y + bar_height} y2={y + row_height} stroke='var(--axis)' />")
    legend = (f"<div class=legend><span>clicks per day</span><span class=sw style='background:var(--neutral)'></span>total"
              f"<span class=sw style='{RISE}'></span>gained<span class=sw style='{FALL}'></span>lost</div>")
    return legend + "".join(out) + "</svg>"


def trend(rows, events_note=""):
    """Weekly clicks per day as one line. Weeks with a Google update or site event are shaded and named in the tooltip
    and the table."""
    points = [(row["week_start"], num(row.get("clicks_per_day")), row.get("events", "")) for row in rows
              if num(row.get("clicks_per_day")) is not None]
    if len(points) < 2:
        return ""
    from .dashboard import _nice_ceiling, day_label
    width, height, left, bottom, top = 900, 260, 56, 36, 16
    highest = _nice_ceiling(max(value for _week, value, _events in points) * 1.02 or 1)
    x = lambda index: left + (width - left - 64) * index / (len(points) - 1)
    y = lambda value: top + (height - top - bottom) * (1 - value / highest)
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Weekly clicks per day'>"]
    step = (width - left - 64) / (len(points) - 1)
    for index, (week, value, events) in enumerate(points):
        if events:
            out.append(f"<rect x={max(x(index) - step / 2, left):.1f} y={top} width={min(step, x(index) + step / 2 - left):.1f} height={height - top - bottom} fill='var(--band)' data-tip='{esc(week + ': ' + events)}' />")
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={left} x2={width} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--grid)' stroke-width=1 />"
                   f"<text x={left - 6} y={y(value) + 4:.1f} text-anchor=end>{value:,.10g}</text>")
    path = " ".join(f"{'M' if index == 0 else 'L'}{x(index):.1f},{y(value):.1f}" for index, (_week, value, _events) in enumerate(points))
    out.append(f"<path d='{path}' fill=none stroke='var(--now)' stroke-width=3 />")
    for index, (week, value, events) in enumerate(points):
        out.append(f"<circle cx={x(index):.1f} cy={y(value):.1f} r={4 if len(points) <= 30 else 1.5} fill='var(--now)' "
                   f"data-tip='{esc(f'week of {week}: {value:g} clicks/day' + (f' ({events})' if events else ''))}' />")
        if index % max(1, len(points) // 8) == 0:
            out.append(f"<text x={x(index):.1f} y={height - bottom + 16} text-anchor=middle>{day_label(week)}</text>")
    out.append(f"<text x={x(len(points) - 1) + 10:.1f} y={y(points[-1][1]) + 5:.1f} style='font-weight:700'>{points[-1][1]:,.0f}</text>")
    out.append("</svg><div class=legend><span class=sw style='background:var(--band)'></span>week with a Google update or site event "
               "(hover a band or point for the name)</div>")
    return "".join(out)


def _signed(v, fmt="{:+.1f}"):
    return fmt.format(v).replace("-", "−")


def tiles(rows):
    """Headline per day from the site table: the value now, the comparison value and the signed change. The change has
    no colour: the sign and the arrow carry it. For position the tile says that lower is higher on the page."""
    row = next((candidate for candidate in rows if candidate.get("source_table") == "searchdata_site_impression"),
               rows[0] if rows else None)
    if not row:
        return ""
    out = []
    for label, metric, fmt in (("Clicks per day", "clicks_per_day", "{:,.1f}"), ("Impressions per day", "impressions_per_day", "{:,.0f}"),
                               ("CTR", "ctr", "{:.2%}"), ("Average position", "position", "{:.2f}")):
        now, prev = num(row.get(metric + "_now")), num(row.get(metric + "_prev"))
        if now is None:
            continue
        arrow = "▲" if prev and now > prev else "▼" if prev and now < prev else "="
        change = "" if not prev else f"{arrow} {_signed(100 * (now - prev) / prev)}%"
        note = " (lower is higher on the page)" if metric == "position" else ""
        out.append(f"<div class=tile><div class=tl>{label}</div><div class=tv>{fmt.format(now)}</div>"
                   f"<div class=src>{change} against {fmt.format(prev) if prev is not None else 'no data'}{note}</div></div>")
    return "<div class=tiles>" + "".join(out) + "</div>"


def diverging(rows, key, value="clicks_change_per_day", unit="clicks/day", top=15):
    """Horizontal bars from zero, largest change first. A rise is black to the right, a fall is yellow to the left. Signed
    labels."""
    points = [(str(row[key]), num(row.get(value))) for row in rows if num(row.get(value)) is not None]
    points = sorted(points, key=lambda point: abs(point[1]), reverse=True)[:top]
    if len(points) < 3:   # one or two bars say less than the table
        return ""
    width, label_room, row_height = 900, 74, 28
    left = _name_room([_name(name) for name, _change in points])
    height = row_height * len(points) + 10
    largest = max(abs(change) for _name, change in points) or 1
    has_fall = any(change < 0 for _name, change in points)
    has_rise = any(change >= 0 for _name, change in points)
    # The value labels get label_room on each side of the bars, clear of the names.
    room = (width - left - 2 * label_room)
    zero_x = left + label_room + (room / 2 if has_fall and has_rise else room if has_fall else 0)
    scale = (room / 2 if has_fall and has_rise else room) / largest
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Change in {esc(unit)} by {esc(key)}, largest first'>",
           f"<line x1={zero_x:.1f} x2={zero_x:.1f} y1=2 y2={height - 2} stroke='var(--axis)' stroke-width=1 />"]
    for index, (name, change) in enumerate(points):
        row_top = 8 + index * row_height
        bar_width = max(abs(change) * scale, 1)
        x = zero_x if change >= 0 else zero_x - bar_width
        fill, edge = ("up", "up") if change >= 0 else ("down", "edge")
        label = _signed(change, "{:+,.6g}")
        label_x = zero_x + bar_width + 6 if change >= 0 else zero_x - bar_width - 6
        out.append(f"<text x={left - 8} y={row_top + row_height / 2 + 2:.1f} text-anchor=end>{esc(_name(name))}</text>"
                   f"<rect x={x:.1f} y={row_top + 2} width={bar_width:.1f} height={row_height - 8} fill='var(--{fill})' stroke='var(--{edge})' data-tip='{esc(f'{name}: {label} {unit}')}' />"
                   f"<text x={label_x:.1f} y={row_top + row_height / 2 + 2:.1f} text-anchor={'start' if change >= 0 else 'end'}>{esc(label)}</text>")
    out.append("</svg>")
    more = f". The {top} biggest of {len(rows)}, with all of them in the table." if len(rows) > top else ""
    return (f"<div class=legend><span>change in {esc(unit)}</span><span class=sw style='{RISE}'></span>up"
            f"<span class=sw style='{FALL}'></span>down{esc(more)}</div>" + "".join(out))


def scatter(rows):
    """update_drivers per update window: each page's change before the window on x, the control, against its change
    inside the window on y. A point on the vertical line moved only inside the window. Update timing needs that
    evidence."""
    windows = {}
    for row in rows:
        if row.get("level") != "page" or " | " not in row.get("window", ""):
            continue
        window, side = row["window"].rsplit(" | ", 1)
        change = num(row.get("clicks_change_per_day"))
        if change is not None:
            windows.setdefault(window, {}).setdefault(row["key"], {})[side] = change
    out = []
    for window, pages in list(windows.items())[:4]:
        points = [(page, sides["control"], sides["inside"]) for page, sides in pages.items() if "control" in sides and "inside" in sides]
        if not points:
            continue
        size, padding = 300, 40
        largest = max(max(abs(before), abs(inside)) for _page, before, inside in points) or 1
        coordinate = lambda value: padding + (size - 2 * padding) * (value + largest) / (2 * largest)
        y = lambda value: size - coordinate(value)
        figure = [f"<svg viewBox='0 0 {size + 90} {size}' width='{size + 90}' role='img' aria-label='{esc(window)}: change before against change inside'>",
                  f"<line x1={coordinate(0):.1f} x2={coordinate(0):.1f} y1={padding} y2={size - padding} stroke='var(--axis)' /><line x1={padding} x2={size - padding} y1={y(0):.1f} y2={y(0):.1f} stroke='var(--axis)' />",
                  f"<text x={size - padding + 8} y={y(0) + 4:.1f}>before ±{largest:g}</text>",
                  f"<text x={coordinate(0) + 6:.1f} y={padding - 6} text-anchor=start>inside ±{largest:g}</text>"]
        for page, before, inside in points:
            figure.append(f"<circle cx={coordinate(before):.1f} cy={y(inside):.1f} r=6 fill='var(--{'up' if inside >= 0 else 'down'})' stroke='var(--{'surface' if inside >= 0 else 'edge'})' stroke-width=1.5 "
                          f"data-tip='{esc(f'{page}: inside {inside:+g}, before {before:+g} clicks/day')}' />")
        out.append(f"<figure style='display:inline-block;vertical-align:top;width:390px;margin:0 8px 12px 0'>{''.join(figure)}</svg>"
                   f"<figcaption class=src>{esc(window)}; {len(points)} pages</figcaption></figure>")
    if not out:
        return ""
    return ("<div class=legend>clicks per day change: x = in the control period before the window, y = inside the window. "
            "A page on the vertical line moved only inside the window. Yellow pages lost clicks inside it.</div>" + "".join(out))


def areas(rows, top=6):
    """daily_segments as small multiples, largest segments first. Each segment gets one area on its own scale, with its
    peak labelled. The shape shows when each segment changed."""
    from .dashboard import day_label
    days_by_segment = {}
    for row in rows:
        days_by_segment.setdefault(row["segment"], []).append((str(row["day"])[:10], num(row["clicks"]) or 0))
    if not days_by_segment:
        return ""
    order = sorted(days_by_segment, key=lambda segment: -sum(clicks for _day, clicks in days_by_segment[segment]))[:top]
    out = []
    for segment in order:
        points = sorted(days_by_segment[segment])
        width, height, padding = 420, 110, 6
        if len(points) < 2:
            continue
        highest = max(clicks for _day, clicks in points) or 1
        x = lambda index: padding + (width - 2 * padding) * index / (len(points) - 1)
        y = lambda clicks: height - 18 - (height - 40) * clicks / highest
        line = " ".join(f"{'M' if index == 0 else 'L'}{x(index):.1f},{y(clicks):.1f}" for index, (_day, clicks) in enumerate(points))
        out.append(f"<figure style='display:inline-block;margin:0 12px 12px 0'><svg viewBox='0 0 {width} {height}' width='{width}' role='img' "
                   f"aria-label='Daily clicks, {esc(segment)}'><path d='{line} L{x(len(points) - 1):.1f},{height - 18} L{x(0):.1f},{height - 18} Z' fill='var(--band)' />"
                   f"<path d='{line}' fill=none stroke='var(--now)' stroke-width=2 />"
                   f"<line x1={padding} x2={width - padding} y1={height - 18} y2={height - 18} stroke='var(--axis)' />"
                   f"<text x={padding} y={height - 4}>{day_label(points[0][0])}</text><text x={width - padding} y={height - 4} text-anchor=end>{day_label(points[-1][0])}</text>"
                   f"<text x={width - padding} y=12 text-anchor=end>peak {highest:g}</text>"
                   + "".join(f"<rect x={x(index) - 3:.1f} y=0 width=6 height={height - 18} fill=transparent data-tip='{esc(f'{segment} {day}: {clicks:g} clicks')}' />"
                             for index, (day, clicks) in enumerate(points))
                   + f"</svg><figcaption class=src>{esc(segment)}: clicks per day (own scale)</figcaption></figure>")
    more = f" Largest {top} of {len(days_by_segment)} segments; all in the table." if len(days_by_segment) > top else ""
    return f"<div class=legend>one panel per segment, each on its own scale: compare shapes, not heights.{esc(more)}</div>" + "".join(out)


def _pair(before, now):
    """Fill and outline for now against before."""
    return ("up", "up") if now >= before else ("down", "edge")


def footprint(rows, top=8):
    """reach: the number of different pages and queries with impressions, by segment. The wide grey bar is before and the
    bar on it is now. Pages and queries each have their own scale."""
    panels = []
    for unit in ("pages", "queries"):
        items = [(str(row["segment"]), num(row.get(f"{unit}_prev")) or 0, num(row.get(f"{unit}_now")) or 0) for row in rows]
        items = sorted((item for item in items if max(item[1:])), key=lambda item: -max(item[1:]))[:top]
        if len(items) < 2:
            continue
        width, row_height, left, right = 390, 34, min(_name_room([_name(item[0], 18) for item in items]), 150), 90
        largest = max(max(before, now) for _segment, before, now in items)
        bar = lambda value: (width - left - right) * value / largest
        out = [f"<svg viewBox='0 0 {width} {row_height * len(items) + 4}' width='{width}' role='img' aria-label='Different {unit} with impressions by segment, before and now'>"]
        for index, (segment, before, now) in enumerate(items):
            y, (fill, edge) = 4 + index * row_height, _pair(before, now)
            out.append(f"<g data-tip='{esc(f'{segment}: {before:g} {unit} before, {now:g} now')}'><text x={left - 10:.0f} y={y + 17} text-anchor=end>{esc(_name(segment, 18))}</text>"
                       f"<rect x={left:.0f} y={y} width={max(bar(before), 1):.1f} height=24 fill='var(--before)' />"
                       f"<rect x={left:.0f} y={y + 7} width={max(bar(now), 1):.1f} height=10 fill='var(--{fill})' stroke='var(--{edge})' />"
                       f"<text x={left + bar(max(before, now)) + 8:.1f} y={y + 17}>{before:,.0f} → {now:,.0f}</text></g>")
        panels.append(f"<figure style='display:inline-block;margin:0 8px 8px 0'><figcaption class=src>different {unit}</figcaption>{''.join(out)}</svg></figure>")
    if not panels:
        return ""
    return (f"<div class=legend><span class=sw style='background:var(--before)'></span>before<span class=sw style='{RISE}'></span>now, same or more"
            f"<span class=sw style='{FALL}'></span>now, fewer</div>" + "".join(panels))


def months(rows):
    """yoy_monthly: clicks per day in each month on the same weekdays last year, wide and grey, with this year in front."""
    items = [(str(row["window"]), num(row.get("clicks_per_day_prev")), num(row.get("clicks_per_day_now"))) for row in rows]
    items = [item for item in items if item[1] is not None and item[2] is not None]
    if len(items) < 3:
        return ""
    import datetime as dt
    from .dashboard import _nice_ceiling
    width, height, left, top, bottom = 900, 270, 56, 24, 28
    highest = _nice_ceiling(max(max(before, now) for _month, before, now in items) or 1)
    y = lambda value: top + (height - top - bottom) * (1 - value / highest)
    slot = min((width - left) / len(items), 110)
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Clicks per day by month against the same weekdays last year'>"]
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={left} x2={width} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--grid)' /><text x={left - 6} y={y(value) + 4:.1f} text-anchor=end>{value:,.10g}</text>")
    for index, (month, before, now) in enumerate(items):
        middle, (fill, edge) = left + slot * (index + .5), _pair(before, now)
        change = _signed(100 * (now - before) / before, "{:+.0f}") + "%" if before else "new"
        name = f"{dt.date.fromisoformat(month[:7] + '-01'):%b}" + (f" {month[2:4]}" if index == 0 or month[5:7] == "01" else "")
        out.append(f"<g data-tip='{esc(f'{month}: {before:,.1f} last year, {now:,.1f} this year ({change})')}'>"
                   f"<rect x={middle - slot * .38:.1f} y={y(before):.1f} width={slot * .76:.1f} height={y(0) - y(before):.1f} fill='var(--before)' />"
                   f"<rect x={middle - slot * .2:.1f} y={y(now):.1f} width={slot * .4:.1f} height={y(0) - y(now):.1f} fill='var(--{fill})' stroke='var(--{edge})' />"
                   f"<text x={middle:.1f} y={y(max(before, now)) - 6:.1f} text-anchor=middle>{change}</text>"
                   f"<text x={middle:.1f} y={height - 8} text-anchor=middle>{name}</text></g>")
    return (f"<div class=legend><span>clicks per day</span><span class=sw style='background:var(--before)'></span>last year<span class=sw style='{RISE}'></span>this year, up"
            f"<span class=sw style='{FALL}'></span>this year, down</div>" + "".join(out) + "</svg>")


def seasons(rows):
    """seasonality: the same weeks in each year as an index where the first full week is 100. Weeks with days missing are left out."""
    import datetime as dt
    day_of_year = lambda row: dt.date.fromisoformat(str(row["week_start"])[:10]).timetuple().tm_yday
    current = {row["week"]: day_of_year(row) for row in rows if row["window"] == "this year"}
    years = {}
    for row in rows:
        index = num(row.get("index_to_first_full_week"))
        apart = abs(day_of_year(row) - current.get(row["week"], day_of_year(row)))
        if min(apart, 365 - apart) > 10:      # a year whose data starts late counts its weeks from another date
            continue
        if index is not None and (num(row.get("days")) or 0) >= 7:
            years.setdefault(row["window"], []).append((int(num(row["week"])), index, str(row["week_start"])))
    years = {name: points for name, points in years.items() if len(points) > 2}
    if len(years) < 2:
        return ""
    weeks = [week for points in years.values() for week, _index, _start in points]
    values = [index for points in years.values() for _week, index, _start in points]
    width, height, left, right, top, bottom = 900, 270, 56, 100, 14, 30
    pad = max(max(values) - min(values), 10) * .1
    low, high, first, last = min(values) - pad, max(values) + pad, min(weeks), max(weeks)
    x = lambda week: left + (width - left - right) * (week - first) / (last - first)
    y = lambda value: top + (height - top - bottom) * (1 - (value - low) / (high - low))
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='The same weeks in each year, first full week as 100'>"]
    size = next(size for size in (5, 10, 20, 25, 50, 100, 200, 500, 1000, 10 ** 9) if (high - low) / size <= 6)
    value = math.ceil(low / size) * size
    while value <= high:
        out.append(f"<line x1={left} x2={width - right} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--{'axis' if value == 100 else 'grid'})' />"
                   f"<text x={left - 6} y={y(value) + 4:.1f} text-anchor=end>{value:g}</text>")
        value += size
    for week in range(first, last + 1, max(1, (last - first) // 7)):
        out.append(f"<text x={x(week):.1f} y={height - 6} text-anchor=middle>week {week}</text>")
    styles = [("var(--now)", 3.4, ""), ("var(--prev)", 2, ""), ("var(--prev)", 1.6, " stroke-dasharray='6 4'"), ("var(--neutral)", 1.4, " stroke-dasharray='2 4'")]
    ends = []
    for (name, points), (colour, thick, dash) in zip(sorted(years.items(), key=lambda item: (item[0] != "this year", -int(item[0].split()[-1]) if item[0][-1].isdigit() else 0)), styles):
        line = " ".join(f"{x(week):.1f},{y(index):.1f}" for week, index, _start in points)
        out.append(f"<polyline points='{line}' fill=none stroke='{colour}' stroke-width={thick}{dash} stroke-linejoin=round />")
        out += [f"<circle cx={x(week):.1f} cy={y(index):.1f} r=7 fill=transparent data-tip='{esc(f'{name}, week of {start}: {index:g}')}' />" for week, index, start in points]
        ends.append([y(points[-1][1]), x(points[-1][0]), points[-1][2][:4], thick > 3])
    ends.sort()
    for upper, lower in zip(ends, ends[1:]):
        lower[0] = max(lower[0], upper[0] + 16)
    out += [f"<text x={end_x + 8:.1f} y={end_y + 4:.1f} style='font-weight:{700 if current else 400}'>{year}</text>" for end_y, end_x, year, current in ends]
    return "<div class=legend>clicks per day, where the first full week of each year is 100</div>" + "".join(out) + "</svg>"


def curve(rows, along, series, what, spread=None):
    """Percentages along a numbered axis, such as a position or a week, as lines on an axis from zero. The main one is first.
    spread is (low column, high column, scale, label) for a bar behind each point."""
    from .dashboard import _nice_ceiling
    points = {column: [(num(row.get(along)), num(row.get(column))) for row in rows if num(row.get(column)) is not None] for column, _label, _scale in series}
    points = {column: [(step, value * scale) for step, value in points[column]] for column, _label, scale in series}
    everything = [point for found in points.values() for point in found]
    if len(points[series[0][0]]) < 3:
        return ""
    width, height, left, right, bottom, top = 900, 290, 56, 200, 46, 16
    bars = [(num(row.get(along)), num(row.get(spread[0])) * spread[2], num(row.get(spread[1])) * spread[2]) for row in rows
            if num(row.get(spread[0])) is not None and num(row.get(spread[1])) is not None] if spread else []
    most = max([value for _step, value in everything] + [high for _step, _low, high in bars])
    highest = _nice_ceiling(most * 1.02 or 1)
    if most <= 100 < highest:              # a share can't be more than 100%
        highest = 100
    first, last = min(step for step, _value in everything), max(step for step, _value in everything)
    x = lambda step: left + (width - left - right) * (step - first) / max(last - first, 1)
    y = lambda value: top + (height - top - bottom) * (1 - value / highest)
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='{esc(what)} by {esc(along)}'>"]
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={left} x2={width - right} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--grid)' /><text x={left - 6} y={y(value) + 4:.1f} text-anchor=end>{value:,.10g}%</text>")
    steps = sorted({step for step, _value in everything})
    out += [f"<text x={x(step):.1f} y={height - 26} text-anchor=middle>{step:g}</text>" for step in steps[::max(1, round(len(steps) / 12))]]
    out.append(f"<text x={(left + width - right) / 2:.1f} y={height - 6} text-anchor=middle>{esc(along)}</text>")
    out += [f"<line x1={x(step):.1f} x2={x(step):.1f} y1={y(low):.1f} y2={y(high) - 1:.1f} stroke='var(--before)' stroke-width=12 data-tip='{esc(f'{along} {step:g}: {low:.3g}% to {high:.3g}%')}' />" for step, low, high in bars]
    ends = []
    for (column, label, _scale), (colour, thick, dash) in reversed(list(zip(series, LINES))):
        found = points[column]
        if not found:
            continue
        out.append(f"<path d='{' '.join(('L' if index else 'M') + f'{x(step):.1f},{y(value):.1f}' for index, (step, value) in enumerate(found))}' fill=none stroke='{colour}' stroke-width={thick}{dash} stroke-linejoin=round />")
        out += [f"<circle cx={x(step):.1f} cy={y(value):.1f} r={3.5 if thick > 3 else 1.5} fill='{colour}' data-tip='{esc(f'{label}, {along} {step:g}: {value:.3g}%')}' />" for step, value in found]
        ends.append([y(found[-1][1]), label, thick > 3, x(found[-1][0])])
    ends.sort(key=lambda end: end[0])
    for upper, lower in zip(ends, ends[1:]):
        lower[0] = max(lower[0], upper[0] + 16)
    over = max(max(end[0] for end in ends) - (height - bottom), 0)
    out += [f"<text x={end_x + 8:.1f} y={end_y - over + 4:.1f} style='font-weight:{700 if main else 400}'>{esc(text)}</text>" for end_y, text, main, end_x in ends]
    legend = f"<span>{esc(what)}</span>" + (f"<span class=sw style='background:var(--before)'></span>{esc(spread[3])}" if bars else "")
    return f"<div class=legend>{legend}</div>" + "".join(out) + "</svg>"


LINES = [("var(--now)", 3.2, ""), ("var(--prev)", 2, ""), ("var(--prev)", 1.8, " stroke-dasharray='7 4'"), ("var(--neutral)", 1.8, " stroke-dasharray='2 4'")]


def shares(rows, series, what):
    """Weekly shares as lines on one percentage axis. series is [(column, label)], the main one first. A week with a
    Google logging error is shaded. The line breaks where a week has no share, so a gap never reads as zero."""
    import datetime as dt
    from .dashboard import _nice_ceiling, day_label
    values = [num(row.get(column)) for row in rows for column, _label in series]
    values = [value for value in values if value is not None]
    if len(rows) < 2 or not values:
        return ""
    width, height, left, right, bottom, top = 900, 270, 56, 150, 30, 16
    highest = _nice_ceiling(max(values) * 1.02 or 1)
    first, last = (dt.date.fromisoformat(row["week_start"][:10]) for row in (rows[0], rows[-1]))
    x = lambda day: left + (width - left - right) * (dt.date.fromisoformat(day[:10]) - first).days / max((last - first).days, 1)
    y = lambda value: top + (height - top - bottom) * (1 - value / highest)
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='{esc(what)} by week'>"]
    half, errors = (width - left - right) / max((last - first).days, 1) * 3.5, False
    for row in rows:
        if num(row.get("data_error_days")):
            errors, start = True, max(x(row["week_start"]) - half, left)
            out.append(f"<rect x={start:.1f} y={top} width={min(x(row['week_start']) + half, width - right) - start:.1f} height={height - top - bottom} fill='var(--band)' />")
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={left} x2={width - right} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--grid)' /><text x={left - 6} y={y(value) + 4:.1f} text-anchor=end>{value:,.10g}%</text>")
    for index in range(0, len(rows), max(1, len(rows) // 7)):
        out.append(f"<text x={x(rows[index]['week_start']):.1f} y={height - 8} text-anchor=middle>{day_label(rows[index]['week_start'])}</text>")
    ends = []
    for (column, label), (colour, thick, dash) in reversed(list(zip(series, LINES))):
        path, previous = "", None
        for row in rows:
            value, day = num(row.get(column)), dt.date.fromisoformat(row["week_start"][:10])
            if value is None:
                previous = None
                continue
            path += f"{'L' if previous and (day - previous).days == 7 else 'M'}{x(row['week_start']):.1f},{y(value):.1f} "
            previous = day
            short = "" if row.get("days") in (7, "7") else f", {row.get('days')} days"
            out.append(f"<circle cx={x(row['week_start']):.1f} cy={y(value):.1f} r={3.5 if thick > 3 and len(rows) <= 40 else 1.5} fill='{colour}' data-tip='{esc(f'{label}, week of {day}: {value:g}%{short}')}' />")
            end = [y(value), f"{label} {value:g}%", thick > 3, x(row["week_start"])]
        if path:
            out.append(f"<path d='{path.strip()}' fill=none stroke='{colour}' stroke-width={thick}{dash} stroke-linejoin=round />")
            ends.append(end)
    ends.sort(key=lambda end: end[0])
    for upper, lower in zip(ends, ends[1:]):
        lower[0] = max(lower[0], upper[0] + 16)
    over = max([end[0] for end in ends] + [0]) - (height - bottom)      # labels pushed below the axis move up together
    for end in ends:
        end[0] -= max(over, 0)
    out += [f"<text x={end_x + 8:.1f} y={end_y + 4:.1f} style='font-weight:{700 if main else 400}'>{esc(text)}</text>" for end_y, text, main, end_x in ends]
    legend = f"<span>{esc(what)}</span>" + ("<span class=sw style='background:var(--band)'></span>week with a Google logging error, too low" if errors else "")
    return f"<div class=legend>{legend}</div>" + "".join(out) + "</svg>"


def _runs(folder):
    if os.path.exists(os.path.join(folder, "manifest.json")):
        return [folder]
    return [os.path.join(folder, name) for name in sorted(os.listdir(folder))
            if os.path.exists(os.path.join(folder, name, "manifest.json"))]


# the states come from impressions and the chart shows clicks, so the label names what was counted
LIFECYCLE = {"growing": "more impressions", "shrinking": "fewer impressions", "flat": "same impressions"}


def chart_for(report, rows, bands=(), window=None):
    """The chart of a report and its rows in the order the chart uses. The chart is empty when the report has none."""
    chart = ""
    if report == "contribution":
        chart = waterfall(rows, "segment")
    elif report == "query_classes":
        chart = waterfall(rows, "query_class")
    elif report == "weekly":
        chart = trend(rows)
    elif report == "overview":
        chart = tiles(rows)
    elif report in ("devices", "countries", "query_groups", "topics", "query_types"):
        chart = diverging(rows, {"devices": "device", "countries": "country", "topics": "topic", "query_types": "query_type"}.get(report, "query_group"))
    elif report == "appearance":
        chart = diverging([row for row in rows if row.get("appearance") != "(all)"], "appearance")
    elif report == "page_lifecycle":
        chart = diverging([dict(row, key=f"{row['segment']} / {LIFECYCLE.get(row['state'], row['state'])}") for row in rows], "key")
    elif report == "daily_both":
        chart = daily(rows, bands, window)
    elif report in ("movers", "segment_drill"):
        rows = sorted(rows, key=lambda row: num(row.get("clicks_change_per_day")) or 0)   # largest fall first, largest rise last
        chart = before_after(rows)
    elif report == "ctr_drivers":
        components = [{"part": label, "v": round(sum(num(row.get(column)) or 0 for row in rows), 5)} for label, column in
                      (("position mix (ranking)", "from_position_mix"), ("same position (presentation)", "from_same_position_ctr"),
                       ("anonymised", "from_anonymised"))]
        chart = diverging([dict(row, v=round(row["v"] * 100, 3)) for row in components], "part", "v", "percentage points of CTR")
    elif report == "update_drivers":
        chart = scatter(rows)
    elif report == "daily_segments":
        chart = areas(rows)
    elif report == "reach":
        chart = footprint(rows)
    elif report == "yoy_monthly":
        chart = months(rows)
    elif report == "seasonality":
        chart = seasons(rows)
    elif report == "ai_share":
        chart = shares(rows, [("ai_impression_share_pct", "impressions"), ("ai_click_share_pct", "clicks")], "AI share of all impressions and clicks")
    elif report == "conversational_share":
        ending = "_impression_share_pct"
        names = [name[:-len(ending)] for name in (rows[0] if rows else {}) if name.endswith(ending) and name not in ("any" + ending, "not_named" + ending)]
        size = lambda name: sum(num(row.get(f"{name}_impressions")) or 0 for row in rows)
        drawn = names if len(names) <= 3 else [name for name in names if name in sorted(names, key=size, reverse=True)[:3]]
        left_out = [name.replace("_", " ") for name in names if name not in drawn]
        chart = shares(rows, [("any" + ending, "any signal")] + [(name + ending, name.replace("_", " ")) for name in drawn],
                       "share of named impressions" + (f"; not drawn, smaller: {', '.join(left_out)}" if left_out else ""))
    elif report == "ctr_curve":
        chart = curve(rows, "position", [("curve_ctr", "your curve", 100)], "click rate at each position",
                      ("low_quarter_ctr", "high_quarter_ctr", 100, "the middle half of the queries at that position"))
    elif report == "new_pages":
        chart = curve([row for row in rows if row.get("segment") == "(all new pages)"], "week", [("had_a_click_pct", "had a click by then", 1), ("still_shown_pct", "shown that week", 1)], "share of new pages")
    elif report == "coverage":
        chart = shares(rows, [("named_click_pct", "clicks"), ("named_impression_pct", "impressions")], "share held by the queries Google names")
    elif report == "ctr_gap":
        chart = diverging([dict(row, short=-(num(row.get("missing_clicks")) or 0)) for row in rows if row.get("level") == "page"], "key", "short", "clicks against what the position should bring")
    elif report == "fading_pages":
        chart = diverging([dict(row, change=-(num(row.get("lost_per_day")) or 0)) for row in rows], "page", "change", "clicks per day since the best 12 weeks")
    elif report == "ai_share_movers":
        level = "page" if any(row.get("level") == "page" for row in rows) else "country"
        chart = diverging([row for row in rows if row.get("level") == level], "key", "ai_impression_share_change_points", "percentage points of AI share")
    return chart, rows


def render(folder, cfg=None):
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        raise SystemExit(f"no folder {folder}")
    parts, title, subtitle = [], os.path.basename(folder), ""
    findings_path = os.path.join(folder, "findings.json")
    if os.path.exists(findings_path):
        findings = _read_json(findings_path)
        title = findings["title"]
        parts.append("<div class=card><h2>Findings</h2><ol>" + "".join(
            f"<li>{esc(finding['text'])} <span class=src>({esc(finding['source'])})</span></li>" for finding in findings["findings"]) + "</ol>"
            "<h3>Limits</h3><ul class=limits>" + "".join(f"<li>{esc(limit)}</li>" for limit in findings["limits"]) + "</ul></div>")
    summary_path = os.path.join(folder, "SUMMARY.md")
    if os.path.exists(summary_path):
        parts.append(f"<div class=card><h2>Refresh summary</h2><pre style='white-space:pre-wrap'>{esc(open(summary_path).read())}</pre></div>")
    bands = []
    if cfg:
        from .reports import all_events
        bands = [(str(start), str(end) if end else None, label) for start, end, label in all_events(cfg) if label.startswith("google")]
    runs = _runs(folder)
    windows = [tuple((_read_json(os.path.join(run, "manifest.json")).get("windows") or [{}])[0].get("current") or ()) for run in runs]
    main_window = max(set(windows), key=lambda window: (windows.count(window), window)) if windows else None
    comparisons = [tuple((_read_json(os.path.join(run, "manifest.json")).get("windows") or [{}])[0].get("comparison") or ())
                   for run, window in zip(runs, windows) if window == main_window]
    comparisons = [window for window in comparisons if window]
    main_comparison = max(set(comparisons), key=lambda window: (comparisons.count(window), window)) if comparisons else None
    for run in runs:
        manifest = _read_json(os.path.join(run, "manifest.json"))
        result_path = os.path.join(run, "result.csv")
        rows = list(_read_csv(result_path)) if os.path.exists(result_path) and os.path.getsize(result_path) else []
        report = manifest.get("report", "")
        chart, rows = chart_for(report, rows, bands, (manifest.get("windows") or [{}])[0] or {})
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
        parts.append(f"<div class=card>{heading}<p class=sub>{esc(manifest.get('label', ''))}</p>{chart}{data_note}"
                     + (f"<ul class=limits>{notes}</ul>" if notes else "")
                     + f"<details{' open' if not chart else ''}><summary>Table</summary>{table(rows, label=f'Table: {report}, {os.path.basename(run)}')}</details>"
                     f"<p class=src>{esc(os.path.basename(run))}</p></div>")
    if not parts:
        raise SystemExit(f"nothing to render in {folder}")
    page = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)}</title><style>{CSS}</style><body><main><h1>{esc(title)}</h1><p class=sub>{esc(subtitle)}</p>"
            + "".join(parts) + f"</main><div class=tip></div><script>{JS}</script></body></html>")
    out = os.path.join(folder, "report.html")
    open(out, "w").write(page)
    return out
