"""Several sites on one page: how fresh each one's data is, its clicks, the odd days and a way in to its dashboard."""
import datetime as dt
import os

from . import stats
from .charts import day_label, esc
from .fetch import click_breaks, engine_of, latest_day, needs_whole_site, run_report
from .files import write_text
from .render import CSS

LATE = 5


def one_site(cfg, engine, days, search_type, end=None, today=None, exclude=(), queries=None):
    """What the page says about one site. The dates end on its own last day with data, unless --end is given.
    The SQL it ran is added to queries."""
    last = latest_day(cfg, engine, search_type)
    end = min(end or last, last)
    start = str(dt.date.fromisoformat(end) - dt.timedelta(days=days - 1))
    excluded = sorted(set(cfg.get("exclude_days") or []) | set(exclude))
    found = run_report("daily_both", cfg, engine, start, end, "previous", search_type, excluded)
    rows, queries = found["rows"], queries if queries is not None else []
    queries.append(found["sql"])
    clicks = {period: {str(row["day"])[:10]: row["clicks"] or 0 for row in rows if row["period"] == period} for period in ("now", "prev")}
    now, before = ((sum(one.values()) / len(one) if one else None) for one in (clicks["now"], clicks["prev"]))
    span = [str(dt.date.fromisoformat(start) + dt.timedelta(days=n)) for n in range(days)]
    try:
        usual = run_report("outlier_days", cfg, engine, start, end, "previous", search_type, excluded)
        queries.append(usual["sql"])
        odd = [str(row["day"])[:10] for row in usual["rows"] if row["outlier"]]
    except (SystemExit, ValueError):                       # too few days to know what's usual
        odd = None
    gaps = sum(day not in clicks["now"] and day not in excluded for day in span)
    behind = ((today or dt.date.today()) - dt.date.fromisoformat(last)).days
    alpha, look_at, matched = cfg.get("stats", {}).get("alpha", .05), [], None
    a, b = sorted(clicks["now"]), sorted(clicks["prev"])
    if a and b and before and len(b) >= days / 2:
        try:
            matched = stats.permutation_test([clicks["now"][day] for day in a], [clicks["prev"][day] for day in b], a, b, n=2000)
        except ValueError:                                  # no weekday is in both
            pass
    if behind > LATE:
        look_at.append(f"the data is {behind} days old")
    if gaps:
        look_at.append(f"{gaps} day{'' if gaps == 1 else 's'} without data")
    if len(clicks["prev"]) < days / 2:
        look_at.append(f"only {len(clicks['prev'])} of the {days} days before have data, so the change says little")
    elif matched and matched["diff"] < 0 and matched["p"] < alpha and stats.smallest_p(a, b) < alpha:       # the direction is the test's own: the plain averages can go the other way when one period has more weekends
        look_at.append("clicks fell more than normal" + ("" if now < before else " with the same weekdays compared"))
    look_at += [note[len("CHECK: "):] for note in click_breaks(cfg, [(window["current"], window["comparison"]) for window in found["windows"]])]
    return {"site": cfg["site_url"], "look_at": "; ".join(look_at), "last_day": last, "days_behind": behind, "late": "yes" if behind > LATE else "no", "start": start, "end": end, "missing_days": gaps,
            "clicks_per_day_now": None if now is None else round(now, 1), "clicks_per_day_prev": None if before is None else round(before, 1), "clicks_change_pct": round(100 * (now - before) / before, 1) if before and now is not None else None,
            "clicks_change_matched_pct": round(100 * matched["diff"] / matched["before"], 1) if matched and matched["before"] else None,
            "odd_days": None if odd is None else len(odd), "which_odd_days": ", ".join(odd or []), "problem": ""}, [(day, clicks["now"].get(day)) for day in span], odd or []


def line(series, odd):
    """Clicks for each day, from zero. A day without data is a gap and an odd day has a dot."""
    top = max((value for _day, value in series if value is not None), default=0) or 1
    x, y = lambda n: 4 + 232 * n / max(1, len(series) - 1), lambda value: 46 - 40 * value / top
    parts, run = [], []
    for n, (_day, value) in enumerate([*series, ("", None)]):
        if value is not None:
            run.append(f"{x(n):.1f},{y(value):.1f}")
        elif run:
            parts.append(f"<polyline points='{' '.join(run)}' fill=none stroke='var(--up)' stroke-width=1.6 />" if len(run) > 1 else f"<circle cx={run[0].split(',')[0]} cy={run[0].split(',')[1]} r=1.6 fill='var(--up)' />")
            run = []
    parts += [f"<circle cx={x(n):.1f} cy={y(value):.1f} r=4 fill='var(--down)' stroke='var(--edge)'><title>{esc(day_label(day))}: {value:,} clicks</title></circle>" for n, (day, value) in enumerate(series) if day in odd and value is not None]
    said = f"Clicks a day from {day_label(series[0][0])} to {day_label(series[-1][0])}, the most is {top:,}"
    return f"<svg viewBox='0 0 240 50' width=240 height=50 role=img aria-label='{esc(said)}'><line x1=4 x2=236 y1=46 y2=46 stroke='var(--grid)' />{''.join(parts)}</svg>"


def worst_first(one):
    """Not measured, then late, then by the change in clicks with the same weekdays compared, or the plain one when that can't be worked out."""
    row = one[0]
    change = next((row[name] for name in ("clicks_change_matched_pct", "clicks_change_pct") if row.get(name) is not None), 0)
    return not row["problem"], row["late"] != "yes", change, row["site"], row.get("config", "")


def page(found, folder):
    """found is [(row, series, odd days, path of a dashboard or None)]. The worst news comes first."""
    order, lines = sorted(found, key=worst_first), []
    several = {row["site"] for row, *_rest in found if sum(row["site"] == other[0]["site"] for other in found) > 1}         # two configs for one property
    for row, series, odd, inside in order:
        name = f"<a href='{esc(os.path.relpath(inside, folder))}'>{esc(row['site'])}</a>" if inside else esc(row["site"])
        name += f"<br><span class=sub>{esc(row.get('config', ''))}</span>" if row["site"] in several else ""
        if row["problem"]:
            lines.append(f"<tr><th scope=row>{name}</th><td colspan=6>Not measured: {esc(row['problem'])}</td></tr>")
            continue
        fresh = esc(row["last_day"]) + (f"<br><span class=sub>from {esc(row['start'])}</span>" if row.get("start") else "") + (f" <b>({row['days_behind']} days ago)</b>" if row["late"] == "yes" else "") + (f"<br><b>{row['missing_days']} days without data</b>" if row["missing_days"] else "")
        say = lambda size: f"{'▲' if size > 0 else '▼' if size < 0 else ''} {size:+}%"
        plain, matched = row["clicks_change_pct"], row.get("clicks_change_matched_pct")
        change = "nothing to compare" if plain is None else say(plain) + (f"<br><span class=sub>{say(matched)} with the same weekdays</span>" if matched is not None and plain * matched < 0 else "")
        lines.append(f"<tr><th scope=row>{name}</th><td>{esc(row.get('look_at', '')) or 'nothing stands out'}</td><td>{fresh}</td><td class=n>{row['clicks_per_day_now']:,}</td><td class=n>{change}</td><td>{esc(row['which_odd_days']) or ('none' if row['odd_days'] is not None else 'too few days to say')}</td><td>{line(series, odd)}</td></tr>")
    text = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>Your sites</title><style>{CSS}</style><body><main><h1>Your sites</h1>"
            f"<p class=sub>Each site's latest days against the same number of days before. The ones at the top need you first. Yellow dots are odd days. A name opens that site's dashboard.</p>"
            f"<div class=card><div class=chart tabindex=0 role=region aria-label='Table: your sites'><table><thead><tr><th scope=col>site<th scope=col>look at<th scope=col>last day<th scope=col class=n>clicks a day<th scope=col class=n>change<th scope=col>odd days<th scope=col>clicks</tr></thead><tbody>{''.join(lines)}</tbody></table></div></div></main></body></html>")
    out = os.path.join(folder, "sites.html")
    write_text(out, text)
    return out


def look(cfg, engine_name, days, search_type, end, exclude=(), queries=None):
    engine = engine_of(cfg, engine_name)
    kind = (search_type or cfg.get("default_search_type") or "WEB").upper()
    needs_whole_site(cfg, engine, kind, "sites")
    return one_site(cfg, engine, days, kind, end, exclude=exclude, queries=queries)
