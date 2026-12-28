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
import csv
import errno
import html
import json
import math
import os

from .colours import DARK, LIGHT, css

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


def esc(value):
    return html.escape("" if value is None else str(value))


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _nice_ceiling(value):
    """The next round number at or above the value, for the top of an axis with four steps."""
    if value <= 0:
        return 1
    power = 10 ** math.floor(math.log10(value))
    for factor in (1, 1.2, 1.6, 2, 2.4, 3, 4, 5, 6, 8, 10):      # a quarter of each is a round number too
        if factor * power >= value:
            return factor * power
    return 10 * power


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
        manifest = json.load(open(manifest_path))
        rows_path = os.path.join(path, "result.csv")
        rows = list(csv.DictReader(open(rows_path, newline=""))) if os.path.exists(rows_path) and os.path.getsize(rows_path) else []
        out.setdefault(manifest.get("report", name), []).append((manifest, rows))
    return out


def _rolling(top, under=None, window=7):
    """Trailing figure over up to `window` days; None where no day in the window has a value. Without `under` it is the
    average per day. With `under` it is the sum of `top` over the sum of `under`, the only right way to average a ratio
    such as CTR over several days (kb/mistakes.md)."""
    out = []
    for index in range(len(top)):
        days = range(max(0, index - window + 1), index + 1)
        recent = [day for day in days if top[day] is not None]
        total = sum(top[day] for day in recent)
        below = len(recent) if under is None else sum(under[day] for day in recent)
        out.append(total / below if below else None)
    return out


def _series(by_period):
    """Daily values of each metric for both periods: clicks, impressions, CTR in percent, average position."""
    out = {}
    for period, rows in by_period.items():
        clicks = [num(row["clicks"]) or 0 for row in rows]
        impressions = [num(row["impressions"]) or 0 for row in rows]
        positions = [num(row["position_sum"]) or 0 for row in rows]
        out[period] = {"clicks": clicks, "impressions": impressions,
                       "ctr": [c / i * 100 if i else None for c, i in zip(clicks, impressions)],
                       "position": [p / i + 1 if i else None for p, i in zip(positions, impressions)],
                       "position_sum": positions, "_totals": (sum(clicks), sum(impressions), sum(positions), len(rows))}
    return out


def _aligned(series, days, window):
    """Each chart series on the full calendar of its period, None on a day with no data, so the current and comparison
    periods line up day for day by date even when a day is missing. "average" holds the 7-day line of each metric."""
    import datetime as dt
    daily = ("clicks", "impressions", "ctr", "position", "position_sum")

    def with_averages(values):
        ctr = _rolling(values["clicks"], values["impressions"])
        position = _rolling(values["position_sum"], values["impressions"])
        values["average"] = {"clicks": _rolling(values["clicks"]), "impressions": _rolling(values["impressions"]),
                             "ctr": [None if value is None else value * 100 for value in ctr],
                             "position": [None if value is None else value + 1 for value in position]}
        return values
    out, calendars = {}, {}
    for period, name in (("now", "current"), ("prev", "comparison")):
        first, last = (window.get(name) or [None, None])[:2]
        if not first:
            calendars[period] = days[period]
            out[period] = with_averages({key: list(series[period][key]) for key in daily})
            continue
        start, end = dt.date.fromisoformat(str(first)[:10]), dt.date.fromisoformat(str(last)[:10])
        calendars[period] = [(start + dt.timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]
        index = {day: n for n, day in enumerate(days[period])}
        out[period] = with_averages({key: [series[period][key][index[day]] if day in index else None for day in calendars[period]]
                                     for key in daily})
    return out, calendars


def _headline(series, period, key):
    clicks, impressions, positions, days = series[period]["_totals"]
    if not days:
        return None
    if key == "clicks":
        return clicks / days
    if key == "impressions":
        return impressions / days
    if key == "ctr":
        return clicks / impressions * 100 if impressions else None
    return positions / impressions + 1 if impressions else None


def _variation(series, days, key):
    """Whether the change is beyond normal day-to-day variation, from the toolkit's weekday-matched tests."""
    from . import stats
    now, prev = series["now"], series["prev"]
    try:
        if key in ("clicks", "impressions"):
            p = stats.permutation_test(now[key], prev[key], days["now"], days["prev"], n=2000)["p"]
        elif key == "ctr":
            p = stats.bootstrap_ratio(now["clicks"], now["impressions"], prev["clicks"], prev["impressions"], days["now"], days["prev"], n=1000)["p"]
        else:
            sums = lambda period: [(value - 1) * impressions for value, impressions in zip(series[period]["position"], series[period]["impressions"])
                                   if value is not None]
            weights = lambda period: [impressions for impressions in series[period]["impressions"] if impressions]
            p = stats.bootstrap_ratio(sums("now"), weights("now"), sums("prev"), weights("prev"), None, None, n=1000)["p"]
    except (ValueError, ZeroDivisionError):
        return "no test"
    return "beyond normal variation" if p < 0.05 else "within normal variation"


def day_label(iso):
    """2026-11-03 as 3 Nov."""
    import datetime as dt
    day = dt.date.fromisoformat(str(iso)[:10])
    return f"{day.day} {day:%b}"


def gap(now, before, x, y, lower_better=False):
    """The area between two lines, split where they cross: yellow where now is worse than before, grey where it is better."""
    paths = {True: [], False: []}
    run, side = [], None

    def close():
        if len(run) > 1 and side is not None:          # with no side the lines are the same
            points = [(px, a) for px, a, _b in run] + [(px, b) for px, _a, b in reversed(run)]
            paths[side].append("M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in points) + " Z")
    last = None
    for index, (a, b) in enumerate(zip(now, before)):
        if a is None or b is None:
            close()
            run, side, last = [], None, None
            continue
        difference = a - b if lower_better else b - a
        point = (x(index), y(a), y(b))
        if last and difference and last[1] and (difference > 0) != (last[1] > 0):      # the lines cross between two days
            share = last[1] / (last[1] - difference)
            crossing = (last[0][0] + (point[0] - last[0][0]) * share, last[0][1] + (point[1] - last[0][1]) * share)
            run.append((*crossing, crossing[1]))
            close()
            run, side = [(*crossing, crossing[1])], None
        elif difference and side is not None and (difference > 0) != side:               # they met on the day before, then crossed
            close()
            run, side = [last[0]], None
        if difference and side is None:
            side = difference > 0
        run.append(point)
        last = (point, difference)
    if side is not None:
        close()
    return "".join(f"<path class={name} d='{' '.join(paths[worse])}' fill='var(--{fill})' stroke=none />"
                   for worse, name, fill in ((False, "better", "gained"), (True, "worse", "down")) if paths[worse])


def _sparkline(now, prev, invert=False):
    """Both arguments are 7-day averages."""
    values = [value for value in now + prev if value is not None]
    if len(values) < 2:
        return ""
    low, high = min(values), max(values)
    span = (high - low) or 1
    y = (lambda value: 3 + (value - low) / span * 38) if invert else (lambda value: 41 - (value - low) / span * 38)
    step = 100 / max(1, max(len(now), len(prev)) - 1)

    def line(series, colour, width):
        points = [(index, value) for index, value in enumerate(series) if value is not None]
        if len(points) < 2:
            return ""
        coords = " ".join(f"{index * step:.1f},{y(value):.1f}" for index, value in points)
        return f"<polyline points='{coords}' fill=none stroke='{colour}' stroke-width={width} vector-effect=non-scaling-stroke />"
    return (f"<svg viewBox='0 0 100 44' preserveAspectRatio='none' style='height:44px;margin-top:10px' role='img' "
            f"aria-label='7-day average, current period and comparison period'>{gap(now, prev, lambda index: index * step, y, invert)}"
            f"{line(prev, 'var(--prev)', 1)}{line(now, 'var(--now)', 2.2)}</svg>")


def tile(key, label, value_format, change_format, lower_better, series, days, selected, chart):
    now, prev = _headline(series, "now", key), _headline(series, "prev", key)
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
            f"<div class=s>{'against ' + value_format.format(prev) + ', ' + esc(_variation(series, days, key)) if prev is not None else 'no comparison data'}</div>"
            f"{_sparkline(chart['now']['average'][key], chart['prev']['average'][key], invert=lower_better)}</div>")


def time_chart(key, label, days_now, days_prev, chart, bands, invert=False, height=440):
    """7-day averages over faint daily values, the comparison period day for day and the gap between the two filled in:
    yellow where this period is worse and grey where it is better. Google updates are bars along the top. The scale holds
    every average of 7 full days. A single day outside it is a hollow marker at the edge, so one spike does not flatten the
    rest. In the first six days the average covers fewer days: where that is outside the scale the line starts later."""
    now, prev = chart["now"][key], chart["prev"][key]
    average_now, average_prev = chart["now"]["average"][key], chart["prev"]["average"][key]
    width, count = 1000, len(now)
    seen = [band for band in bands if any(band[0] <= day <= (band[1] or "9999") for day in days_now)]
    left, right, top, bottom = 62, 64, 40 if seen else 14, 34
    values = sorted(value for value in now + prev if value is not None)
    if count < 2 or not values:
        return ""
    averages = [value for value in average_now[6:] + average_prev[6:] if value is not None] or values[:1]
    if invert:
        low = max(0, math.floor(min(values[int(0.05 * (len(values) - 1))] * 0.9, min(averages))))
        high = _nice_ceiling(max(values[int(0.95 * (len(values) - 1))] * 1.05, max(averages)))
    else:
        low = 0
        high = _nice_ceiling(max(values[int(0.95 * (len(values) - 1))] * 1.15, max(averages) * 1.02))
    span = (high - low) or 1
    plot_bottom = height - bottom
    step = (width - left - right) / (count - 1)
    x = lambda index: left + index * step

    def y(value):
        share = (min(max(value, low), high) - low) / span
        return top + (plot_bottom - top) * (share if invert else 1 - share)
    decimals = 2 if key == "ctr" else 1 if key == "position" else 0
    fmt = lambda value: "no data" if value is None else f"{value:,.{decimals}f}"
    rows = [f"{days_now[index]}   {fmt(now[index])}\n{days_prev[index] if index < len(days_prev) else 'no day'}   "
            f"{fmt(prev[index]) if index < len(prev) else 'no data'}   (comparison)" for index in range(count)]
    out = [f"<svg viewBox='0 0 {width} {height}' role='img' aria-label='{esc(label)}: current period and comparison period by day' "
           f"data-series='{esc(json.dumps(dict(left=left, step=step, rows=rows)))}'>"]
    label_end = 0
    for start, end, name in seen:
        inside = [index for index, day in enumerate(days_now) if start <= day <= (end or "9999")]
        x0, x1 = max(left, x(inside[0]) - step / 2), min(width - right, x(inside[-1]) + step / 2)
        text = f"{name}: {start} to {end or 'ongoing'}"
        short = name.replace("google ", "")
        out.append(f"<g class=update><rect x={x0 + 1:.1f} y={top - 12} width={x1 - x0 - 2:.1f} height=6 fill='var(--neutral)' data-tip='{esc(text)}' />")
        if start >= days_now[0]:
            out.append(f"<line x1={x0 + 1:.1f} x2={x0 + 1:.1f} y1={top - 6} y2={plot_bottom} stroke='var(--neutral)' stroke-dasharray='2 4' />")
        if x0 >= label_end:                      # a label that would run into the one before is left to the tooltip
            out.append(f"<text x={x0 + 1:.1f} y={top - 19}>{esc(short)}</text>")
            label_end = x0 + 8 * len(short) + 14
        out.append("</g>")
    ticks = 4
    for tick in range(ticks + 1):
        value = low + span * tick / ticks
        out.append(f"<line x1={left} x2={width - right} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--grid)' />"
                   f"<text x={left - 8} y={y(value) + 4:.1f} text-anchor=end>{value:,.10g}{'%' if key == 'ctr' else ''}</text>")

    average_now, average_prev = ([value if value is not None and low <= value <= high else None for value in series]
                                 for series in (average_now, average_prev))

    def points(series):
        return [(x(index), y(value)) for index, value in enumerate(series[:count]) if value is not None]

    def path(series, colour, stroke_width, faint=False):
        pts = points(series)
        if len(pts) < 2:
            return ""
        d = "M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        opacity = " stroke-opacity=.3" if faint else ""
        return f"<path d='{d}' fill=none stroke='{colour}' stroke-width={stroke_width}{opacity} stroke-linejoin=round stroke-linecap=round />"
    out.append(gap(average_now, average_prev, x, y, invert))
    out.append(path(prev, "var(--prev)", 1, faint=True))
    out.append(path(now, "var(--now)", 1, faint=True))
    out.append(path(average_prev, "var(--prev)", 1.8))
    out.append(path(average_now, "var(--now)", 3.4))
    ends = [[y(last[1]), text, weight, last[0]] for series, text, weight in ((average_prev, "before", 400), (average_now, "now", 700))
            if (last := next(((index, series[index]) for index in range(min(count, len(series)) - 1, -1, -1) if series[index] is not None), None))]
    ends.sort(key=lambda end: end[0])
    if len(ends) == 2 and ends[1][0] - ends[0][0] < 17:
        middle = (ends[0][0] + ends[1][0]) / 2
        ends[0][0], ends[1][0] = middle - 8.5, middle + 8.5
    out += [f"<text x={x(index) + 8:.1f} y={min(end_y, plot_bottom - 4) + 5:.1f} style='font-weight:{weight}'>{text}</text>" for end_y, text, weight, index in ends]
    for series, colour in ((prev, "var(--prev)"), (now, "var(--now)")):
        for index, value in enumerate(series[:count]):
            if value is not None and (value > high or value < low):
                above = value > high
                edge_y = top + 5 if above != invert else plot_bottom - 5
                out.append(f"<circle class=outlier cx={x(index):.1f} cy={edge_y:.1f} r=4.5 fill='var(--panel)' stroke='{colour}' stroke-width=1.6 "
                           f"data-tip='{esc(f'{fmt(value)}, outside the scale')}' />")
    every = max(1, count // 7)
    for index in range(0, count, every):
        out.append(f"<text x={x(index):.1f} y={height - 6} text-anchor=middle>{day_label(days_now[index])}</text>")
    out.append(f"<line class=cross x1=0 x2=0 y1={top} y2={plot_bottom} stroke='var(--ink2)' style='display:none' /></svg>")
    return "".join(out)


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
    findings = json.load(open(findings_path)) if os.path.exists(findings_path) else None
    manifest, daily = runs["daily_both"][0]
    window = manifest.get("windows", [{}])[0]
    by_period = {period: sorted((row for row in daily if row["period"] == period), key=lambda row: row["day"]) for period in ("now", "prev")}
    days = {period: [row["day"][:10] for row in by_period[period]] for period in by_period}
    series = _series(by_period)
    chart, calendar = _aligned(series, days, window)

    bands = []
    if cfg:
        from .reports import all_events
        bands = [(str(start), str(end) if end else None, label) for start, end, label in all_events(cfg) if label.startswith("google")]

    panels = [tile(key, label, value_format, change_format, lower, series, days, key == "clicks", chart)
              for key, label, value_format, change_format, lower in METRICS]
    heroes = []
    for key, label, value_format, _change, lower in METRICS:
        badge = value_format.format(_headline(series, "now", key) or 0)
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
    clicks_now = _headline(series, "now", "clicks") or 0
    if "contribution" in runs:
        panels.append("<section class='panel w6'><h2>What drove the change<span class=badge>clicks per day by segment</span></h2>"
                      + diverging_table(runs["contribution"][0][1], "segment", "clicks_per_day_prev", "clicks_per_day_now", "clicks_change_per_day",
                                        "per day", floor=max(0.5, clicks_now * 0.02)) + "</section>")
    if "ctr_drivers" in runs:
        part_rows = runs["ctr_drivers"][0][1]
        parts = [{"part": label, "pts": sum(num(row.get(column)) or 0 for row in part_rows) * 100} for label, column in
                 (("position mix: ranking", "from_position_mix"), ("same position: presentation", "from_same_position_ctr"),
                  ("anonymised queries", "from_anonymised"))]
        panels.append("<section class='panel w6'><h2>Ranking or presentation<span class=badge>what moved CTR</span></h2>"
                      + diverging_table(parts, "part", "none", "none", "pts", "in pts of CTR", decimals=3) + "</section>")
    if movers:
        chosen = next(((m, r) for m, r in movers if "excluded days" in m.get("label", "")), movers[0])
        note = ", outlier days left out" if "excluded days" in chosen[0].get("label", "") else ""
        if "movers" not in runs:
            note += ", inside the segment that changed most"
        floor = max(1.0, (_headline(series, "now", "impressions") or 0) * 0.0005)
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
    open(out, "w").write(page)
    return out


def serve(build, host="127.0.0.1", port=8765, max_age_minutes=60, min_refresh_minutes=0, ready=None):
    """Serve the dashboard on this machine only. GET / rebuilds the page from the data when the last build is older
    than max_age_minutes. The refresh button (a same-origin POST) rebuilds it now, at most once every
    min_refresh_minutes. On BigQuery every rebuild runs billed queries, so both limits stop an open tab, or another web
    page, from running up a bill. Only requests addressed to 127.0.0.1 or localhost are answered, so a page on another
    site cannot read the data through DNS rebinding. `build` returns the path of a new dashboard.html."""
    import http.server
    import threading
    import time
    import traceback
    state = {"page": None, "built": 0.0, "tried": None, "error": None}
    lock = threading.Lock()
    headers = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
               "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
               "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                          "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"}

    def rebuild():
        state["tried"] = time.time()
        try:
            path = build()
            state["page"], state["built"], state["error"] = open(path, encoding="utf-8").read(), time.time(), None
        except (Exception, SystemExit) as error:   # any failure is shown on the page, never a blank reply
            state["error"] = str(error) or type(error).__name__
            traceback.print_exc()

    def current(force=False):
        """The page text, the last error and the build time, read under the lock so no request sees a half-made build."""
        with lock:
            now = time.time()
            since = None if state["tried"] is None else now - state["tried"]
            if force:
                if since is None or since >= min_refresh_minutes * 60:
                    rebuild()
            elif since is None or since > max(max_age_minutes * 60, 30):   # at most every 30 seconds, whatever asks
                rebuild()
            return state["page"], state["error"], state["built"]

    class Handler(http.server.BaseHTTPRequestHandler):
        def _names(self):
            port_now = self.server.server_address[1]
            return (f"127.0.0.1:{port_now}", f"localhost:{port_now}")

        def _send(self, status, body, extra=None):
            self.send_response(status)
            for name, value in {**headers, **(extra or {})}.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host", "") not in self._names():
                return self._send(421, b"Open the dashboard at http://127.0.0.1:<port>/")
            if self.path.split("?")[0] not in ("/", "/index.html"):
                return self._send(404, b"Not found")
            page, error, built = current()
            button = (f"built {time.strftime('%H:%M', time.localtime(built))}, refresh" if page else "try again")
            refresh = ("<form method=post action='/refresh' style='position:fixed;right:14px;bottom:12px;margin:0'>"
                       f"<button class=theme type=submit>{button}</button></form>")
            notice = (f"<p class=chip style='margin:0 0 10px;font-weight:700'>The latest rebuild failed: {esc(error)}"
                      + (". This page is the last build that worked." if page else "") + "</p>") if error else ""
            if page is None:
                page = (f"<!doctype html><meta charset=utf-8><title>Dashboard</title><style>{CSS}</style><body><main>{notice}"
                        "<p>The dashboard has not been built.</p></main></body>")
            else:
                page = page.replace("<div class=grid>", notice + "<div class=grid>", 1)
            self._send(200, page.replace("</main>", refresh + "</main>", 1).encode())

        def do_POST(self):
            # A refresh comes only from this page: never from another site's page or through a rebinding name.
            origin = self.headers.get("Origin")
            same_origin = origin is None or origin in (f"http://{name}" for name in self._names())
            same_site = self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none")
            if self.headers.get("Host", "") not in self._names() or not (same_origin and same_site) or self.path != "/refresh":
                return self._send(403, b"Forbidden")
            current(force=True)
            self._send(303, b"", {"Location": "/"})

        def send_error(self, code, message=None, explain=None):
            # The standard library's error replies (400, 501 for HEAD, PUT, OPTIONS) get the same headers as every page.
            self.close_connection = True
            self._send(code, f"{code} {message or ''}".encode())

        def log_message(self, *args):
            pass

    try:
        server = http.server.ThreadingHTTPServer((host, port), Handler)
    except OSError as problem:
        if problem.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(f"port {port} is in use, perhaps by another dashboard. Stop that one or add --port 0 to use a free port")
    if ready:
        ready(server)
    every = "every time the page is opened" if not max_age_minutes else f"when the last build is more than {max_age_minutes:g} minutes old"
    print(f"dashboard at http://{host}:{server.server_address[1]}/  (rebuilt {every}; Ctrl+C stops it, or end the process)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
