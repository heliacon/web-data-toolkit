"""Small charts for the report pages, drawn from the rows of the example, and the sequence diagrams in the docs.

They use the colours and the frame that site/style.css gives the toolkit's own charts."""
import datetime as dt
import html
import re

from toolkit.charts import diverging, esc, gap, name_room, nice_ceiling

WIDTH = 900


def path_of(name):
    return re.sub(r"^https?://[^/]+", "", str(name))


def bars(points, label, note=lambda row: ""):
    """Horizontal bars from zero for [(name, value, row)], each with its value and a note."""
    left = name_room([name for name, _v, _r in points]) + 4
    room, top = WIDTH - left - 210, max(v for _n, v, _r in points) or 1
    out = f'<svg viewBox="0 0 {WIDTH} {len(points) * 28 + 8}" width="100%" role="img" aria-label="{esc(label)}">'
    for i, (name, value, row) in enumerate(points):
        y, width = 6 + i * 28, max(room * value / top, 1)
        extra = f", {note(row)}" if note(row) else ""
        out += (f'<text x="{left - 10:.0f}" y="{y + 15}" text-anchor="end">{esc(name)}</text>'
                f'<rect x="{left:.0f}" y="{y}" width="{width:.1f}" height="18" fill="var(--up)"/>'
                f'<text x="{left + width + 8:.1f}" y="{y + 15}">{value:,}{esc(extra)}</text>')
    return out + "</svg>"


def lines(series, ticks, label, shade=False):
    """Lines over one zero-based axis. shade fills the gap between the first (before) and the second (now). series: [(name, values, colour, width, dash)], ticks: [(index, text)]."""
    height, left, right, top, bottom = 250, 62, 16, 12, 30
    count = max(len(values) for _n, values, *_ in series)
    high = nice_ceiling(max(max(values) for _n, values, *_ in series) * 1.04)
    x = lambda i: left + (WIDTH - left - right) * i / (count - 1)
    y = lambda v: top + (height - top - bottom) * (1 - v / high)
    out = f'<svg viewBox="0 0 {WIDTH} {height}" width="100%" role="img" aria-label="{esc(label)}">'
    for n in range(5):
        value = high * n / 4
        out += (f'<line x1="{left}" x2="{WIDTH - right}" y1="{y(value):.1f}" y2="{y(value):.1f}" stroke="var(--grid)"/>'
                f'<text x="{left - 8}" y="{y(value) + 4:.1f}" text-anchor="end">{value:,.10g}</text>')
    for i, text in ticks:
        anchor = "start" if i == 0 else "end" if i == count - 1 else "middle"
        out += f'<text x="{x(i):.1f}" y="{height - 8}" text-anchor="{anchor}">{esc(text)}</text>'
    if shade:
        out += gap(series[1][1], series[0][1], x, y)
    for _name, values, colour, width, dash in series:
        points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(values))
        out += f'<polyline points="{points}" fill="none" stroke="{colour}" stroke-width="{width}"' + (f' stroke-dasharray="{dash}"' if dash else "") + "/>"
    named = [s for s in series if s[0]]
    legend = "".join(f'<span class="sw" style="background:{colour}"></span>{esc(name)}' for name, _v, colour, *_ in named) if len(named) > 1 else ""
    if shade:
        legend += '<span class="sw" style="background:var(--down)"></span>fewer than before<span class="sw" style="background:var(--gained)"></span>more'
    return (f'<div class="legend">{legend}</div>' if legend else "") + out + "</svg>"


def _days(day):
    return dt.date.fromisoformat(day)


def trend(name, rows):
    clicks = [r["clicks"] for r in rows]
    if "footprint" in name:
        months = [r["year_month"] for r in rows]
        return lines([("queries", [r["queries"] for r in rows], "var(--up)", 2.5, ""), ("pages", [r["pages"] for r in rows], "var(--muted)", 2.5, "7 4")],
                     [(i, m) for i, m in enumerate(months) if m.endswith(("-01", "-07"))], "Different queries and pages by month"), \
            "The number of different queries and pages that got impressions, by month."
    if "daily" in name:
        ticks = [(i, f"{_days(r['data_date']):%b %Y}") for i, r in enumerate(rows) if r["data_date"][5:] in ("01-01", "07-01")]
        return lines([("each day", clicks, "var(--before)", 1, ""), ("average of 7 days", [r["clicks_7day_avg"] for r in rows], "var(--up)", 2.5, "")], ticks,
                     "Clicks by day with an average of 7 days"), "Clicks by day, with the average of the last 7 days that have data to take out the weekly pattern."
    if "weekly" in name:
        full = rows[:-1]                                        # the example ends on a Wednesday
        ticks = [(i, f"{_days(r['week_start']):%b %Y}") for i, r in enumerate(full) if i % 26 == 0]
        return lines([("", clicks[:-1], "var(--up)", 2.5, "")], ticks, "Clicks by week"), \
            f"Clicks by week. The last one only has {(dt.date(2026, 9, 30) - _days(rows[-1]['week_start'])).days + 1} days of data so it's not on the chart."
    if "monthly" in name:
        return lines([("", clicks, "var(--up)", 2.5, "")], [(i, r["year_month"]) for i, r in enumerate(rows) if r["year_month"].endswith(("-01", "-07"))],
                     "Clicks by month"), "Total clicks by month, so the ones with 31 days have a small head start."
    return bars([(r["year"], r["clicks"], r) for r in rows], "Clicks by year"), "Clicks by year, although 2026 only goes up to 30 September."


def compare(name, rows, daily):
    """The days behind the two totals. daily(start, end) gives the clicks of each day, periods come from the SQL."""
    now, before = daily
    if (sum(now), sum(before)) != (rows[0]["clicks_now"], rows[0]["clicks_prev"]):
        raise SystemExit(f"{name}: the chart adds up to {sum(now)} and {sum(before)} clicks, the table says {rows[0]['clicks_now']} and {rows[0]['clicks_prev']}")
    unit = "day"
    if len(now) > 60:
        now, before = ([sum(v[i:i + 7]) for i in range(0, len(v) // 7 * 7, 7)] for v in (now, before))
        unit = "week"
    ends = [(0, f"{unit} 1"), (len(now) - 1, f"{unit} {len(now)}")]
    return lines([("before", before, "var(--prev)", 2, ""), ("now", now, "var(--now)", 3, "")], ends, f"Clicks by {unit} in the two periods", shade=True), \
        f"The clicks behind the two totals, by {unit}."


def report(name, rows, daily=None):
    """(chart, caption) for the rows a report gives, or None when the table says it all."""
    if "compare" in name:
        return compare(name, rows, daily)
    if "trend" in name:
        return trend(name, rows)
    key = next((k for k in ("bucket", "search_type", "device", "country", "url", "query") if k in rows[0]), None)
    if key is None or len(rows) < 3:
        return None
    if "movers" in name:
        moved = [{"name": path_of(r[key]), "change": r["clicks_change"]} for r in rows]
        return diverging(moved, "name", "change", "clicks", 8), "Clicks gained and lost against the period before, largest change first."
    if "new_lost" in name:
        moved = [{"name": path_of(r[key]), "change": r["clicks_now"] - r["clicks_prev"]} for r in rows]
        return diverging(moved, "name", "change", "clicks", 8), "New ones are on the right and lost ones on the left, by clicks."
    both = "url" in rows[0] and "query" in rows[0]
    label = lambda r: f"{r['query']}  {path_of(r['url'])}" if both else {"gbr": "United Kingdom", "irl": "Ireland", "usa": "United States"}.get(r[key], path_of(r[key])) if key == "country" else path_of(r[key])
    if "discover" in name:
        return bars([(label(r), r["clicks"], r) for r in rows[:8]], "Discover clicks by page"), "Clicks from Discover by page."
    position = lambda r: f"position {r['avg_position']:.1f}"
    if "bucket" in rows[0]:
        return bars([(r["bucket"][3:-1], r["queries"], r) for r in rows], "Queries by average position", lambda r: f"{r['clicks']:,} clicks"), \
            "The number of queries at each average position and the clicks they bring."
    if "ctr_opportunities" in name:
        return bars([(label(r), r["impressions"], r) for r in rows[:8]], "Impressions by query", lambda r: f"{r['ctr']:.1%} CTR"), \
            "Impressions by query, with the click rate beside each one."
    if "striking" in name or "shared" in name:
        return bars([(label(r), r["impressions"], r) for r in rows[:8]], "Impressions with average position", position), \
            "Impressions, with the average position beside each one."
    return bars([(label(r), r["clicks"], r) for r in rows[:8]], "Clicks", lambda r: f"{r['ctr']:.1%} CTR"), "Clicks, with the click rate beside each one."


# ---- sequence diagrams

ARROW = re.compile(r"\s*(\w+)(--?>>)(\w+): (.+)")


def sequence(source):
    """A Mermaid sequenceDiagram (participants, solid and dashed arrows, notes) as SVG, so GitHub and the site share one source."""
    actors, steps = [], []
    for line in source.strip().splitlines()[1:]:
        if m := re.match(r"\s*participant (\w+) as (.+)", line):
            actors.append((m[1], m[2].split("<br/>")))
        elif m := ARROW.match(line):
            steps.append((m[1], m[3], m[4], m[2] == "-->>"))
        elif m := re.match(r"\s*Note over (\w+)(?:,(\w+))?: (.+)", line):
            steps.append((m[1], m[2] or m[1], m[3], None))
        elif line.strip():
            raise SystemExit(f"a sequence diagram has a line this does not draw: {line}")
    gap = WIDTH / len(actors)
    at = {name: gap * (i + .5) for i, (name, _l) in enumerate(actors)}
    head, row = 52, 50
    height = head + 22 + row * len(steps)
    names = {name: " ".join(label) for name, label in actors}
    said = ". ".join(f"{names[a]}: {t}" if d is None else f"{names[a]} to {names[b]}: {t}" for a, b, t, d in steps)
    out = f'<svg viewBox="0 0 {WIDTH} {height}" width="100%" role="img" aria-label="{esc(said)}">'
    for name, label in actors:
        x = at[name]
        out += f'<line x1="{x:.0f}" x2="{x:.0f}" y1="{head}" y2="{height}" stroke="var(--axis)" stroke-dasharray="3 4"/>'
        out += f'<rect class="actor" x="{x - gap / 2 + 8:.0f}" y="1" width="{gap - 16:.0f}" height="{head - 1}"/>'
        for n, text in enumerate(label):
            y = head / 2 + 5 + (n - (len(label) - 1) / 2) * 17
            out += f'<text class="{"who" if n == 0 else "what"}" x="{x:.0f}" y="{y:.0f}" text-anchor="middle">{esc(text)}</text>'
    for i, (a, b, text, dashed) in enumerate(steps):
        y, x1, x2 = head + 40 + i * row, at[a], at[b]
        if dashed is None:
            low, high = min(x1, x2) - gap / 2 + 20, max(x1, x2) + gap / 2 - 20
            out += (f'<rect class="aside" x="{low:.0f}" y="{y - 24}" width="{high - low:.0f}" height="32"/>'
                    f'<text x="{(low + high) / 2:.0f}" y="{y - 4}" text-anchor="middle">{esc(text)}</text>')
            continue
        side = 1 if x2 > x1 else -1
        tip = x2 - side
        out += (f'<text class="says" x="{(x1 + x2) / 2:.0f}" y="{y - 8}" text-anchor="middle">{esc(text)}</text>'
                f'<line class="arrow" x1="{x1:.0f}" x2="{tip - 8 * side:.0f}" y1="{y}" y2="{y}"' + (' stroke-dasharray="6 4"' if dashed else "") + "/>"
                f'<path class="tip" d="M{tip:.0f},{y}l{-10 * side},-5v10z"/>')
    return f'<figure class="chart sequence">{out}</svg></figure>'


def draw_sequences(text):
    return re.sub(r'<pre><code class="language-mermaid">(.*?)</code></pre>', lambda m: sequence(html.unescape(m[1])), text, flags=re.S)
