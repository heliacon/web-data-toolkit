"""Ranking history: how many searches are in each band of positions, which ones entered or left the top 3 and 10, and a watchlist.
Every position is Search Console's average for the times you were shown. A search with no impressions has no known position, so it's
never counted as a fall. The reports register themselves in reports.REPORTS and follow the same rules."""
import datetime as dt

from . import reports as R
from .reports import NAMED_NOTE, NO_QUERIES, SITE, Report, named

D = dt.date.fromisoformat
# name, the last place in it. An average position belongs to the nearest place, so 3.4 is in the top 3 and 3.6 isn't.
BANDS = (("1", 1), ("2_3", 3), ("4_10", 10), ("11_20", 20), ("21_50", 50), ("51_up", None))
MOVED = .5                                      # a search has to move this far to enter or leave, or it only sits on the line
NO_PLACE = "unknown"
LEAST = 10                                      # impressions in a week or period before its position is worth quoting
SHOWN, LISTED, RECENT = 25, 100, 4
AVERAGES = "positions are Search Console's averages for the times you were shown, rounded to the nearest place for the bands, and not a rank that somebody checked"
UNKNOWN = "a search with no impressions has no known position. It isn't counted as a fall"


def where(cfg, d, a, b, excluded, st):
    return R._common(cfg, d, a, b, excluded, st) + f" AND {named(d)}"


def only(cfg):
    return " for " + " and ".join(cfg["_part"].values()) if cfg.get("_part") else ""


def has_positions(opts):
    if opts.get("search_type") in NO_QUERIES:
        raise ValueError("Discover and Google News have no positions")


def plan_weeks(cfg, start, end, compare, opts):
    """Whole weeks from Monday to Sunday, because half a week has fewer searches in it."""
    has_positions(opts)
    first, last = D(start), D(end)
    if last < first:
        raise ValueError("end is before start")
    first, last = first + dt.timedelta(days=-first.weekday() % 7), last - dt.timedelta(days=(last.weekday() + 1) % 7)
    if (last - first).days < 13:
        raise ValueError("this needs two whole weeks or more, from Monday to Sunday")
    return [("", (first, last), (first, last))]


def plan_changes(cfg, start, end, compare, opts):
    has_positions(opts)
    return R.plan_single(cfg, start, end, compare, opts)


def bands_sql(cfg, d, a, b, excluded, st):
    """The searches in each band by week, for all of them and for the ones that were there every week."""
    every, week = f"FROM {d.table(SITE)} WHERE {where(cfg, d, a, a, excluded, st)} AND impressions > 0", d.day_text(d.week())
    rows = f"{every} AND sum_top_position IS NOT NULL"
    weekly = f"SELECT query, {week} AS week_start, SUM(sum_top_position) * 1.0 / SUM(CASE WHEN sum_top_position IS NOT NULL THEN impressions END) + 1 AS place {every} GROUP BY 1, 2"
    days = f"SELECT {week} AS week_start, COUNT(DISTINCT data_date) AS days FROM {getattr(d, 'counted', d).table(SITE)} WHERE {R._common(cfg, d, a, a, excluded, st)} GROUP BY 1"
    full = f"{week} IN (SELECT week_start FROM ({days}) counted WHERE days = (SELECT MAX(days) FROM ({days}) longest))"           # a short week misses searches that were there
    always = f"SELECT query FROM (SELECT DISTINCT query, {week} AS week_start {rows} AND {full}) seen GROUP BY query HAVING COUNT(*) = (SELECT COUNT(DISTINCT {week}) {rows} AND {full})"
    band = f"CASE WHEN place IS NULL THEN '{NO_PLACE}' " + " ".join(f"WHEN place < {last + .5} THEN '{name}'" for name, last in BANDS if last) + f" ELSE '{BANDS[-1][0]}' END"
    return (f"SELECT week_start, {band} AS band, COUNT(*) AS searches, SUM(CASE WHEN always.query IS NULL THEN 0 ELSE 1 END) AS same "
            f"FROM ({weekly}) weekly LEFT JOIN ({always}) always ON always.query = weekly.query GROUP BY 1, 2")


def week_days(cfg, d, a, b, excluded, st):
    return (f"SELECT '{SITE}' AS source_table, {d.day_text(d.week())} AS period, COUNT(DISTINCT data_date) AS days FROM {d.table(SITE)} "
            f"WHERE {R._common(cfg, d, a, a, excluded, st)} GROUP BY 2")


def short_weeks(a, days):
    """A note for the weeks without seven days of data."""
    weeks = [str(a[0] + dt.timedelta(days=7 * n)) for n in range(((a[1] - a[0]).days + 1) // 7)]
    short = [week for week in weeks if days.get(week, 0) < 7]
    listed = ", ".join(short[:5]) + (f" and {len(short) - 5} more" if len(short) > 5 else "")
    return weeks, [f"not all seven days have data in the weeks of {listed}, and fewer days means fewer searches"] if short else []


def derive_bands(raw, cfg, a, b, excluded, ndays):
    days = {str(week)[:10]: count for week, count in ndays.get(SITE, {}).items()}
    if not raw:
        raise ValueError(f"no named searches{only(cfg)} in these weeks")
    weeks, notes = short_weeks(a, days)
    found = {}
    for row in raw:
        found.setdefault(str(row["week_start"])[:10], {})[row["band"]] = (row["searches"], row["same"])
    out, most = [], max(days.values(), default=0)
    unknown = {week: bands.pop(NO_PLACE)[0] for week, bands in found.items() if NO_PLACE in bands}
    if unknown:
        worst = max(unknown, key=lambda week: (unknown[week], week))
        notes.append(f"CHECK: {sum(unknown.values()):,} time{'' if sum(unknown.values()) == 1 else 's'} a search with impressions has no known position in your data, so it's in no band that week. The most is {unknown[worst]:,} in the week of {worst}")
        found = {week: bands for week, bands in found.items() if bands}
    empty = [week for week in weeks if week not in found]
    if empty:
        notes.append(f"no named searches{only(cfg)} in the weeks of {', '.join(empty[:5])}" + (f" and {len(empty) - 5} more" if len(empty) > 5 else "") + ", so those weeks aren't in the list")
    for week in weeks:
        if week not in found:
            continue
        row = {"week_start": week, "days": days.get(week, 0)}
        for index, group in enumerate(("searches", "same")):
            if group == "same" and row["days"] < most:
                row.update(dict.fromkeys(["same", *(f"same_{name}" for name, _last in BANDS), "same_top_3_pct", "same_top_10_pct"]))
                continue
            count = {name: found[week].get(name, (0, 0))[index] for name, _last in BANDS}
            total = sum(count.values())
            row[group] = total
            row.update({f"{group}_{name}": count[name] for name in count})
            for line, inside in ((3, ("1", "2_3")), (10, ("1", "2_3", "4_10"))):
                row[f"{group}_top_{line}_pct"] = round(100 * sum(count[name] for name in inside) / total, 1) if total else None
        out.append(row)
    same = next((row["same"] for row in out if row["same"] is not None), 0)
    return out, [AVERAGES, f"searches is every search with {'a known position' if unknown else 'impressions'} that week. same is the {same:,} that had impressions in every week with the most days of data, so a change there isn't new searches coming in",
                 "a search that disappeared isn't in same, so check that searches isn't falling too", UNKNOWN, *notes, NAMED_NOTE]


def changes_sql(cfg, d, a, b, excluded, st):
    now = R._period_col(d, a) + " = 'now'"
    sums = ", ".join(f"SUM(CASE WHEN {now if period == 'now' else f'NOT ({now})'}{' AND sum_top_position IS NOT NULL' if name == 'k' else ''} THEN {column} ELSE 0 END) AS {name}_{period}"
                     for column, name in (("clicks", "c"), ("impressions", "i"), ("sum_top_position", "p"), ("impressions", "k")) for period in ("prev", "now"))          # k: the impressions with a known position
    return (f"WITH q AS (SELECT query, {sums} FROM {d.table(SITE)} WHERE {where(cfg, d, a, b, excluded, st)} GROUP BY 1) "
            f"SELECT 'both' AS state, q.*, 1 AS searches FROM q WHERE k_prev >= {LEAST} AND k_now >= {LEAST} "
            f"UNION ALL SELECT CASE WHEN i_prev = 0 THEN 'only now' WHEN i_now = 0 THEN 'only before' WHEN i_prev >= {LEAST} AND i_now >= {LEAST} THEN 'no position' ELSE 'too few' END, '', 0, 0, 0, 0, 0.0, 0.0, 0, 0, COUNT(*) FROM q "
            f"WHERE (k_prev < {LEAST} OR k_now < {LEAST}) AND i_prev + i_now > 0 GROUP BY 1")


def crossed(before, now, line):
    """entered or left when the average went over the line and moved far enough to mean it."""
    was, is_now = before < line + .5, now < line + .5
    return "" if was == is_now or abs(now - before) < MOVED else "entered" if is_now else "left"


def derive_changes(raw, cfg, a, b, excluded, ndays):
    days = ndays.get(SITE, {})
    if not days.get("now") or not days.get("prev"):
        raise ValueError(f"a period has no days with data (current {days.get('now', 0)}, comparison {days.get('prev', 0)}); check the dates and exclusions")
    out, count_of = [], dict.fromkeys(("both", "only now", "only before", "too few", "no position"), 0)
    for row in raw:
        count_of[row["state"]] += row["searches"]
        if row["state"] != "both":
            continue
        before, now = (row[f"p_{period}"] / row[f"k_{period}"] + 1 for period in ("prev", "now"))
        top = {line: crossed(before, now, line) for line in (3, 10)}
        if any(top.values()):
            out.append({"query": row["query"], "top_3": top[3], "top_10": top[10], "position_prev": round(before, 1), "position_now": round(now, 1),
                        **{f"{word}_per_day_{period}": round(row[f"{name}_{period}"] / days[period], 2) for name, word in (("i", "impressions"), ("c", "clicks")) for period in ("prev", "now")}})
    if not count_of["both"] and count_of["no position"]:
        raise ValueError(f"{count_of['no position']:,} named search{'' if count_of['no position'] == 1 else 'es'}{only(cfg)} had {LEAST} impressions or more in both periods, and none has a known position for {LEAST} of them in both")
    if not count_of["both"]:
        raise ValueError(f"no named search{only(cfg)} has {LEAST} impressions or more in both periods")
    out.sort(key=lambda row: (-row["impressions_per_day_prev"] - row["impressions_per_day_now"], row["query"]))
    count = lambda line, way: sum(row[f"top_{line}"] == way for row in out)
    return out[:LISTED], [f"of {count_of['both']:,} searches with {LEAST} impressions or more in both periods, {count(3, 'entered'):,} entered the top 3 and {count(3, 'left'):,} left it, and {count(10, 'entered'):,} entered the top 10 and {count(10, 'left'):,} left it",
                          AVERAGES, f"a search has to move {MOVED} places or more to count, or one that sits on the line would come and go",
                          f"{UNKNOWN}. {count_of['only now']:,} were only there in the current period and {count_of['only before']:,} only in the earlier one. Another {count_of['too few']:,} had under {LEAST} impressions in one of them, so their position can't be compared. None of those are in the list",
                          *([f"CHECK: {count_of['no position']:,} more had {LEAST} impressions or more in both and no known position for {LEAST} of them, so they can't be compared"] if count_of["no position"] else []),
                          *([f"the {LISTED} with the most impressions are listed"] if len(out) > LISTED else []), NAMED_NOTE, *R.day_notes(ndays, a, b, excluded, SITE)]


def watched(cfg):
    """The watchlist as Search Console writes its queries: lower case with single spaces and no doubles."""
    return list(dict.fromkeys(" ".join(query.lower().split()) for query in cfg.get("watchlist") or [] if query.strip()))


def history_sql(cfg, d, a, b, excluded, st):
    rows = f"FROM {d.table(SITE)} WHERE {where(cfg, d, a, a, excluded, st)} AND impressions > 0"
    chosen = ", ".join(d.string(query) for query in watched(cfg)) or f"SELECT query FROM (SELECT query, SUM(impressions) AS shown {rows} GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT {SHOWN}) most"
    return (f"SELECT query, {d.day_text(d.week())} AS week_start, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_top_position')} "
            f"{rows} AND query IN ({chosen}) GROUP BY 1, 2")


def derive_history(raw, cfg, a, b, excluded, ndays):
    days = {str(week)[:10]: count for week, count in ndays.get(SITE, {}).items()}
    weeks, notes = short_weeks(a, days)
    found, measured = {query: {} for query in watched(cfg)}, any(days.values())
    if not measured:
        notes = ["CHECK: there's no data at all in these weeks, so the figures are left empty"]
    for row in raw:
        found.setdefault(row["query"], {})[str(row["week_start"])[:10]] = row
    if not raw and not found:
        raise ValueError(f"no named searches{only(cfg)} in these weeks")

    def average(held, chosen):
        rows = [held[week] for week in chosen if week in held]
        shown = sum(R.placed(row) for row in rows)
        return sum(row["position_sum"] or 0 for row in rows) / shown + 1 if shown >= LEAST else None

    out = []
    for query, held in found.items():
        by_week = {week: average(held, [week]) for week in weeks}
        known = [week for week in weeks if by_week[week] is not None]
        best = min(known, key=lambda week: (round(by_week[week], 1), week)) if known else None
        steps = [abs(by_week[later] - by_week[earlier]) for earlier, later in zip(weeks, weeks[1:]) if by_week[earlier] is not None and by_week[later] is not None]
        latest, before, first = average(held, weeks[-RECENT:]), *((average(held, weeks[-2 * RECENT:-RECENT]), average(held, weeks[:RECENT])) if len(weeks) >= 2 * RECENT else (None, None))
        tidy = lambda value: None if value is None else round(value, 1)
        out.append({"query": query, "position_first_4_weeks": tidy(first), "position_last_4_weeks": tidy(latest), "position_4_weeks_before": tidy(before), "places_gained": None if latest is None or before is None else round(tidy(before) - tidy(latest), 1) + 0.0,
                    "best_position": tidy(by_week[best]) if best else None, "best_week": best, "volatility": round(sum(steps) / len(steps), 2) if steps else None,
                    "weeks_seen": len(held) if measured else None, "weeks": len(weeks), "last_seen": max(held) if held else None, "clicks": sum(row["clicks"] or 0 for row in held.values()) if measured else None, "impressions": sum(row["impressions"] for row in held.values()) if measured else None,
                    "by_week": " ".join("-" if value is None else f"{value:.1f}" for value in by_week.values())})
    if not watched(cfg):
        out.sort(key=lambda row: (-row["impressions"], row["query"]))
    return out, [*(notes if not measured else []), AVERAGES, f"best_position is the best week and volatility is how many places the average moves from one week to the next. A week needs {LEAST} impressions to count and by_week has a dash when it doesn't",
                 "places_gained is the last 4 weeks against the 4 before them, and a minus means it went down. Compare position_first_4_weeks for the whole time",
                 *([f"there are fewer than {2 * RECENT} whole weeks, so there are no earlier 4 weeks to compare with"] if len(weeks) < 2 * RECENT else []), UNKNOWN,
                 *([] if watched(cfg) else [f"there's no watchlist in the config, so these are the {SHOWN} searches with the most impressions"]), *(notes if measured else []), NAMED_NOTE]


R.REPORTS.update({
    "ranking_bands": Report(bands_sql, derive_bands, "searches by week in positions 1, 2-3, 4-10, 11-20, 21-50 and 51 or more, for all of them and for the ones there every week", plan=plan_weeks, days=week_days),
    "ranking_changes": Report(changes_sql, derive_changes, "searches that entered or left the top 3 and the top 10 between two periods", plan=plan_changes),
    "query_ranking": Report(history_sql, derive_history, "your watchlist, or the biggest searches: latest and best average position, volatility and the position each week", plan=plan_weeks, days=week_days),
})
CURRENT_ONLY = ("ranking_bands", "query_ranking")
