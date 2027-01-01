"""What changed and lasted: whether a fall after a Google update came back, topics that keep growing, where a change is on the same searches,
the searches behind each type, and AI share next to clicks. The reports register themselves in reports.REPORTS."""
import datetime as dt
import math
import random
import re

from . import insights as I
from . import reports as R
from . import stats
from .reports import AI, AI_FLOOR, D, NAMED_NOTE, SITE, URL, Report, named, pct

DAY = dt.timedelta(days=1)
BEFORE, TREND, YEAR, WEEK, SOON = 28, 56, 364, 7, 42
FELL, BACK, SOME = .9, .95, 25                  # a fall is to under 90% of before, back is 95% of it, and partly back is a quarter of the way
BLOCKS, STEP, LEAST = 3, 1.1, 100               # three times four weeks, each 10% above the last one, with 100 impressions in the newest


# ---------- after a Google update ----------

def plan_recovery(cfg, start, end, compare, opts):
    first, last, kind = D(start), D(end), (opts.get("search_type") or "WEB").upper()
    updates = [update for update in cfg.get("events", {}).get("google", []) if (update.get("type") == "discover") == (kind == "DISCOVER") and first <= D(update["start"]) <= last]
    if not updates:
        raise ValueError("no Google update in the config starts in these dates. --end is the day to look up to, so use the latest day you have")
    return [(f"{update['type']} update {update['start']}", (D(update["start"]), last), (D(update["start"]) - TREND * DAY, D(update["start"]) - DAY)) for update in updates]


def recovery_sql(cfg, d, a, b, excluded, st):
    last_year = [(b[1] - (BEFORE - 1 + YEAR) * DAY, b[1] - YEAR * DAY), (a[1] - (WEEK - 1 + YEAR) * DAY, a[1] - YEAR * DAY)]
    where, site = R._common(cfg, d, a, b, excluded, st), URL if st in R.NO_QUERIES else SITE            # Discover is only in the page table
    whole, then = getattr(d, "counted", d).table(site), R._common(cfg, d, *last_year, excluded, st)
    return (f"SELECT '(all)' AS segment, {d.day_text()} AS day, SUM(clicks) AS clicks FROM {d.table(site)} WHERE {where} GROUP BY 2\n UNION ALL \n"
            f"SELECT {R.segment_case(cfg, d)} AS segment, {d.day_text()} AS day, SUM(clicks) AS clicks FROM {d.table(URL)} WHERE {where} GROUP BY 1, 2\n UNION ALL \n"
            f"SELECT '(last year)' AS segment, {d.day_text()} AS day, SUM(clicks) AS clicks FROM {d.table(site)} WHERE {then} GROUP BY 2\n UNION ALL \n"
            f"SELECT '(days last year)' AS segment, {d.day_text()} AS day, 0 AS clicks FROM {whole} WHERE {then} GROUP BY 2\n UNION ALL \n"
            f"SELECT '(days)' AS segment, {d.day_text()} AS day, 0 AS clicks FROM {whole} WHERE {where} GROUP BY 2\n UNION ALL \n"
            f"SELECT '(page days)' AS segment, {d.day_text()} AS day, 0 AS clicks FROM {getattr(d, 'counted', d).table(URL)} WHERE {where} GROUP BY 2")


def average(values, days, last, length=WEEK, least=5):
    """Clicks a day for the length days up to last, or None with too few days of data."""
    found = [values.get(day, 0) for day in (last - n * DAY for n in range(length)) if day in days]
    return sum(found) / len(found) if len(found) >= max(1, round(length * least / WEEK)) else None


def derive_recovery(raw, cfg, a, b, excluded, ndays):
    series = {}
    for row in raw:
        series.setdefault(row["segment"], {})[D(str(row["day"])[:10])] = row["clicks"] or 0
    site_days, page_days, last_year, days_then = set(series.pop("(days)", {})), set(series.pop("(page days)", {})), series.pop("(last year)", {}), set(series.pop("(days last year)", {}))
    length = (a[1] - a[0]).days + 1
    if length < 2 * WEEK:
        raise ValueError(f"only {length} days since it started, and this needs {2 * WEEK}")
    if "(all)" not in series:
        raise ValueError(f"there's no data in these dates{' for ' + ' and '.join(cfg['_part'].values()) if cfg.get('_part') else ''}")
    out, unknown = [], []
    for segment, values in sorted(series.items(), key=lambda item: (item[0] != "(all)", -sum(item[1].values()), item[0])):
        days = site_days if segment == "(all)" else page_days                 # the groups are from the page table, and a day it doesn't have isn't a day without clicks
        before, earlier = average(values, days, b[1], BEFORE), average(values, days, b[1] - BEFORE * DAY, BEFORE)
        old = [found for n in range(TREND - WEEK + 1) if (found := average(values, days, b[1] - n * DAY)) is not None]
        after = {last: found for n in range(WEEK - 1, length) if (found := average(values, days, last := a[0] + n * DAY)) is not None}
        if not before or not old or a[1] not in after:
            if segment == "(all)":
                raise ValueError(f"this needs data for the {BEFORE} days before {a[0]} and for the week up to {a[1]}")
            if before is None or a[1] not in after:
                unknown.append(segment)
            continue
        low_day = min((day for day in after if (day - a[0]).days < SOON), key=lambda day: (after[day], day), default=None)
        if low_day is None:
            continue
        low, now = after[low_day], after[a[1]]
        fell = low < FELL * before and low < min(old)
        regained = round(100 * (now - low) / (before - low), 1) if fell else None
        back = next((day for day in sorted(after) if day > low_day and after[day] >= BACK * before), None) if fell else None
        state = "no clear fall" if not fell else "back" if now >= BACK * before else "back, then down again" if back else "partly back" if regained >= SOME else "still down"
        then = [average(last_year, days_then, last - YEAR * DAY, size) for last, size in ((b[1], BEFORE), (a[1], WEEK))] if segment == "(all)" else [None, None]
        out.append({"segment": segment, "state": state, "clicks_per_day_before": round(before, 2), "change_before_it_pct": pct(before - earlier, earlier, 1) if earlier else None,
                    "lowest_clicks_per_day": round(low, 2), "lowest_week_to": str(low_day), "lowest_pct": pct(low - before, before, 1), "clicks_per_day_latest": round(now, 2),
                    "latest_pct": pct(now - before, before, 1), "regained_pct": regained, "first_back_week_to": str(back) if back else "",
                    "last_year_pct": pct(then[1] - then[0], then[0], 1) if then[0] and then[1] is not None else None})
    others = [label for label in R.events_between(cfg, a[0], a[1]) if not (label.startswith("google ") and f"({a[0]}" in label)]
    return out, [*([f"CHECK: {', '.join(unknown)} {'is' if len(unknown) == 1 else 'are'} left out, because too few of the days have page data"] if unknown else []), f"before is the {BEFORE} days before the update started. The others are averages of 7 days in a row, and the latest ends on {a[1]}",
                 f"lowest is the lowest week in the first {SOON} days, because a fall after that has more likely got another reason. It counts as a fall when it's under {FELL:.0%} of before and under every week of the {TREND} days before. Back is {BACK:.0%} of before or more, and regained_pct is how far it has come from the lowest week",
                 "change_before_it_pct is what it was already doing in the four weeks before that. last_year_pct is the same dates last year, so a similar number there points to the season",
                 "(all) is the site's own figure and the groups are counted by page, so they don't add up to it exactly", *([f"also since then: {'; '.join(others)}. They can't be told apart from this update"] if others else []),
                 "it's timing only and doesn't show that the update did it"]


# ---------- rising topics ----------

def plan_rising(cfg, start, end, compare, opts):
    last = D(end)
    length = BLOCKS * BEFORE
    return [("", (last - (length - 1) * DAY, last), (last - (length - 1 + YEAR) * DAY, last - YEAR * DAY))]


def rising_sql(cfg, d, a, b, excluded, st):
    weeks = lambda window, name: (f"SELECT query, '{name}' AS period, {R.week_of(d, window[0])} AS week_number, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_top_position')} "
                                  f"FROM {d.table(SITE)} WHERE {R._common(cfg, d, window, window, excluded, st)} AND {named(d)}{I.not_brand(cfg, d)} GROUP BY 1, 3")
    return weeks(a, "now") + "\n UNION ALL \n" + weeks(b, "prev")


def rising_days(cfg, d, a, b, excluded, st):
    """The days with data in all and in each week, so that a week with a day missing isn't a quieter week."""
    parts = []
    for window, name in ((a, "now"), (b, "prev")):
        where, week = R._common(cfg, d, window, window, excluded, st), R.week_of(d, window[0])
        each = "CASE " + " ".join(f"WHEN {week} = {n} THEN '{name}{n:02d}'" for n in range(BLOCKS * BEFORE // WEEK)) + " END"
        parts += [f"SELECT '{SITE}' AS source_table, {period} AS period, COUNT(DISTINCT data_date) AS days FROM {d.table(SITE)} WHERE {where} GROUP BY 2" for period in (f"'{name}'", each)]
    return "\n UNION ALL \n".join(parts)


def derive_rising(raw, cfg, a, b, excluded, ndays):
    days, weeks = ndays.get(SITE, {}), BLOCKS * BEFORE // WEEK
    had = {name: [days.get(f"{name}{n:02d}", 0) for n in range(weeks)] for name in ("now", "prev")}
    if days.get("now", 0) < .9 * weeks * WEEK:
        raise ValueError(f"this needs the {weeks} weeks up to {a[1]}, and there's data on {days.get('now', 0)} of the {weeks * WEEK} days")
    weights = {}
    for row in raw:
        if row["period"] == "now":
            weights[row["query"]] = weights.get(row["query"], 0) + (row["impressions"] or 0)
    names, topics = I.topic_names(weights), {}
    for row in raw:
        topic = names.get(row["query"])
        if topic in (None, "(no topic)"):
            continue
        one = topics.setdefault(topic, {"now": [0] * weeks, "prev": [0] * weeks, "clicks": [0] * weeks, "position": [0.0] * weeks, "placed": [0] * weeks, "queries": {}})
        week = min(int(row["week_number"]), weeks - 1)
        one[row["period"]][week] += row["impressions"] or 0
        if row["period"] == "now":
            one["clicks"][week] += row["clicks"] or 0
            one["position"][week] += row["position_sum"] or 0
            one["placed"][week] += R.placed(row)
            if week >= weeks - 4:
                one["queries"][row["query"]] = one["queries"].get(row["query"], 0) + (row["impressions"] or 0)
    if min(sum(had["now"][n:n + 4]) for n in range(0, weeks, 4)) < BEFORE / 2:
        raise ValueError(f"one of the three parts has data on less than half of its {BEFORE} days")
    # Four weeks at the average day of the days that have data. With every day there it's simply the sum.
    blocks = lambda values, name="now": [round(sum(values[n:n + 4]) * BEFORE / count) if (count := sum(had[name][n:n + 4])) else 0 for n in range(0, weeks, 4)]
    out, once = [], 0
    for topic, one in topics.items():
        first, middle, latest = blocks(one["now"])
        if latest < LEAST or latest < STEP * max(first, 1):
            continue
        if not (middle >= STEP * first and latest >= STEP * middle and min(shown * WEEK / count for shown, count in zip(one["now"][-4:], had["now"][-4:]) if count) > first / 4):
            once += 1
            continue
        clicks, before = blocks(one["clicks"]), blocks(one["prev"], "prev")
        place = [sum(one["position"][n:n + 4]) / count + 1 if (count := sum(one["placed"][n:n + 4])) else None for n in range(0, weeks, 4)]
        grew, then = pct(latest - first, first, 1), pct(before[2] - before[0], before[0], 1) if before[0] >= LEAST / 4 and days.get("prev", 0) >= .9 * weeks * WEEK else None
        higher = None not in (place[0], place[2]) and place[0] - place[2] >= 1
        queries = sorted(one["queries"], key=lambda query: (-one["queries"][query], query))
        out.append({"topic": topic, "impressions_first_4_weeks": first, "impressions_next_4_weeks": middle, "impressions_last_4_weeks": latest, "change_pct": grew, "pace": "speeding up" if latest - middle > middle - first else "steady or slowing",
                    "last_year_change_pct": then, "season": "" if then is None else "grew last year too" if grew is not None and then >= grew / 2 else "not last year", "clicks_first_4_weeks": clicks[0], "clicks_last_4_weeks": clicks[2],
                    "position_first_4_weeks": None if place[0] is None else round(place[0], 1), "position_last_4_weeks": None if place[2] is None else round(place[2], 1), "with": "a higher position" if higher else "a position that isn't known" if place[2] is None else "about the same position or a lower one",
                    "queries": len(queries), "biggest_search_share_pct": pct(one["queries"][queries[0]], sum(one["now"][-4:]), 1), "examples": " | ".join(queries[:3])})
    out.sort(key=lambda row: (row["season"] == "grew last year too", row["impressions_first_4_weeks"] - row["impressions_last_4_weeks"], row["topic"]))
    gone = weeks * WEEK - sum(had["now"])
    return out, [f"the {weeks} weeks from {a[0]} to {a[1]}, whatever --start is, in three parts of four weeks", *([f"CHECK: {gone} of the {weeks * WEEK} days have no data or are left out, so each part is the average day times {BEFORE}"] if gone else []), f"a topic is here when each part has at least {STEP - 1:.0%} more impressions than the one before, each of the last four weeks is above the average of the first four and the last part has {LEAST} or more",
                 f"{once} other topic{' is' if once == 1 else 's are'} up on the first four weeks but not in every step, so one busy week can be the reason",
                 "impressions rise when more people search, when you rank for more searches and when you rank higher. With a higher position, the growth is at least partly yours and not a trend",
                 "a topic only counts searches you already appear for" + ("" if any(row["last_year_change_pct"] is not None for row in out) or not out else ". There's no full last year to tell a season from a trend"), I.brand_note(cfg), NAMED_NOTE]


# ---------- where a change is, on the same searches ----------

def where_sql(cfg, d, a, b, excluded, st):
    now, where, parts = R._period_col(d, a) + " = 'now'", R._common(cfg, d, a, b, excluded, st), []
    known = "1 = 1" if st in R.NO_QUERIES else named(d)                          # Discover has pages and no searches
    # k is the impressions with a known position
    each = ", ".join(f"SUM(CASE WHEN {'' if period == 'now' else 'NOT '}({now}){' AND sum_position IS NOT NULL' if name == 'k' else ''} THEN {column} ELSE 0 END) AS {name}_{period}" for period in ("prev", "now") for name, column in (("c", "clicks"), ("i", "impressions"), ("p", "sum_position"), ("k", "impressions")))
    both = "CASE WHEN k_prev > 0 AND k_now > 0 THEN "
    # The impressions of each search in both periods at one click rate, the average of the two, so that part of its change is impressions and the rest is the
    # rate. A search can't gain or lose more clicks by its impressions than it ever had, or one click on one impression would count for thousands.
    # On 320 simulated sites with a known cause this named the wrong one in 8, with and without a few such searches. Without the limit it was 96 with them.
    average, most = "(c_prev * 1.0 / i_prev + c_now * 1.0 / i_now) / 2", "(CASE WHEN c_prev > c_now THEN c_prev ELSE c_now END)"
    usual = f"CASE WHEN i_prev = 0 OR i_now = 0 THEN 0 WHEN {average} * ABS(i_now - i_prev) > {most} THEN {most} * 1.0 / ABS(i_now - i_prev) ELSE {average} END"
    # Then its position in both periods, weighted by its clicks.
    split = {"shown_prev": f"i_prev * ({usual})", "shown_now": f"i_now * ({usual})", "w": both + "c_prev + c_now ELSE 0 END", "w_prev": both + "(c_prev + c_now) * p_prev / NULLIF(k_prev, 0) END", "w_now": both + "(c_prev + c_now) * p_now / NULLIF(k_now, 0) END"}
    again = ", ".join([*(f"SUM({name}_{period}) AS {name}_{period}" for period in ("prev", "now") for name in "cipk"), *(f"SUM({formula}) AS {name}" for name, formula in split.items())])
    none = ", ".join(f"0 AS {name}" for name in split)
    for level, columns in (("device", ["device"]), ("country", ["country"]), ("country and device", ["country", "device"])):
        value = " || ', ' || ".join(f"COALESCE({column}, '')" for column in columns)
        parts.append(f"SELECT '{level}' AS level, {value} AS value, CASE WHEN i_prev > 0 AND i_now > 0 THEN 'both' ELSE 'other' END AS state, COUNT(*) AS items, {again} "
                     f"FROM (SELECT query, url, {', '.join(columns)}, {each} FROM {d.table(URL)} WHERE {where} AND {known} GROUP BY query, url, {', '.join(columns)}) t GROUP BY 1, 2, 3")
        parts.append(f"SELECT '{level}' AS level, {value} AS value, 'unnamed' AS state, 0 AS items, {each}, {none} FROM {d.table(URL)} WHERE {where} AND NOT ({known}) GROUP BY 1, 2")
    return "\n UNION ALL \n".join(parts)


def derive_where(raw, cfg, a, b, excluded, ndays, most=10):
    days, found = ndays.get(URL, {}), {}
    if not days.get("now") or not days.get("prev"):
        raise ValueError(f"a period has no days with data (current {days.get('now', 0)}, comparison {days.get('prev', 0)}); check the dates and exclusions")
    for row in raw:
        found.setdefault((row["level"], row["value"]), {})[row["state"]] = row
    said = R.place_note([{"period": period, "impressions": row[f"i_{period}"], "placed": row[f"k_{period}"] or 0} for row in raw if row["level"] == "device" and row["state"] == "both" for period in ("now", "prev")])
    out = []
    for (level, value), states in found.items():
        rate = lambda name, state, period: (states[state][f"{name}_{period}"] or 0) / days[period] if state in states else 0
        change = lambda state: rate("c", state, "now") - rate("c", state, "prev")
        before, after = (sum(rate("c", state, period) for state in states) for period in ("prev", "now"))
        shown, clicks = ([rate(name, "both", period) for period in ("prev", "now")] for name in ("i", "c"))
        row = {"level": level, "value": value, "clicks_per_day_prev": round(before, 2), "clicks_per_day_now": round(after, 2), "clicks_change_per_day": round(after - before, 2) + 0.0, "clicks_change_pct": pct(after - before, before, 1),
               "from_same_searches": round(change("both"), 2) + 0.0, "from_other_searches": round(change("other"), 2) + 0.0, "from_unnamed_searches": round(change("unnamed"), 2) + 0.0,
               "same_searches": states["both"]["items"] if "both" in states else 0, "same_impressions_change_pct": None, "same_ctr_prev": None, "same_ctr_now": None, "same_position_prev": None, "same_position_now": None, "on_the_same_searches": ""}
        if all(shown):
            place = [rate("p", "both", period) / rate("k", "both", period) + 1 if states["both"][f"k_{period}"] else None for period in ("prev", "now")]
            ctr = [click / count for click, count in zip(clicks, shown)]
            # Search by search, because the average moves when a search low on the page is shown more and no search has changed.
            same = {name: states["both"][name] or 0 for name in ("shown_prev", "shown_now", "w", "w_prev", "w_now")}
            from_shown = same["shown_now"] / days["now"] - same["shown_prev"] / days["prev"]
            from_rate = change("both") - from_shown
            worse = None not in place and same["w"] > 0 and (same["w_now"] - same["w_prev"]) / same["w"]
            row.update(same_impressions_change_pct=pct(shown[1] - shown[0], shown[0], 1), same_ctr_prev=round(ctr[0], 4), same_ctr_now=round(ctr[1], 4), same_position_prev=round(place[0], 1) if place[0] is not None else None,
                       same_position_now=round(place[1], 1) if place[1] is not None else None)
            if abs(change("both")) >= .005:
                row["on_the_same_searches"] = (("more" if from_shown > 0 else "fewer") + " impressions" if abs(from_shown) >= abs(from_rate) else
                                               ("a lower" if from_rate < 0 else "a higher") + (" position" if worse is not False and (worse >= .5 if from_rate < 0 else worse <= -.5) else " click rate at about the same position" if None not in place else " click rate"))
        out.append(row)
    kept = []
    for level in ("device", "country", "country and device"):
        ordered = sorted((row for row in out if row["level"] == level), key=lambda row: (-max(row["clicks_per_day_prev"], row["clicks_per_day_now"]), row["value"]))
        kept += sorted(ordered[:most], key=lambda row: (row["clicks_change_per_day"], row["value"]))
    return kept, [f"for each device and country: what happened on the searches and pages that had impressions there in both periods, and what came from ones that were only in one of them. The {most} biggest of each kind are here",
                  "on_the_same_searches is what moved clicks most on those, worked out search by search. same_ctr and same_position are averages over all of them, so they also move when a search with a low position is shown more", "Discover and Google News have no searches, so this is about the pages that were shown there in both periods" if cfg.get("_search_type") in R.NO_QUERIES else "counted by page. " + NAMED_NOTE + ", apart from from_unnamed_searches and the totals", *said, *R.day_notes(ndays, a, b, excluded, URL)]


# ---------- the searches of each type ----------

LONG_WORDS, EACH = 5, 25


def types_sql(cfg, d, a, b, excluded, st):
    case = R.query_group_case(dict(cfg, query_groups={"types": I.query_types(cfg)}), d, "types")
    return (f"SELECT {case} AS query_type, query, url, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_position')} FROM {d.table(URL)} "
            f"WHERE {R._common(cfg, d, a, a, excluded, st)} AND {named(d)} GROUP BY 1, 2, 3 HAVING SUM(impressions) > 0")


def derive_types(raw, cfg, a, b, excluded, ndays):
    grouping, queries, name_of = I.query_types(cfg), {}, I.one_name(raw, cfg)
    for row in raw:
        one = queries.setdefault(row["query"], {"type": row["query_type"], "pages": {}, "sums": [0, 0, 0.0, 0]})
        page = one["pages"].setdefault(name_of(row["url"] or ""), [0, 0])
        for index, value in enumerate((row["clicks"], row["impressions"], row["position_sum"], R.placed(row))):
            one["sums"][index] += value or 0
        page[0], page[1] = page[0] + (row["impressions"] or 0), page[1] + (row["clicks"] or 0)
    if not queries:
        raise ValueError("no named queries in these dates")
    other, kinds = grouping.get("other", "other"), {}
    for query, one in queries.items():
        words = len(query.split())
        kind = "long" if one["type"] == other and words >= LONG_WORDS else one["type"]
        clicks, shown, spot, known = one["sums"]
        page = max(one["pages"], key=lambda name: (one["pages"][name], name))
        kinds.setdefault(kind, []).append({"query_type": kind, "query": query, "words": words, "clicks": clicks, "impressions": shown, "position": round(spot / known + 1, 1) if known else None, "page": page, "pages": len(one["pages"])})
    order, out, notes = [*grouping["order"], "long", other], [], []
    for kind in sorted(kinds, key=lambda name: (order.index(name) if name in order else 99, name)):
        rows = sorted(kinds[kind], key=lambda row: (-row["impressions"], row["query"]))
        out += rows[:EACH]
        notes.append(f"{kind}: {len(rows):,} search{'' if len(rows) == 1 else 'es'}, {sum(row['clicks'] for row in rows):,} clicks" + (f", the first {EACH} are here" if len(rows) > EACH else ""))
    return out, notes + [f"the first type that matches wins, in this order: {', '.join(grouping['order'])}. long is a search of {LONG_WORDS} words or more that has no other type. Change them with query_types in the config",
                         "page is the one with most impressions for that search", NAMED_NOTE]


# ---------- AI share next to clicks ----------

def groups_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT value AS url, {R._period_col(d, a)} AS period, SUM(ai_clicks) AS ai_clicks, SUM(all_clicks) AS clicks, SUM(ai_impressions) AS ai_impressions, SUM(all_impressions) AS impressions "
            f"FROM {d.table(AI)} WHERE {R._common(cfg, d, a, b, excluded, st)} AND dimension = 'page' AND all_impressions IS NOT NULL GROUP BY 1, 2")


def both_periods(ndays):
    days = ndays.get(AI, {})
    if not days.get("now") or not days.get("prev"):
        raise ValueError(f"a period has no AI search data (current {days.get('now', 0)} days, comparison {days.get('prev', 0)}); Google's data starts on {R.AI_FIRST_DAY}")
    return days


def derive_groups(raw, cfg, a, b, excluded, ndays):
    from .lists import segment_of
    days, groups, name_of = both_periods(ndays), {}, I.one_name(raw, cfg)
    for row in raw:
        cell = groups.setdefault(segment_of(cfg, row["url"]), {"now": [0] * 4, "prev": [0] * 4, "pages": set()})
        for index, name in enumerate(("ai_clicks", "clicks", "ai_impressions", "impressions")):
            cell[row["period"]][index] += row[name] or 0
        if row["period"] == "now" and row["ai_impressions"]:
            cell["pages"].add(name_of(row["url"]))
    out = []
    for group, cell in groups.items():
        now, prev, small = cell["now"], cell["prev"], min(cell["now"][3], cell["prev"][3]) < AI_FLOOR
        share = [pct(one[2], one[3]) for one in (prev, now)]
        out.append({"group": group, "pages_with_ai": len(cell["pages"]), "ai_impressions": now[2], "ai_impression_share_pct": share[1], "ai_impression_share_prev_pct": share[0],
                    "ai_impression_share_change_points": None if small else round(share[1] - share[0], 2) + 0.0, "ai_clicks": now[0], "ai_ctr": round(now[0] / now[2], 4) if now[2] else None,
                    "clicks_per_day_now": round(now[1] / days["now"], 2), "clicks_per_day_prev": round(prev[1] / days["prev"], 2), "ctr_now": round(now[1] / now[3], 4) if now[3] else None, "ctr_prev": round(prev[1] / prev[3], 4) if prev[3] else None})
    out.sort(key=lambda row: (-row["ai_impressions"], row["group"]))
    kind = cfg.get("_search_type", "WEB")
    return out, R.ai_none_note(sum(row["ai_impressions"] for row in out)) + ["your page groups by impressions in AI Overviews and AI Mode", "Google gives AI figures by page and never by search, so nothing can say which topics or questions they were for",
                 "ai_ctr is for AI impressions and ctr is for all of them, and an AI impression isn't the same as a normal one, so one being lower doesn't mean the page does worse", *R.ai_notes(ndays, [("now", a), ("prev", b)], excluded, kind)]


def ai_clicks_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT value AS url, {R._period_col(d, a)} AS period, SUM(all_clicks) AS clicks, SUM(ai_impressions) AS ai_impressions, SUM(all_impressions) AS impressions, 0 AS position_sum, 0 AS position_of, 0 AS position_all "
            f"FROM {d.table(AI)} WHERE {R._common(cfg, d, a, b, excluded, st)} AND dimension = 'page' AND all_impressions IS NOT NULL GROUP BY 1, 2\n UNION ALL \n"
            f"SELECT url, {R._period_col(d, a)} AS period, 0, 0, 0, SUM(sum_position), SUM(CASE WHEN sum_position IS NOT NULL THEN impressions ELSE 0 END), SUM(impressions) FROM {d.table(URL)} WHERE {R._common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2")


def ranks(values):
    """Ranks with ties sharing the middle one."""
    order, out, n = sorted(range(len(values)), key=values.__getitem__), [0.0] * len(values), 0
    while n < len(order):
        last = n
        while last + 1 < len(order) and values[order[last + 1]] == values[order[n]]:
            last += 1
        for index in order[n:last + 1]:
            out[index] = (n + last) / 2
        n = last + 1
    return out


def together(one, other, n=2000):
    """(rank correlation, how often a shuffle gives one as strong)."""
    one, other, size = ranks(one), ranks(other), len(one)
    middle = (size - 1) / 2
    one, other = [value - middle for value in one], [value - middle for value in other]
    scale = math.sqrt(sum(value * value for value in one) * sum(value * value for value in other))
    if not scale:
        return None, None
    observed, rng, hits = sum(x * y for x, y in zip(one, other)) / scale, random.Random(29), 0
    for _ in range(n):
        rng.shuffle(other)
        hits += abs(sum(x * y for x, y in zip(one, other)) / scale) >= abs(observed) - 1e-12
    return observed, (hits + 1) / (n + 1)


def together_said(linked, ctr, share):
    """What a link between the change in AI share and the change in CTR looked like. ctr and share are the changes in the three groups. CTR only
    fell or improved when it did so in all of them, and otherwise this says no more than which pages had the lower change."""
    where = "on pages where AI share grew more" if min(share) > 0 else "on pages where AI share rose more or fell less"
    if max(ctr) < 0:
        return f"CTR fell {'more' if linked < 0 else 'less'} {where}"
    if min(ctr) > 0:
        return f"CTR improved {'less' if linked < 0 else 'more'} {where}"
    return f"the change in CTR was {'lower' if linked < 0 else 'higher'} {where}"


def derive_ai_clicks(raw, cfg, a, b, excluded, ndays, least=30):
    days, pages, name_of = both_periods(ndays), {}, I.one_name(raw, cfg)
    for row in raw:
        if row["url"]:
            cell = pages.setdefault(name_of(row["url"]), {"now": [0] * 5, "prev": [0] * 5})[row["period"]]
            for index, name in enumerate(("clicks", "ai_impressions", "impressions", "position_sum", "position_of")):
                cell[index] += row[name] or 0
    fair = {url: cell for url, cell in pages.items() if min(cell["now"][2], cell["prev"][2]) >= AI_FLOOR and cell["prev"][0]}
    if len(fair) < least:
        raise ValueError(f"only {len(fair)} pages have clicks before and {AI_FLOOR} impressions in both periods, and this needs {least}. `run ai_groups` works with fewer")
    change = {url: cell["now"][1] / cell["now"][2] - cell["prev"][1] / cell["prev"][2] for url, cell in fair.items()}
    rate = {url: cell["now"][0] / cell["now"][2] - cell["prev"][0] / cell["prev"][2] for url, cell in fair.items()}
    ordered, out = sorted(fair, key=lambda url: (change[url], url)), []
    ctr_changes, share_changes = [], []
    cuts = [0, len(ordered) // 3, 2 * len(ordered) // 3, len(ordered)]
    for name, first, last in reversed(list(zip(("the third where AI share rose least or fell", "the third in the middle", "the third where AI share rose most"), cuts, cuts[1:]))):
        total = {period: [sum(column) for column in zip(*(fair[url][period] for url in ordered[first:last]))] for period in ("now", "prev")}
        now, prev = total["now"], total["prev"]
        place = lambda one: round(one[3] / one[4] + 1, 2) if one[4] else None
        ctr = now[0] / now[2], prev[0] / prev[2]
        ctr_changes.append(ctr[0] - ctr[1])
        share_changes.append(now[1] / now[2] - prev[1] / prev[2])
        out.append({"pages_in": name, "pages": last - first, "ai_share_prev_pct": pct(prev[1], prev[2]), "ai_share_now_pct": pct(now[1], now[2]), "clicks_per_day_prev": round(prev[0] / days["prev"], 2), "clicks_per_day_now": round(now[0] / days["now"], 2),
                    "clicks_change_pct": pct(now[0] / days["now"] - prev[0] / days["prev"], prev[0] / days["prev"], 1), "impressions_change_pct": pct(now[2] / days["now"] - prev[2] / days["prev"], prev[2] / days["prev"], 1), "ctr_prev": round(ctr[1], 4), "ctr_now": round(ctr[0], 4),
                    "ctr_change_pct": pct(ctr[0] - ctr[1], ctr[1], 1), "position_prev": place(prev), "position_now": place(now)})
    said = R.place_note([{"period": row["period"], "impressions": row.get("position_all"), "placed": row["position_of"]} for row in raw])
    linked, chance = together([change[url] for url in ordered], [rate[url] for url in ordered])
    verdict = "nothing to compare, because the change in one of them was the same on every page" if linked is None else (f"page by page, the change in AI share and the change in CTR have a rank correlation of {linked:+.2f} ({stats.p_text(chance)}): " +
              ("no link beyond chance" if chance >= .05 else together_said(linked, ctr_changes, share_changes)))
    kind = cfg.get("_search_type", "WEB")
    return out, [verdict, f"{len(fair)} pages with clicks before and {AI_FLOOR} impressions or more in both periods, in three groups by how their AI share changed. Read the position beside the CTR, because a page that also dropped has another reason",
                 "this can't show that AI Overviews took the clicks: Google shows them for some kinds of search more than others, and those can change for other reasons. There's no version of the same weeks without them", *said, *R.ai_notes(ndays, [("now", a), ("prev", b)], excluded, kind)]


R.REPORTS.update({
    "update_recovery": Report(recovery_sql, derive_recovery, "each Google update that started in your dates: how far clicks fell after it and how much has come back, by page group", plan=plan_recovery),
    "rising_topics": Report(rising_sql, derive_rising, "topics with more impressions in each of the last three times four weeks, with the same weeks last year and your position", plan=plan_rising, days=rising_days),
    "where_it_changed": Report(where_sql, derive_where, "every device and country: the change on the searches it had in both periods, on the others and what moved it", table=URL),
    "query_type_searches": Report(types_sql, derive_types, "the searches behind each query type, such as questions, comparisons and long ones, with the page they show", plan=lambda *asked: I.only_current(*asked), table=URL),
    "ai_groups": Report(groups_sql, derive_groups, "AI Overviews and AI Mode by page group: impressions, share, clicks and CTR (needs basic_ai_pull.py)", table=AI, days=R.ai_days_sql, local=True),
    "ai_and_clicks": Report(ai_clicks_sql, derive_ai_clicks, "whether CTR fell more on the pages where AI share rose more (needs basic_ai_pull.py)", table=AI, days=R.ai_days_sql, local=True),
})
CURRENT_ONLY = ("update_recovery", "rising_topics", "query_type_searches")
