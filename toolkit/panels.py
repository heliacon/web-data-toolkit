"""The parts the dashboard's pages are made of: tiles, tables and the buttons that open a page or a search."""
import re

from .charts import esc, sparkline
from .measures import headline, num, same_weekdays

NOTHING = "<p class=sub>Nothing to list for these dates.</p>"
VERDICTS = {
    "beyond normal variation": "The change is larger than the usual differences from day to day in these two periods, after comparing the same weekdays. It's evidence that something changed and doesn't say why.",
    "no clear change": "Days differ by about this much anyway, so the test can't tell. That isn't proof that nothing changed: a longer period can show a small change.",
    "the weekdays differ": "The days with data in the two periods aren't the same weekdays, and that turns this figure round. Full weeks with no missing days avoid it.",
    "partly the weekdays": "The days with data in the two periods aren't the same weekdays, and that changes the size of this figure. Full weeks with no missing days avoid it.",
    "too few days to tell": "There are too few days in the two periods for a test.",
    "not compared": "Google's own data has a known fault in these dates, so a change could come from that. See About the data.",
    "few positions": "Fewer than half of the impressions in one of the periods have a position in your data, so a change could come from which ones those are. See About the data.",
    "no test": "This change can't be tested on these dates."}


def short(url):
    """A page URL without its scheme and host, so long URLs read as paths."""
    rest = url.split("://", 1)[-1]
    return "/" + rest.split("/", 1)[1] if "/" in rest else "/"


def minus(text):
    return text.replace("-", "−")


def places(values):
    """How many decimals a column needs: none once its largest value is 1,000, one from 10 and two below that."""
    largest = max((abs(value) for value in values if value is not None), default=0)
    return 0 if largest >= 1000 else 1 if largest >= 10 else 2


def amount(value, decimals):
    return "" if value is None else f"{value:,.{decimals}f}"


def signed(value, decimals):
    """A change with its sign, and a plain 0 when nothing is left after rounding."""
    text = f"{value:+,.{decimals}f}"
    return "0" if not float(text.replace(",", "")) else minus(text)


def opens(kind, value, live, text=None):
    """The name of a page or search. On the served dashboard it's a button that opens everything about it. The value goes in the body of
    a form and not in an address, so a search somebody typed never ends up in a link or in the browser's history."""
    text = text if text is not None else short(value) if kind == "page" else value
    if not live or not value:
        return f"<span title='{esc(value)}'>{esc(text)}</span>"
    return f"<button class=open form=go name={kind} value='{esc(value)}' title='{esc(value)}'>{esc(text)}</button>"


def bar(change, largest):
    width = max(abs(change) / (largest or 1) * 48, 0.6)
    return (f"<svg viewBox='0 0 100 12' preserveAspectRatio='none' style='height:12px' aria-hidden=true><line x1=50 x2=50 y1=0 y2=12 stroke='var(--axis)' vector-effect=non-scaling-stroke />"
            f"<rect x={50 if change >= 0 else 50 - width:.1f} y=1 width={width:.1f} height=10 fill='var({'--up' if change >= 0 else '--down'})' "
            f"stroke='var({'--up' if change >= 0 else '--edge'})' vector-effect=non-scaling-stroke /></svg>")


def grid(heads, rows, groups=None):
    """A table from cells that are HTML already. A cell can be (html, value for the CSV file). groups is {row number: heading above it}."""
    if not rows:
        return NOTHING
    cell = lambda value: f"<td data-csv='{esc(value[1])}'>{value[0]}</td>" if isinstance(value, tuple) else f"<td>{value}</td>"
    body = ""
    for number, row in enumerate(rows):
        if groups and number in groups:
            body += f"<tr class=group><th colspan={len(heads)}>{esc(groups[number])}</th></tr>"
        body += "<tr>" + "".join(cell(value) for value in row) + "</tr>"
    return ("<div class=scroll><table><thead><tr>" + "".join(f"<th>{head}</th>" for head in heads) + f"</tr></thead><tbody>{body}</tbody></table></div>")


BAR = "<span class=vh>bar</span>"


def tile(key, label, value_format, change_format, lower_better, series, verdict, selected, chart, matched=None):
    """matched is the change with the same weekdays compared, for a verdict that says the weekdays differ."""
    now, prev = headline(series, "now", key), headline(series, "prev", key)
    if now is None:
        return ""
    if key in ("clicks", "impressions"):                 # a decimal says nothing on a large number
        decimals = 0 if max(now, prev or 0) >= 100 else 1
        value_format, change_format = f"{{:,.{decimals}f}}", f"{{:+,.{decimals}f}}"
    change = now - prev if prev is not None else None

    def words(size, ends=True):
        """A change in words. ends is for the plain one, which is the difference between the two figures on the tile."""
        up = "▲" if (size < 0 if lower_better else size > 0) else "▼"
        if key == "position":
            by = abs(round(now, 1) - round(prev, 1)) if ends else abs(size)
            return f"{up} {'improved' if up == '▲' else 'worsened'} by " + (f"{by:.1f} places" if by >= .05 else "less than 0.1")
        percent = f" ({minus(f'{size / prev * 100:+.1f}')}%)" if prev and ends else ""
        small = next((f"{size:+.{decimals}f}" for decimals in range(5) if float(f"{size:.{decimals}f}")), change_format.format(size))
        return f"{up} {minus(change_format.format(size) if re.search('[1-9]', change_format.format(size)) else small)}{percent}"
    other = matched * 100 if key == "ctr" and matched is not None else matched
    unlike = verdict in ("not compared", "few positions")
    turned = not unlike and change is not None and other is not None and abs(change) >= 1e-9 and change * other < 0
    if unlike:
        tone, text = "flat", "not compared"
    elif change is None or abs(change) < 1e-9:
        tone, text = "flat", "no comparison" if change is None else "no change"
    else:
        tone, text = "good" if (change < 0 if lower_better else change > 0) else "bad", words(change)
    also = ""
    if turned:                                   # two directions: neither gets a colour, and both can be seen without opening anything
        tone, also = "flat", f"<span class='d flat'>{esc(words(other, False))} with the same weekdays</span>"
    why = VERDICTS.get(verdict, "")
    if verdict in ("the weekdays differ", "partly the weekdays") and matched is not None:
        why += f" {same_weekdays(key, matched)}, which is more than normal day-to-day variation."
    elif turned:
        why = f"The two periods don't have the same weekdays, so the plain averages and the change with the same weekdays compared point different ways. {same_weekdays(key, matched)}. {why}"
    against = (f"against {value_format.format(prev)}<details class=why><summary>{'Why the figures differ' if turned else esc(verdict)}</summary><p>{esc(why)}</p></details>"
               if prev is not None and not unlike else f"<details class=why><summary>why not</summary><p>{esc(VERDICTS[verdict])}</p></details>" if unlike else "no comparison data")
    kind = {"clicks": "average for a day", "impressions": "average for a day", "ctr": "clicks out of impressions", "position": "1 is the top"}[key]
    return (f"<div class='panel tile{' on' if selected else ''}' data-metric={key}>"
            f"<button class=pick type=button aria-pressed={'true' if selected else 'false'}><span class=name>{esc(label)}</span><span class=kind>{kind}</span>"
            f"<span class=v>{value_format.format(now)}</span><span class='d {tone}'>{esc(text)}</span>{also}</button>"
            f"<div class=s>{against}</div>{sparkline(chart['now']['average'][key], chart['prev']['average'][key], invert=lower_better)}</div>")


def diverging_table(rows, name_key, before_key, now_key, change_key, unit, decimals=None, floor=None, top=8):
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
        return NOTHING
    largest = max(abs(item[3]) for item in items)
    values = any(item[1] is not None for item in items)
    if decimals is None:
        decimals = places([value for item in items for value in item[1:]])
    heads = [esc(name_key.replace("_", " ")), *(["before", "now"] if values else []), f"change {esc(unit)}".strip(), BAR]
    return grid(heads, [[esc(name or "(not given)"), *([amount(before, decimals), amount(now, decimals)] if values else []), signed(change, decimals), (bar(change, largest), "")]
                        for name, before, now, change in items])


def movers_table(rows, level, floor_impressions, top=5, live=False):
    """Top gains and top losses by change in clicks per day, with position before and now."""
    items = [row for row in rows if row.get("level") == level
             and max(num(row.get("impressions_per_day_now")) or 0, num(row.get("impressions_per_day_prev")) or 0) >= floor_impressions]
    change = lambda row: num(row["clicks_change_per_day"]) or 0
    gains = sorted((row for row in items if change(row) > 0), key=lambda row: -change(row))[:top]
    losses = sorted((row for row in items if change(row) < 0), key=change)[:top]
    if not gains and not losses:
        return NOTHING
    largest = max(abs(change(row)) for row in gains + losses)
    decimals = places([num(row[column]) for row in gains + losses for column in ("clicks_per_day_prev", "clicks_per_day_now")])

    def position(row):
        before, now = num(row.get("position_prev")), num(row.get("position_now"))
        if now is None and before is None:
            return ""
        return f"{'new' if before is None else f'{before:.1f}'} → {'gone' if now is None else f'{now:.1f}'}"
    groups = {**({0: "Gained"} if gains else {}), **({len(gains): "Lost"} if losses else {})}
    return grid([level, "before", "now", "change", "position", BAR],
                [[(opens(level, row["key"], live), row["key"]), amount(num(row["clicks_per_day_prev"]), decimals), amount(num(row["clicks_per_day_now"]), decimals),
                  signed(change(row), decimals), position(row), (bar(change(row), largest), "")] for row in gains + losses], groups)


def top_table(rows, level, top=10, live=False):
    """The pages or queries with the most clicks now: clicks and impressions per day, CTR, position."""
    items = [row for row in rows if row.get("level") == f"top {level}" and (num(row.get("clicks_per_day_now")) or 0) > 0][:top]
    decimals = places([num(row["clicks_per_day_now"]) for row in items])
    return grid([level, "clicks", "impressions", "CTR", "position"],
                [[(opens(level, row["key"], live), row["key"]), amount(num(row["clicks_per_day_now"]), decimals), amount(num(row["impressions_per_day_now"]), 0),
                  f"{(num(row['ctr_now']) or 0) * 100:.1f}%", amount(num(row.get("position_now")), 1)] for row in items])


def panel(width, title, badge, body, note=""):
    return (f"<section class='panel w{width}'><h2>{esc(title)}" + (f"<span class=badge>{esc(badge)}</span>" if badge else "") + f"</h2>{body}"
            + (f"<p class=sub>{esc(note)}</p>" if note else "") + "</section>")
