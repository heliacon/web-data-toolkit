"""A search performance dashboard: one page, a grid of panels, standard library only, no external requests.

  python3 -m toolkit.run dashboard                                        the latest 28 days against the 28 before
  python3 -m toolkit.run dashboard --start 2026-09-10 --end 2026-10-07    a chosen period against the one before
  python3 -m toolkit.run dashboard runs/<folder>                          from an existing run folder

It reads whatever the config names, the local database or BigQuery, so it shows the latest data each time it runs.
Overview first and detail below: stat tiles with the value, the absolute and percentage change and whether the change
is beyond normal day-to-day variation; a main chart of the metric chosen on a tile, with the 7-day average over faint
daily values, the gap to the comparison period filled in and Google updates as bars along the top; the top queries; what
drove the change; the pages and queries that gained and lost most; top pages, countries and devices. Yellow is always
something that got worse. Rises and falls also carry a sign and every chart has its numbers in a tooltip or a table."""
import os

from .charts import esc, sparkline, time_chart
from .colours import DARK, LIGHT, css
from .files import read_csv, read_json, write_text
from .measures import aligned, headline, num, series_of, verdicts_of
from .reports import all_events

REPORTS_USED = ["daily_both", "contribution", "query_classes", "ctr_drivers", "devices", "countries", "movers"]

FRAME_LIGHT = "--bg:#f4f4f2;--panel:#fff;--border:#d6d5d0;--ink:#141413;--ink2:#53524e;" + css(LIGHT)
FRAME_DARK = "--bg:#161615;--panel:#1f1f1e;--border:#393835;--ink:#f0efec;--ink2:#b5b3ab;color-scheme:dark;" + css(DARK)
CSS = f"""
:root{{{FRAME_LIGHT}}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{{FRAME_DARK}}}}}
:root[data-theme="dark"]{{{FRAME_DARK}}}
""" + """
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:13px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
main{padding:0 max(14px,env(safe-area-inset-left,0px)) 28px}
header{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:0 -14px 14px;padding:12px 14px;background:#ffd21f;color:#141413}
h1{font-size:19px;margin:0 8px 0 0;font-weight:800}
.chip{font-size:13px}p.chip{background:var(--panel);border:1px solid var(--border);padding:4px 9px}
.toggles{margin-left:auto;display:flex;flex-wrap:wrap;gap:14px;font-size:13px;align-items:center}
.toggles label{cursor:pointer}.toggles input{accent-color:#141413;vertical-align:-2px}
button.theme{background:#141413;border:0;color:#fff;font:inherit;font-size:13px;cursor:pointer;padding:4px 11px}
.grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:10px}
.panel{background:var(--panel);border:1px solid var(--border);padding:12px 14px;min-width:0}
.panel h2{font-size:13px;font-weight:600;margin:0 0 8px;color:var(--ink);display:flex;justify-content:space-between;gap:8px}
.panel h2 .badge{color:var(--ink2);font-weight:500}
.w3{grid-column:span 3}.w4{grid-column:span 4}.w6{grid-column:span 6}.w8{grid-column:span 8}.w12{grid-column:span 12}
@media (max-width:1000px){.w3{grid-column:span 6}.w4,.w6,.w8{grid-column:span 12}}
@media (max-width:520px){.w3{grid-column:span 12}}
.tile{cursor:pointer}.tile[aria-pressed="true"]{box-shadow:inset 0 0 0 2px var(--ink),inset 0 8px 0 0 var(--ink)}
.tile .v{font-size:44px;font-weight:650;line-height:1.05;letter-spacing:-.5px;margin:2px 0 4px}
.tile .d{font-size:14px;font-weight:600}.tile .s{font-size:12px;color:var(--ink2)}
@media (max-width:640px){.tile{grid-column:span 6}.tile .v{font-size:28px}.hero{overflow-x:auto}.hero svg{min-width:620px}}
.good{color:var(--ink)}.bad{display:inline-block;background:#ffd21f;color:#141413;padding:0 6px;margin-left:-1px}.flat{color:var(--ink2)}
svg{display:block;width:100%;height:auto;overflow:visible}
svg text{fill:var(--ink2);font-size:15px}.w3 svg text{font-size:18px}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;color:var(--ink2);font-size:12px;margin:0 0 6px}
.key{display:inline-block;width:18px;height:0;border-top:3px solid;vertical-align:middle;margin-right:6px}.sw{display:inline-block;width:12px;height:12px;vertical-align:-2px;margin-right:6px}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{padding:4px 6px;border-bottom:1px solid var(--grid);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal;overflow-wrap:anywhere}
th{color:var(--ink2);font-weight:600;font-size:11.5px}
tr.group th{color:var(--ink);text-align:left;padding-top:8px}
td.bar{width:26%;padding:4px 0}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.sub{color:var(--ink2);font-size:11.5px;margin:6px 0 0}
.hero{display:none}.hero.on{display:block}
body.no-updates .update,body.no-outliers .outlier{display:none}
.tip{position:fixed;pointer-events:none;background:var(--panel);color:var(--ink);border:1px solid var(--border);
padding:6px 8px;font-size:12px;display:none;box-shadow:0 4px 14px rgba(0,0,0,.25);white-space:pre}
ol.findings li{margin:0 0 4px}
:focus-visible{outline:2px solid var(--now);outline-offset:2px}
"""

JS = """
const tip=document.querySelector('.tip');
const show=(e,t)=>{tip.textContent=t;tip.style.display='block';tip.style.left=Math.min(e.clientX+12,innerWidth-280)+'px';tip.style.top=(e.clientY+12)+'px'};
const hide=()=>{tip.style.display='none'};
document.querySelectorAll('[data-tip]').forEach(el=>{el.addEventListener('mousemove',e=>show(e,el.dataset.tip));el.addEventListener('mouseleave',hide)});
document.querySelectorAll('svg[data-series]').forEach(svg=>{
  const d=JSON.parse(svg.dataset.series), line=svg.querySelector('.cross');
  svg.addEventListener('mousemove',e=>{const r=svg.getBoundingClientRect(), vb=svg.viewBox.baseVal;
    const x=(e.clientX-r.left)*vb.width/r.width; let i=Math.round((x-d.left)/d.step); i=Math.max(0,Math.min(d.rows.length-1,i));
    line.setAttribute('x1',d.left+i*d.step); line.setAttribute('x2',d.left+i*d.step); line.style.display=''; show(e,d.rows[i])});
  svg.addEventListener('mouseleave',()=>{line.style.display='none';hide()})});
const pick=m=>{document.querySelectorAll('.tile').forEach(t=>t.setAttribute('aria-pressed',t.dataset.metric===m));
  document.querySelectorAll('.hero').forEach(h=>h.classList.toggle('on',h.dataset.metric===m))};
document.querySelectorAll('.tile').forEach(t=>{t.addEventListener('click',()=>pick(t.dataset.metric));
  t.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(t.dataset.metric)}})});
document.querySelectorAll('[data-toggle]').forEach(box=>box.addEventListener('change',()=>document.body.classList.toggle('no-'+box.dataset.toggle,!box.checked)));
const themeButton=document.querySelector('button.theme');
if(themeButton)themeButton.addEventListener('click',()=>{const r=document.documentElement;
  const dark=r.dataset.theme?r.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches; r.dataset.theme=dark?'light':'dark'});
"""

# key, label, value format, change format, lower is better
METRICS = [
    ("clicks", "Clicks per day", "{:,.1f}", "{:+,.1f}", False),
    ("impressions", "Impressions per day", "{:,.0f}", "{:+,.0f}", False),
    ("ctr", "CTR", "{:.2f}%", "{:+.2f} pts", False),
    ("position", "Average position", "{:.1f}", "{:+.1f} places", True),
]


def _short(url):
    """A page URL without its scheme and host, so long URLs read as paths."""
    rest = url.split("://", 1)[-1]
    return "/" + rest.split("/", 1)[1] if "/" in rest else "/"


def _signed(text):
    return text.replace("-", "−")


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


def tile(key, label, value_format, change_format, lower_better, series, verdict, selected, chart):
    now, prev = headline(series, "now", key), headline(series, "prev", key)
    if now is None:
        return ""
    change = now - prev if prev is not None else None
    if change is None or abs(change) < 1e-9:
        tone, arrow = "flat", ""
    else:
        improved = change < 0 if lower_better else change > 0
        tone = "good" if improved else "bad"
        arrow = "▲ " if change > 0 else "▼ "
    percent = f"  {_signed(f'{change / prev * 100:+.1f}')}%" if prev and key != "position" else ""
    change_text = "no comparison" if change is None else arrow + _signed(change_format.format(change)) + percent
    return (f"<div class='panel w3 tile' role=button tabindex=0 data-metric={key} aria-pressed={'true' if selected else 'false'}>"
            f"<h2>{esc(label)}</h2><div class=v>{value_format.format(now)}</div>"
            f"<div class='d {tone}'>{esc(change_text)}</div>"
            f"<div class=s>{'against ' + value_format.format(prev) + ', ' + esc(verdict) if prev is not None else 'no comparison data'}</div>"
            f"{sparkline(chart['now']['average'][key], chart['prev']['average'][key], invert=lower_better)}</div>")


def _bar(change, largest):
    width = max(abs(change) / (largest or 1) * 48, 0.6)
    return (f"<svg viewBox='0 0 100 12' preserveAspectRatio='none' style='height:12px'><line x1=50 x2=50 y1=0 y2=12 stroke='var(--axis)' vector-effect=non-scaling-stroke />"
            f"<rect x={50 if change >= 0 else 50 - width:.1f} y=1 width={width:.1f} height=10 fill='var({'--up' if change >= 0 else '--down'})' "
            f"stroke='var({'--up' if change >= 0 else '--edge'})' vector-effect=non-scaling-stroke /></svg>")


def diverging_table(rows, name_key, before_key, now_key, change_key, unit, decimals=2, floor=None, top=8):
    """Rows sorted by size of change, with before and now columns and a signed bar on a zero line."""
    items = []
    for row in rows:
        change = num(row.get(change_key))
        if change is None:
            continue
        before, now = num(row.get(before_key)), num(row.get(now_key))
        if floor is not None and max(before or 0, now or 0) < floor:
            continue
        items.append((row[name_key], before, now, change))
    items.sort(key=lambda item: abs(item[3]), reverse=True)
    items = items[:top]
    if not items:
        return "<p class=sub>No rows above the floor.</p>"
    largest = max(abs(item[3]) for item in items)
    show_values = any(item[1] is not None for item in items)
    fmt = lambda value: "" if value is None else f"{value:,.{decimals}f}"
    head = "<th>before</th><th>now</th>" if show_values else ""
    body = "".join(f"<tr><td>{esc(name)}</td>" + (f"<td>{fmt(before)}</td><td>{fmt(now)}</td>" if show_values else "")
                   + f"<td>{_signed(f'{change:+,.{decimals}f}')}</td><td class=bar>{_bar(change, largest)}</td></tr>"
                   for name, before, now, change in items)
    return (f"<table><thead><tr><th>{esc(name_key.replace('_', ' '))}</th>{head}<th>change {esc(unit)}</th><th><span class=vh>bar</span></th></tr></thead>"
            f"<tbody>{body}</tbody></table>")


def movers_table(rows, level, floor_impressions, top=5):
    """Top gains and top losses by change in clicks per day, with position before and now."""
    items = [row for row in rows if row.get("level") == level
             and max(num(row.get("impressions_per_day_now")) or 0, num(row.get("impressions_per_day_prev")) or 0) >= floor_impressions]
    change = lambda row: num(row["clicks_change_per_day"]) or 0
    gains = sorted((row for row in items if change(row) > 0), key=lambda row: -change(row))[:top]
    losses = sorted((row for row in items if change(row) < 0), key=change)[:top]
    if not gains and not losses:
        return "<p class=sub>No rows above the floor.</p>"
    largest = max(abs(change(row)) for row in gains + losses)

    def position(row):
        before, now = num(row.get("position_prev")), num(row.get("position_now"))
        return "" if before is None or now is None else f"{before:.1f} → {now:.1f}"
    body = []
    for heading, group in (("Gained", gains), ("Lost", losses)):
        if not group:
            continue
        body.append(f"<tr class=group><th colspan=6>{heading}</th></tr>")
        for row in group:
            name = _short(row["key"]) if level == "page" else row["key"]
            body.append(f"<tr><td title='{esc(row['key'])}'>{esc(name)}</td><td>{num(row['clicks_per_day_prev']):,.2f}</td>"
                        f"<td>{num(row['clicks_per_day_now']):,.2f}</td><td>{_signed(f'{change(row):+,.2f}')}</td>"
                        f"<td>{esc(position(row))}</td><td class=bar>{_bar(change(row), largest)}</td></tr>")
    return (f"<table><thead><tr><th>{esc(level)}</th><th>before /day</th><th>now /day</th><th>change</th><th>position</th><th><span class=vh>bar</span></th></tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>")


def top_table(rows, level, top=10):
    """The pages or queries with the most clicks now: clicks and impressions per day, CTR, position."""
    items = [row for row in rows if row.get("level") == f"top {level}" and (num(row.get("clicks_per_day_now")) or 0) > 0][:top]
    if not items:
        return "<p class=sub>No rows.</p>"
    def position(row):
        value = num(row.get("position_now"))
        return "" if value is None else f"{value:.1f}"
    body = "".join(
        f"<tr><td title='{esc(row['key'])}'>{esc(_short(row['key']) if level == 'page' else row['key'])}</td>"
        f"<td>{num(row['clicks_per_day_now']):,.1f}</td><td>{num(row['impressions_per_day_now']):,.0f}</td>"
        f"<td>{(num(row['ctr_now']) or 0) * 100:.1f}%</td><td>{position(row)}</td></tr>"
        for row in items)
    return (f"<table><thead><tr><th>{esc(level)}</th><th>clicks /day</th><th>impr. /day</th><th>CTR</th><th>position</th></tr></thead>"
            f"<tbody>{body}</tbody></table>")


def dashboard(folder, cfg=None):
    folder = os.path.abspath(folder)
    runs = _runs(folder)
    if "daily_both" not in runs:
        raise SystemExit("dashboard needs a folder with daily data: run `dashboard`, or use an `ask diagnose` folder")
    findings_path = os.path.join(folder, "findings.json")
    findings = read_json(findings_path) if os.path.exists(findings_path) else None
    manifest, daily = runs["daily_both"][0]
    window = manifest.get("windows", [{}])[0]
    by_period = {period: sorted((row for row in daily if row["period"] == period), key=lambda row: row["day"]) for period in ("now", "prev")}
    days = {period: [row["day"][:10] for row in by_period[period]] for period in by_period}
    series = series_of(by_period)
    chart, calendar = aligned(series, days, window)

    bands = []
    if cfg:
        bands = [(str(start), str(end) if end else None, label) for start, end, label in all_events(cfg) if label.startswith("google")]

    verdicts = verdicts_of(series, days, (cfg or {}).get("stats", {}).get("alpha", 0.05))
    panels = [tile(key, label, value_format, change_format, lower, series, verdicts.get(key, "no test"), key == "clicks", chart)
              for key, label, value_format, change_format, lower in METRICS]
    heroes = []
    for key, label, value_format, _change, lower in METRICS:
        badge = value_format.format(headline(series, "now", key) or 0)
        heroes.append(f"<div class='hero{' on' if key == 'clicks' else ''}' data-metric={key}><h2>{esc(label)}<span class=badge>{esc(badge)}</span></h2>"
                      + time_chart(key, label, calendar["now"], calendar["prev"], chart, bands, invert=lower) + "</div>")
    legend = ("<div class=legend><span><span class=key style='border-color:var(--now)'></span>7-day average, this period</span>"
              "<span><span class=key style='border-color:var(--prev);border-width:2px'></span>the same for the period before</span>"
              "<span><span class=sw style='background:var(--down)'></span>worse than before</span>"
              "<span><span class=sw style='background:var(--gained)'></span>better</span><span>thin lines: each day</span>"
              "<span>○ a day outside the scale</span></div>")
    panels.append(f"<section class='panel w8 main'>{legend}{''.join(heroes)}<p class=sub>Click a tile to change the chart.</p></section>")
    movers = runs.get("movers") or runs.get("segment_drill")
    movers_rows = movers[0][1] if movers else []
    panels.append(f"<section class='panel w4'><h2>Top queries<span class=badge>this period</span></h2>{top_table(movers_rows, 'query')}</section>")
    clicks_now = headline(series, "now", "clicks") or 0
    if "contribution" in runs:
        panels.append("<section class='panel w6'><h2>What drove the change<span class=badge>clicks per day by segment</span></h2>"
                      + diverging_table(runs["contribution"][0][1], "segment", "clicks_per_day_prev", "clicks_per_day_now", "clicks_change_per_day",
                                        "per day", floor=max(0.5, clicks_now * 0.02)) + "</section>")
    if "ctr_drivers" in runs:
        part_rows = runs["ctr_drivers"][0][1]
        parts = [{"part": label, "pts": sum(num(row.get(column)) or 0 for row in part_rows) * 100} for label, column in
                 (("position mix", "from_position_mix"), ("click rate at the same position", "from_same_position_ctr"),
                  ("anonymised queries", "from_anonymised"))]
        panels.append("<section class='panel w6'><h2>What moved CTR<span class=badge>position mix or click rate</span></h2>"
                      + diverging_table(parts, "part", "none", "none", "pts", "in pts of CTR", decimals=3) + "</section>")
    if movers:
        chosen = next(((m, r) for m, r in movers if "excluded days" in m.get("label", "")), movers[0])
        note = ", outlier days left out" if "excluded days" in chosen[0].get("label", "") else ""
        if "movers" not in runs:
            note += ", inside the segment that changed most"
        floor = max(1.0, (headline(series, "now", "impressions") or 0) * 0.0005)
        for level, title in (("page", "Pages"), ("query", "Queries")):
            panels.append(f"<section class='panel w6'><h2>{title} that gained and lost most<span class=badge>clicks per day{esc(note)}</span></h2>"
                          f"{movers_table(chosen[1], level, floor)}<p class=sub>Only {'pages' if level == 'page' else 'queries'} with at least {floor:,.0f} impression{'' if round(floor) == 1 else 's'} a day in either period.</p></section>")
        panels.append(f"<section class='panel w6'><h2>Top pages<span class=badge>this period</span></h2>{top_table(movers_rows, 'page')}</section>")
    for report, column, title in (("countries", "country", "Countries"), ("devices", "device", "Devices"), ("query_classes", "query_class", "Brand and non-brand")):
        if report in runs and len(runs[report][0][1]) >= 2:
            panels.append(f"<section class='panel w3'><h2>{title}<span class=badge>clicks per day</span></h2>"
                          + diverging_table(runs[report][0][1], column, "clicks_per_day_prev", "clicks_per_day_now", "clicks_change_per_day",
                                            "", decimals=1, floor=max(0.5, clicks_now * 0.02), top=6) + "</section>")
    if findings:
        panels.append("<section class='panel w12'><h2>Findings</h2><ol class=findings>"
                      + "".join(f"<li>{esc(item['text'])}</li>" for item in findings.get("findings", [])) + "</ol><h2>Limits</h2><ul>"
                      + "".join(f"<li>{esc(limit)}</li>" for limit in findings.get("limits", [])) + "</ul></section>")

    site = (cfg or {}).get("site_url", "").replace("sc-domain:", "")
    title = site or "Search performance"
    current, comparison = window.get("current", ["", ""]), window.get("comparison", ["", ""])
    label_text = manifest.get("label", "")
    search_type = label_text.split("search type ", 1)[1].split(";", 1)[0] if "search type " in label_text else "WEB"
    toggles = ("<span class=toggles><label><input type=checkbox data-toggle=updates checked> Google updates</label>"
               "<label><input type=checkbox data-toggle=outliers checked> Outliers</label><button class=theme type=button>Light or dark</button></span>")
    page = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)}: search performance</title><style>{CSS}</style><body><main>"
            f"<header><h1>{esc(title)}</h1><span class=chip>{esc(current[0])} to {esc(current[1])}</span>"
            f"<span class=chip>against {esc(comparison[0])} to {esc(comparison[1])}</span><span class=chip>{esc(search_type)}</span>{toggles}</header>"
            f"<div class=grid>{''.join(panels)}</div></main><div class=tip></div><script>{JS}</script></body></html>")
    out = os.path.join(folder, "dashboard.html")
    write_text(out, page)
    return out
