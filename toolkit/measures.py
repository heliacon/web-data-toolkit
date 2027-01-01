"""The figures behind the dashboard and the daily chart: daily values, 7-day averages, headline values and whether a change is real."""
import datetime as dt

from . import stats


KEPT = ("both, higher", "both, same place", "both, lower", "both")          # the last one is for Discover, which has no positions


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def rolling(top, under=None, window=7):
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


def series_of(by_period):
    """Daily values of each metric for both periods: clicks, impressions, CTR in percent, average position."""
    out = {}
    for period, rows in by_period.items():
        clicks = [num(row["clicks"]) or 0 for row in rows]
        impressions = [num(row["impressions"]) or 0 for row in rows]
        positions = [num(row["position_sum"]) or 0 for row in rows]
        known = [0 if num(row["position_sum"]) is None else shown if num(row.get("placed")) is None else num(row["placed"]) for row, shown in zip(rows, impressions)]          # the impressions with a position. Discover has none
        out[period] = {"clicks": clicks, "impressions": impressions,
                       "ctr": [c / i * 100 if i else None for c, i in zip(clicks, impressions)],
                       "position": [p / i + 1 if i else None for p, i in zip(positions, known)],
                       "position_sum": positions, "placed": known, "_totals": (sum(clicks), sum(impressions), sum(positions) / sum(known) + 1 if sum(known) else None, len(rows))}
    return out


def aligned(series, days, window):
    """Each chart series on the full calendar of its period, None on a day with no data, so the current and comparison
    periods line up day for day by date even when a day is missing. "average" holds the 7-day line of each metric."""
    daily = ("clicks", "impressions", "ctr", "position", "position_sum", "placed")

    def with_averages(values):
        ctr = rolling(values["clicks"], values["impressions"])
        position = rolling(values["position_sum"], values["placed"]) if any(value is not None for value in values["position"]) else [None] * len(values["position"])
        values["average"] = {"clicks": rolling(values["clicks"]), "impressions": rolling(values["impressions"]),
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


def headline(series, period, key):
    clicks, impressions, position, days = series[period]["_totals"]
    if not days:
        return None
    if key == "clicks":
        return clicks / days
    if key == "impressions":
        return impressions / days
    if key == "ctr":
        return clicks / impressions * 100 if impressions else None
    return position


def tests_of(series, days):
    """({metric: its test}, the smallest p-value these days can give), or ({}, 1) when they can't be tested. It's the test the diagnose playbook uses."""
    period = lambda name: (days[name], *(series[name][key] for key in ("clicks", "impressions", "position_sum", "placed")))
    try:
        return stats.headline_tests(period("now"), period("prev")), stats.smallest_p(days["now"], days["prev"])
    except (ValueError, ZeroDivisionError):
        return {}, 1


def uneven(raw, adjusted):
    """Whether the different weekdays in the two periods make up more than a tenth of a change, so that the plain figure can't stand for it."""
    return abs(raw - adjusted) > .1 * abs(adjusted)


def same_weekdays(key, change):
    """What a metric did with the same weekdays compared, in words. change is a test's diff, so CTR is a ratio and not in percent."""
    size, start = abs(change) * (100 if key == "ctr" else 1), 2 if key == "ctr" else 1
    text = next((text for decimals in range(start, 5) if float(text := f"{size:.{decimals}f}")), None)
    name, unit = {"clicks": ("clicks", "a day"), "impressions": ("impressions", "a day"), "ctr": ("CTR", "points"), "position": ("average position", "places")}[key]
    way = ("improved" if change < 0 else "worsened") if key == "position" else "rose" if change > 0 else "fell"
    return f"With the same weekdays compared, {name} {way} by " + (f"{size:,.{len(text.split('.')[1])}f} {unit}" if text else f"less than 0.0001 {unit}")


def verdicts_of(series, days, alpha, tested=None):
    """In words, whether each metric's change is beyond normal day-to-day variation, at the significance level in the config.
    The averages are plain and the test matches the weekdays, so with uneven weekdays the two can differ in size or point in opposite directions.
    tested is what tests_of gave, for a caller that has it already."""
    tests, lowest = tested or tests_of(series, days)
    def real(key, matched):
        now, prev = headline(series, "now", key), headline(series, "prev", key)
        if now is None or prev is None:
            return "beyond normal variation"
        raw = (now - prev) / (100 if key == "ctr" else 1)           # the tile has CTR in percent
        return "the weekdays differ" if raw * matched < 0 else "partly the weekdays" if uneven(raw, matched) else "beyond normal variation"
    placed = stats.enough_placed(*((series[name]["impressions"], series[name]["placed"]) for name in ("now", "prev")))
    return {key: "few positions" if key == "position" and not placed else "too few days to tell" if lowest >= alpha else "no clear change" if test["p"] >= alpha else real(key, test["diff"])
            for key, test in tests.items()}


def daily_series(rows, window):
    """Both periods' daily clicks on their full calendars, paired by date: (values, dates) per period, None on a day
    with no data. The same alignment as the dashboard, so a missing day never shifts the comparison."""
    by_period = {period: sorted((row for row in rows if row.get("period") == period), key=lambda row: row["day"]) for period in ("now", "prev")}
    days = {period: [row["day"][:10] for row in by_period[period]] for period in by_period}
    chart, calendar = aligned(series_of(by_period), days, window or {})
    return chart, calendar


def splits(rows):
    """{explanation: {number: its part of the change}} from the site's rows of query_cohorts. For each number they add up to the whole change."""
    site = {row["state"]: row for row in rows if row["level"] == "site"}
    kept, arrived = [site[state] for state in KEPT if state in site], [site[state] for state in ("new", "lost") if state in site]
    moved, same = ([site[state] for state in states if state in site] for states in (("both, higher", "both, lower"), ("both, same place", "both")))
    hidden = [site["not named"]] if "not named" in site else []
    total = lambda group, *columns: sum(num(row.get(column)) or 0 for row in group for column in columns)
    whole = lambda group: {"clicks": total(group, "clicks_change_per_day"), "impressions": total(group, "impressions_change_per_day"),
                           **{number: total(group, *(f"{column}_{part}" for part in ("own", "from_device_country", "from_mix"))) for number, column in (("ctr", "ctr_points"), ("position", "position"))}}
    return {"different": whole(arrived),
            "shown": {"clicks": total(kept, "from_impressions"), "impressions": total(kept, "impressions_change_per_day"), "ctr": total(kept, "ctr_points_from_mix"), "position": total(kept, "position_from_mix")},
            "mix": {"clicks": total(kept, "from_device_country"), "ctr": total(kept, "ctr_points_from_device_country"), "position": total(kept, "position_from_device_country")},
            "moved": {"clicks": total(moved, "from_click_rate"), "ctr": total(moved, "ctr_points_own"), "position": total(kept, "position_own")},
            "same_place": {"clicks": total(same, "from_click_rate"), "ctr": total(same, "ctr_points_own")},
            "not_named": whole(hidden)}
