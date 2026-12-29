"""Every chart as SVG text. The dashboard, the HTML report and the website draw with these and nothing here reads a file."""
import datetime as dt
import html
import json
import math

from .measures import daily_series, num, splits

FALL = "background:var(--down);box-shadow:inset 0 0 0 1px var(--edge)"
RISE = "background:var(--up)"
LINES = [("var(--now)", 3.2, ""), ("var(--prev)", 2, ""), ("var(--prev)", 1.8, " stroke-dasharray='7 4'"), ("var(--neutral)", 1.8, " stroke-dasharray='2 4'")]


def esc(value):
    return html.escape("" if value is None else str(value))


def nice_ceiling(value):
    """The next round number at or above the value, for the top of an axis with four steps."""
    if value <= 0:
        return 1
    power = 10 ** math.floor(math.log10(value))
    for factor in (1, 1.2, 1.6, 2, 2.4, 3, 4, 5, 6, 8, 10):      # a quarter of each is a round number too
        if factor * power >= value:
            return factor * power
    return 10 * power


def day_label(iso):
    """2026-11-03 as 3 Nov."""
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


def sparkline(now, prev, invert=False):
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


def note_marks(notes, days, x, top, bottom):
    """Your own notes, such as a release, as numbered marks along the bottom of a chart. days are the days or the first days of the weeks."""
    out = []
    for number, (day, text) in enumerate(notes, 1):
        index = max((place for place, start in enumerate(days) if start <= day), default=None)
        if index is not None:
            out.append(f"<g class=note data-tip='{esc(f'{day}: {text}')}'><line x1={x(index):.1f} x2={x(index):.1f} y1={top} y2={bottom} stroke='var(--neutral)' stroke-dasharray='1 3' />"
                       f"<circle cx={x(index):.1f} cy={bottom - 9} r=9 fill='var(--panel)' stroke='var(--neutral)' /><text x={x(index):.1f} y={bottom - 4} text-anchor=middle>{number}</text></g>")
    return "".join(out)


def history(rows, key, label, bands=(), notes=(), invert=False, height=260):
    """One number by week for as long as there is data. A week with nothing has no point, because a position of nothing isn't a position."""
    value = {"position": lambda row: num(row["position"]), "ctr": lambda row: None if num(row["ctr"]) is None else num(row["ctr"]) * 100,
             "impressions": lambda row: num(row["impressions"]) / num(row["days"])}.get(key, lambda row: num(row["clicks_per_day"]))
    days, values = [row["week_start"][:10] for row in rows], [value(row) for row in rows]
    known = [one for one in values if one is not None]
    if len(known) < 3:
        return ""
    width, left, right, top, bottom, decimals = 1000, 62, 20, 30, height - 28, 1 if key == "position" else 2 if key == "ctr" else 0 if max(known) >= 100 else 1 if max(known) >= 10 else 2
    low, high = 0, nice_ceiling(max(known))
    if invert:                                              # whole positions on the axis
        low = max(1, math.floor(min(known)))
        high = low + 4 * max(1, math.ceil((max(known) - low) / 4))
    # By date and not by row, so weeks without data stay open.
    weeks = [(dt.date.fromisoformat(day) - dt.date.fromisoformat(days[0])).days / 7 for day in days]
    x = lambda index: left + (width - left - right) * weeks[index] / max(1, weeks[-1])
    share = lambda one: (one - low) / ((high - low) or 1)
    y = lambda one: top + (bottom - top) * (share(one) if invert else 1 - share(one))
    out = [f"<svg viewBox='0 0 {width} {height}' role=img aria-label='{esc(label)} by week from {days[0]} to {days[-1]}'>"]
    for tick in range(5):
        at = low + (high - low) * tick / 4
        out.append(f"<line x1={left} x2={width - right} y1={y(at):.1f} y2={y(at):.1f} stroke='var(--grid)' /><text x={left - 8} y={y(at) + 4:.1f} text-anchor=end>{at:,.10g}</text>")
    for start, end, name in bands:
        inside = [index for index, day in enumerate(days) if day <= (end or "9999") and (dt.date.fromisoformat(day) + dt.timedelta(days=6)).isoformat() >= start]
        if inside:
            out.append(f"<rect class=update x={x(inside[0]) - 3:.1f} y={top - 14} width={x(inside[-1]) - x(inside[0]) + 6:.1f} height=6 fill='var(--neutral)' data-tip='{esc(name + ': ' + start + ' to ' + (end or 'ongoing'))}' />")
    path, pen = "", "M"
    for index, one in enumerate(values):
        if index and weeks[index] - weeks[index - 1] > 1:
            pen = "M"
        path, pen = (path, "M") if one is None else (path + f"{pen}{x(index):.1f},{y(one):.1f} ", "L")
    out.append(f"<path d='{path}' fill=none stroke='var(--now)' stroke-width=2.6 stroke-linejoin=round />")
    out += [f"<circle cx={x(index):.1f} cy={y(one):.1f} r=7 fill=transparent data-tip='{esc(f'week of {days[index]}: {one:,.{decimals}f}')}' />" for index, one in enumerate(values) if one is not None]
    out += [f"<text x={x(index):.1f} y={height - 6} text-anchor=middle>{day_label(days[index])}</text>" for index in range(0, len(days), max(1, len(days) // 7))]
    return "".join(out) + note_marks(notes, days, x, top, bottom) + "</svg>"


def time_chart(key, label, days_now, days_prev, chart, bands, invert=False, height=440, notes=()):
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
        high = nice_ceiling(max(values[int(0.95 * (len(values) - 1))] * 1.05, max(averages)))
    else:
        low = 0
        high = nice_ceiling(max(values[int(0.95 * (len(values) - 1))] * 1.15, max(averages) * 1.02))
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
    out.append(note_marks([note for note in notes if days_now[0] <= note[0] <= days_now[-1]], days_now, x, top, plot_bottom))
    out.append(f"<line class=cross x1=0 x2=0 y1={top} y2={plot_bottom} stroke='var(--ink2)' style='display:none' /></svg>")
    return "".join(out)


def daily(rows, bands=(), window=None):
    """Clicks per day, the current period over the comparison period day for day, with Google update bands; then a
    strip of every day in each period with its median, so a few days or one outlier stay visible."""
    if sum(row.get("period") == "now" for row in rows) < 2 or sum(row.get("period") == "prev" for row in rows) < 2:
        return ""
    chart, calendar = daily_series(rows, window)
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
    typical = values[int(0.95 * (len(values) - 1))]
    highest = nice_ceiling(max(typical * 1.15, 1))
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


def _name(text, longest=42):
    """A label that fits: a page without its host, cut at the front because the end of a path says more."""
    text = str(text)
    if "://" in text:
        rest = text.split("://", 1)[1]
        text = "/" + rest.split("/", 1)[1] if "/" in rest else "/"
    return text if len(text) <= longest else "…" + text[-(longest - 1):]


def name_room(names):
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
    left = name_room([_name(row.get("key", "")) for row in items])
    height = row_height * len(items) + 30
    highest = nice_ceiling(max(max(num(row["clicks_per_day_prev"]) or 0, num(row["clicks_per_day_now"]) or 0) for row in items) * 1.05 or 1)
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
    left, right = name_room([_name(step[0]) for step in steps]), 80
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
    width, height, left, bottom, top = 900, 260, 56, 36, 16
    highest = nice_ceiling(max(value for _week, value, _events in points) * 1.02 or 1)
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


def tiles(rows, barred=()):
    """Headline per day from the site table: the value now, the comparison value and the signed change. A number in barred
    can't be compared because of a known fault in the data, so its tile has no change. The change has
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
        if metric.replace("_per_day", "") in barred:
            out.append(f"<div class=tile><div class=tl>{label}</div><div class=tv>{fmt.format(now)}</div><div class=src>not compared, because of a known fault in Google's data</div></div>")
            continue
        out.append(f"<div class=tile><div class=tl>{label}</div><div class=tv>{fmt.format(now)}</div>"
                   f"<div class=src>{change} against {fmt.format(prev) if prev is not None else 'no data'}{note}</div></div>")
    return "<div class=tiles>" + "".join(out) + "</div>"


def diverging(rows, key, value="clicks_change_per_day", unit="clicks/day", top=15, changes=True):
    """Horizontal bars from zero, largest change first. A rise is black to the right, a fall is yellow to the left. Signed
    labels. With changes=False the values are amounts and not changes, so the legend has no up and down."""
    points = [(str(row[key]), num(row.get(value))) for row in rows if num(row.get(value)) is not None]
    points = sorted(points, key=lambda point: abs(point[1]), reverse=True)[:top]
    if len(points) < 3:   # one or two bars say less than the table
        return ""
    width, label_room, row_height = 900, 74, 28
    left = name_room([_name(name) for name, _change in points])
    height = row_height * len(points) + 10
    largest = max(abs(change) for _name, change in points) or 1
    has_fall = any(change < 0 for _name, change in points)
    has_rise = any(change >= 0 for _name, change in points)
    # The value labels get label_room on each side of the bars, clear of the names.
    room = (width - left - 2 * label_room)
    zero_x = left + label_room + (room / 2 if has_fall and has_rise else room if has_fall else 0)
    scale = (room / 2 if has_fall and has_rise else room) / largest
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='{esc('Change in ' + unit if changes else unit)} by {esc(key)}, largest first'>",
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
    if not changes:
        return f"<div class=legend><span>{esc(unit)}{esc(more)}</span></div>" + "".join(out)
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
        width, row_height, left, right = 390, 34, min(name_room([_name(item[0], 18) for item in items]), 150), 90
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
    width, height, left, top, bottom = 900, 270, 56, 24, 28
    highest = nice_ceiling(max(max(before, now) for _month, before, now in items) or 1)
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
    points = {column: [(num(row.get(along)), num(row.get(column))) for row in rows if num(row.get(column)) is not None] for column, _label, _scale in series}
    points = {column: [(step, value * scale) for step, value in points[column]] for column, _label, scale in series}
    everything = [point for found in points.values() for point in found]
    if len(points[series[0][0]]) < 3:
        return ""
    width, height, left, right, bottom, top = 900, 290, 56, 200, 46, 16
    bars = [(num(row.get(along)), num(row.get(spread[0])) * spread[2], num(row.get(spread[1])) * spread[2]) for row in rows
            if num(row.get(spread[0])) is not None and num(row.get(spread[1])) is not None] if spread else []
    most = max([value for _step, value in everything] + [high for _step, _low, high in bars])
    highest = nice_ceiling(most * 1.02 or 1)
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


def shares(rows, series, what):
    """Weekly shares as lines on one percentage axis. series is [(column, label)], the main one first. A week with a
    Google logging error is shaded. The line breaks where a week has no share, so a gap never reads as zero."""
    values = [num(row.get(column)) for row in rows for column, _label in series]
    values = [value for value in values if value is not None]
    if len(rows) < 2 or not values:
        return ""
    width, height, left, right, bottom, top = 900, 270, 56, 150, 30, 16
    highest = nice_ceiling(max(values) * 1.02 or 1)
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


def places(rows, top=12):
    """The average position of each search week by week, one panel each with the best place at the top. The line breaks where a week has none."""
    out = []
    for row in rows[:top]:
        values = [None if value == "-" else float(value) for value in str(row.get("by_week") or "").split()]
        known = [value for value in values if value is not None]
        if len(known) < 2:
            continue
        width, height, best, worst = 420, 120, min(known), max(max(known), min(known) + 1)
        x = lambda index: 34 + (width - 44) * index / (len(values) - 1)
        y = lambda value: 14 + (height - 40) * (value - best) / (worst - best)
        path = " ".join(f"{'L' if index and values[index - 1] is not None else 'M'}{x(index):.1f},{y(value):.1f}" for index, value in enumerate(values) if value is not None)
        out.append(f"<figure style='display:inline-block;margin:0 12px 12px 0'><svg viewBox='0 0 {width} {height}' width='{width}' role='img' aria-label='Average position by week, {esc(row['query'])}'>"
                   + "".join(f"<line x1=34 x2={width - 10} y1={y(value):.1f} y2={y(value):.1f} stroke='var(--grid)' /><text x=28 y={y(value) + 4:.1f} text-anchor=end>{value:.1f}</text>" for value in (best, worst))
                   + f"<path d='{path}' fill=none stroke='var(--now)' stroke-width=2 stroke-linejoin=round />"
                   + "".join(f"<circle cx={x(index):.1f} cy={y(value):.1f} r=2.5 fill='var(--now)' data-tip='{esc(f'week {index + 1} of {len(values)}: {value:.1f}')}' />" for index, value in enumerate(values) if value is not None)
                   + f"<text x=34 y={height - 4}>first week</text><text x={width - 10} y={height - 4} text-anchor=end>week {len(values)}</text></svg><figcaption class=src>{esc(_name(str(row['query'])))}</figcaption></figure>")
    more = f" The first {top} of {len(rows)}, and all of them are in the table." if len(rows) > top else ""
    return f"<div class=legend>average position by week, with the best at the top. Each panel has its own scale.{esc(more)}</div>" + "".join(out) if out else ""


def ranges(rows):
    """The extra clicks of each scenario as a bar from its low to its high figure. The bars aren't stacked, because they can't be added up."""
    rows = [row for row in rows if row.get("level") == "all" and num(row.get("extra_high"))]
    if not rows:
        return ""
    width, left, right, step = 900, 210, 150, 46
    highest = nice_ceiling(max(num(row["extra_high"]) for row in rows) * 1.02)
    height, x = step * len(rows) + 34, lambda value: left + (width - left - right) * value / highest
    out = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='Extra clicks in each scenario, low to high'>"]
    for gridline in range(5):
        value = highest * gridline / 4
        out.append(f"<line x1={x(value):.1f} x2={x(value):.1f} y1=4 y2={height - 26} stroke='var(--grid)' /><text x={x(value):.1f} y={height - 8} text-anchor=middle>{value:,.10g}</text>")
    for index, row in enumerate(rows):
        low, high, y = num(row["extra_low"]) or 0, num(row["extra_high"]), 12 + step * index
        said = f"{low:,.0f} to {high:,.0f}"
        out.append(f"<text x={left - 10} y={y + 16} text-anchor=end>{esc(row['scenario'])}</text><rect x={x(low):.1f} y={y} width={max(x(high) - x(low), 3):.1f} height=22 fill='var(--now)' data-tip='{esc(said)} extra clicks' />"
                   f"<text x={x(high) + 8:.1f} y={y + 16} style='font-weight:700'>{said}</text>")
    return "<div class=legend>extra clicks in the period, from the low figure to the high one. Don't add them up, because one query can be in more than one</div>" + "".join(out) + "</svg>"


# the states come from impressions and the chart shows clicks, so the label names what was counted
LIFECYCLE = {"growing": "more impressions", "shrinking": "fewer impressions", "flat": "same impressions"}


def chart_for(report, rows, bands=(), window=None, barred=()):
    """The chart of a report and its rows in the order the chart uses. barred is the numbers that can't be compared. The chart is empty when the report has none."""
    chart = ""
    if report == "contribution":
        chart = waterfall(rows, "segment")
    elif report == "query_classes":
        chart = waterfall(rows, "query_class")
    elif report == "weekly":
        chart = trend(rows)
    elif report == "overview":
        chart = tiles(rows, barred)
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
                      (("position mix", "from_position_mix"), ("same position (presentation)", "from_same_position_ctr"),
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
    elif report == "near_page_one":
        chart = diverging([dict(row, extra=num(row.get("extra_clicks"))) for row in rows], "query", "extra", "extra clicks around position 8 with the same impressions", changes=False)
    elif report == "fading_pages":
        chart = diverging([dict(row, change=-(num(row.get("lost_per_day")) or 0)) for row in rows], "page", "change", "clicks per day since the best 12 weeks")
    elif report == "query_cohorts":
        words = {"different": "new and lost", "shown": "kept, shown more or less", "mix": "kept, other devices or countries", "moved": "kept, changed places", "same_place": "kept, click rate at the same place", "not_named": "not named by Google"}
        chart = diverging([{"part": words[name], "v": round(parts["clicks"], 2)} for name, parts in splits(rows).items() if round(parts["clicks"], 2)], "part", "v")
    elif report == "moved_weeks":
        groups = [name for name in dict.fromkeys(row["group"] for row in rows)]
        drawn = [name for name in groups if name in (groups[0], groups[-1])] if len(groups) < 4 else [groups[0], groups[1], groups[-1]]
        weeks = {}
        for row in rows:
            weeks.setdefault(row["week_start"], {"week_start": row["week_start"]})[row["group"]] = row["pct_of_before"]
        chart = shares(list(weeks.values()), [(name, name) for name in drawn], "clicks a day against the days before the move")
    elif report == "moved_pages":
        chart = diverging([dict(row, change=round(num(row["clicks_per_day_now"]) - num(row["clicks_per_day_before"]), 2)) for row in rows if row["level"] == "page"], "key", "change")
    elif report == "update_recovery":
        first = next((row["window"] for row in rows if row["state"] != "no clear fall"), "")
        chart = diverging([row for row in rows if row["window"] == first], "segment", "latest_pct", f"% against the days before the {first}")
    elif report == "rising_topics":
        chart = diverging(rows, "topic", "change_pct", "% more impressions in the last 4 weeks than in the first 4")
    elif report == "where_it_changed":
        chart = diverging([row for row in rows if row["level"] == "country and device"], "value")
    elif report == "page_value":
        chart = diverging([row for row in rows if row["level"] == "page"], "page", "return", "return after costs", changes=False)
    elif report == "ai_visits":
        chart = diverging([row for row in rows if row["what"] == "visits"], "assistant", "visits", "visits", changes=False)
    elif report == "ai_groups":
        chart = diverging(rows, "group", "ai_impression_share_pct", "% of impressions from AI", changes=False)
    elif report == "audit_pages":
        chart = diverging([{"group": name, "pages": sum(row["group"] == name for row in rows)} for name in dict.fromkeys(row["group"] for row in rows)], "group", "pages", "pages in each group", changes=False)
    elif report == "content_gaps":
        chart = diverging([dict(row, change=round(num(row["impressions_per_day_now"]) - num(row["impressions_per_day_prev"]), 1)) for row in rows], "topic", "change", "impressions per day against the period before")
    elif report == "traffic_scenarios":
        chart = ranges(rows)
    elif report == "ranking_bands":
        chart = shares(rows, [("same_top_10_pct", "same, top 10"), ("searches_top_10_pct", "all, top 10"), ("same_top_3_pct", "same, top 3"), ("searches_top_3_pct", "all, top 3")], "share of the searches in the top 3 and top 10")
    elif report == "ranking_changes":
        chart = diverging([dict(row, places=round((num(row.get("position_prev")) or 0) - (num(row.get("position_now")) or 0), 1)) for row in rows], "query", "places", "places gained")
    elif report == "query_ranking":
        chart = places(rows)
    elif report == "ai_share_movers":
        level = "page" if any(row.get("level") == "page" for row in rows) else "country"
        chart = diverging([row for row in rows if row.get("level") == level], "key", "ai_impression_share_change_points", "percentage points of AI share")
    return chart, rows
