"""The figures behind the dashboard and the daily chart: daily values, 7-day averages, headline values and whether a change is real."""
import datetime as dt

from . import stats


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
        has_positions = any(num(row["position_sum"]) is not None for row in rows)             # Discover has none
        out[period] = {"clicks": clicks, "impressions": impressions,
                       "ctr": [c / i * 100 if i else None for c, i in zip(clicks, impressions)],
                       "position": [p / i + 1 if i and has_positions else None for p, i in zip(positions, impressions)],
                       "position_sum": positions, "_totals": (sum(clicks), sum(impressions), sum(positions) if has_positions else None, len(rows))}
    return out


def aligned(series, days, window):
    """Each chart series on the full calendar of its period, None on a day with no data, so the current and comparison
    periods line up day for day by date even when a day is missing. "average" holds the 7-day line of each metric."""
    daily = ("clicks", "impressions", "ctr", "position", "position_sum")

    def with_averages(values):
        ctr = rolling(values["clicks"], values["impressions"])
        position = rolling(values["position_sum"], values["impressions"]) if any(value is not None for value in values["position"]) else [None] * len(values["position"])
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
    clicks, impressions, positions, days = series[period]["_totals"]
    if not days:
        return None
    if key == "clicks":
        return clicks / days
    if key == "impressions":
        return impressions / days
    if key == "ctr":
        return clicks / impressions * 100 if impressions else None
    return positions / impressions + 1 if impressions and positions is not None else None


def verdicts_of(series, days, alpha):
    """In words, whether each metric's change is beyond normal day-to-day variation. It's the test the diagnose playbook
    uses, at the significance level in the config."""
    period = lambda name: (days[name], *(series[name][key] for key in ("clicks", "impressions", "position_sum")))
    try:
        tests = stats.headline_tests(period("now"), period("prev"))
        too_few = stats.smallest_p(days["now"], days["prev"]) >= alpha
    except (ValueError, ZeroDivisionError):
        return {}
    return {key: "too few days to tell" if too_few else "beyond normal variation" if test["p"] < alpha else "within normal variation"
            for key, test in tests.items()}


def daily_series(rows, window):
    """Both periods' daily clicks on their full calendars, paired by date: (values, dates) per period, None on a day
    with no data. The same alignment as the dashboard, so a missing day never shifts the comparison."""
    by_period = {period: sorted((row for row in rows if row.get("period") == period), key=lambda row: row["day"]) for period in ("now", "prev")}
    days = {period: [row["day"][:10] for row in by_period[period]] for period in by_period}
    chart, calendar = aligned(series_of(by_period), days, window or {})
    return chart, calendar
