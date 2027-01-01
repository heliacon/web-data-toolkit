"""Reports that follow the same searches from one period to the next. An average such as CTR or position moves when searches
come and go, even when nothing happened to the ones you keep, so these split each change into parts that add up to it.
They register themselves in reports.REPORTS and follow the same rules."""
from . import reports as R
from .measures import KEPT
from .reports import NAMED_NOTE, NO_QUERIES, SITE, URL, Report, named

SAME_PLACE = .5                                 # positions closer than this are the same place
PHONE, DESKTOP = "MOBILE", "DESKTOP"
WHEN = {"prev": "in the comparison", "now": "in the current period"}
STATES = (*KEPT, "new", "lost", "not named")


def source(search_type):
    """The table, its position column and what is followed. Discover and Google News have no queries, so there it's pages."""
    return (URL, "sum_position", "url", "url <> ''") if search_type in NO_QUERIES else (SITE, "sum_top_position", "query", None)


def cohorts_sql(cfg, d, a, b, excluded, st):
    """Sums for each group of searches: in both periods (by what happened to its position), new, lost and not named. own_c and own_p
    are what a search's own CTR and position did, in clicks and places times impressions a day: _whole for the search as a whole and
    _each device by device and country by country, because its CTR also changes when it's only shown to other people. With x and y
    impressions a day, a change in a rate counts for 2xy / (x + y) of them. That leaves the change in impressions at the rate of both
    periods together, and a period with hardly any impressions can't say much about a rate."""
    table, position, item, condition = source(st)
    now, where = R._period_col(d, a) + " = 'now'", R._common(cfg, d, a, b, excluded, st)
    side = {"now": now, "prev": f"NOT ({now})"}
    # k is the impressions with a known position. Where only some have one, the others count at the average of the ones that do.
    cell = lambda column, period, name: f"SUM(CASE WHEN {side[period]}{f' AND {position} IS NOT NULL' if name == 'k' else ''} THEN {column} ELSE {'NULL' if name == 'p' else 0} END)"
    added = ", ".join(f"SUM({name}_{period}) AS {name}_{period}" for name in ("c", "i", "p", "k") for period in ("prev", "now"))
    amount = lambda name, period: f"{name}_{period}" if name == "c" else f"(CASE WHEN k_{period} = i_{period} THEN p_{period} ELSE p_{period} * 1.0 * i_{period} / NULLIF(k_{period}, 0) END)"
    under = "NULLIF(i_prev * d_now + i_now * d_prev, 0)"
    own = lambda name: f"SUM(2.0 * ({amount(name, 'now')} * i_prev - {amount(name, 'prev')} * i_now) / {under})"
    days = "SELECT " + ", ".join(f"COUNT(DISTINCT CASE WHEN {side[period]} THEN data_date END) AS d_{period}" for period in side) + f" FROM {getattr(d, 'counted', d).table(table)} WHERE {where}"
    out = []
    for level, value in (("site", "'all'"), ("device", "COALESCE(device, '')"), ("country", "COALESCE(country, '')")):
        cells = (f"SELECT {value} AS value, CASE WHEN {condition or named(d)} THEN {item} END AS item, COALESCE(device, '') AS on_device, COALESCE(country, '') AS in_country, "
                 + ", ".join(f"{cell(column, period, name)} AS {name}_{period}" for column, name in zip(("clicks", "impressions", position, "impressions"), ("c", "i", "p", "k")) for period in ("prev", "now"))
                 + f" FROM {d.table(table)} WHERE {where} GROUP BY 1, 2, 3, 4")
        each = (f"SELECT value, item, MAX(d_prev) AS d_prev, MAX(d_now) AS d_now, {added}, {own('c')} AS own_c_each, {own('p')} AS own_p_each, SUM(CASE WHEN k_prev > 0 AND k_now > 0 THEN 2.0 * i_prev * i_now / {under} ELSE 0 END) AS shared "
                f"FROM ({cells}) cells CROSS JOIN ({days}) days GROUP BY 1, 2")
        state = (f"CASE WHEN item IS NULL THEN 'not named' WHEN i_prev = 0 THEN 'new' WHEN i_now = 0 THEN 'lost' WHEN own_p_each IS NULL OR shared = 0 THEN 'both' "
                 f"WHEN own_p_each <= -{SAME_PLACE} * shared THEN 'both, higher' WHEN own_p_each >= {SAME_PLACE} * shared THEN 'both, lower' ELSE 'both, same place' END")
        out.append(f"SELECT '{level}' AS level, value, {state} AS state, COUNT(*) AS items, {added}, "
                   + ", ".join(f"SUM(own_{name}_each) AS own_{name}_each, {own(name)} AS own_{name}_whole" for name in ("c", "p"))
                   + f" FROM ({each}) t WHERE i_prev + i_now > 0 GROUP BY 1, 2, 3")
    return "\n UNION ALL \n".join(out)


def _add(cells):
    return {name: (None if all(cell[name] is None for cell in cells) else sum(cell[name] or 0 for cell in cells)) for name in ("items", "c_prev", "c_now", "i_prev", "i_now", "p_prev", "p_now", "k_prev", "k_now")}


def _change(cell, days):
    """The change in clicks per day in three parts that add up to it: the impressions of the searches, their mix of devices and
    countries, and their click rates."""
    change = cell["c_now"] / days["now"] - cell["c_prev"] / days["prev"]
    whole, each = cell["own_c_whole"] or 0.0, cell["own_c_each"] or 0.0
    return change, change - whole, whole - each


def _parts(cell, name, own, whole, days):
    """What a group does to the average of the whole site, as (its own change, the change in its impressions). With i for
    impressions a day and r for the CTR or position, the change of an average is exactly the sum over the searches of
    (i that both periods share x change in r + change in i x (r of both periods - the site's mean r)) / the site's mean i. So a search that nothing happened to
    has no part in it, whatever comes and goes around it."""
    daily = lambda one, column: [(one[f"{column}_{period}"] or 0) / days[period] for period in ("prev", "now")]
    (shown, sums), (all_shown, all_sums) = ([daily(one, "i"), daily(one, name)] for one in (cell, whole))
    average, per_day = sum(total / count for total, count in zip(all_sums, all_shown)) / 2, sum(all_shown) / 2
    return own / per_day, (sums[1] - sums[0] - own - average * (shown[1] - shown[0])) / per_day


def _rate(part, whole):
    return part / whole if whole and part is not None else None


def _row(level, value, state, cell, days, parts):
    change, from_impressions, from_mix = parts
    ctr, position = ([_rate(cell[f"{name}_{period}"], cell[f"{under}_{period}"]) for period in ("prev", "now")] for name, under in (("c", "i"), ("p", "k")))
    total, by_impressions, by_mix = (round(part, 2) + 0.0 for part in (change, from_impressions, from_mix))
    return {"level": level, "value": value, "state": state, "items": cell["items"],
            "clicks_per_day_prev": round(cell["c_prev"] / days["prev"], 2), "clicks_per_day_now": round(cell["c_now"] / days["now"], 2), "clicks_change_per_day": total,
            "from_impressions": by_impressions, "from_device_country": by_mix, "from_click_rate": round(total - by_impressions - by_mix, 2) + 0.0,
            "impressions_per_day_prev": round(cell["i_prev"] / days["prev"], 1), "impressions_per_day_now": round(cell["i_now"] / days["now"], 1),
            "impressions_change_per_day": round(cell["i_now"] / days["now"] - cell["i_prev"] / days["prev"], 1) + 0.0,
            "ctr_prev": None if ctr[0] is None else round(ctr[0], 4), "ctr_now": None if ctr[1] is None else round(ctr[1], 4),
            "position_prev": None if position[0] is None else round(position[0] + 1, 2), "position_now": None if position[1] is None else round(position[1] + 1, 2)}


def derive_cohorts(raw, cfg, a, b, excluded, ndays):
    table, _position, item, _condition = source(cfg.get("_search_type"))
    days = ndays.get(table, {})
    if not days.get("now") or not days.get("prev"):
        raise ValueError(f"a period has no days with data (current {days.get('now', 0)}, comparison {days.get('prev', 0)}); check the dates and exclusions")
    groups = {}
    for row in raw:
        groups.setdefault((row["level"], row["value"]), {})[row["state"]] = row
    site = groups.get(("site", "all"), {})
    whole = _add(site.values()) if site else {}
    if not whole.get("i_prev") or not whole.get("i_now"):
        raise ValueError("a period has no impressions")
    short = [(period, whole[f"k_{period}"] / whole[f"i_{period}"]) for period in ("prev", "now") if whole[f"k_{period}"] < whole[f"i_{period}"]] if any(whole[f"k_{period}"] for period in ("prev", "now")) else []
    out = []
    for (level, value), states in sorted(groups.items(), key=lambda entry: (("site", "device", "country").index(entry[0][0]), -sum(cell["i_now"] + cell["i_prev"] for cell in entry[1].values()), entry[0][1])):
        ordered = [(state, states[state]) for state in STATES if state in states]
        cell, parts = _add(states.values()), [_change(one, days) for _state, one in ordered]
        total = _row(level, value, "all", cell, days, [sum(part[index] for part in parts) for index in range(3)])
        lines = [_row(level, value, state, one, days, part) for (state, one), part in zip(ordered, parts)] if level != "country" else []
        if level == "site":
            for name, column, scale in (("c", "ctr_points", 100), ("p", "position", 1)):
                if whole[f"{name}_prev"] is None or whole[f"{name}_now"] is None or name == "p" and short:
                    continue
                found = []
                for _state, one in ordered:
                    (own, _mix), (together, mix) = (_parts(one, name, one[f"own_{name}_{how}"] or 0.0, whole, days) for how in ("each", "whole"))
                    found.append((own, together - own, mix))
                for row, split in [*zip(lines, found), (total, [sum(part) for part in zip(*found)])]:
                    row[f"{column}_own"], row[f"{column}_from_device_country"], row[f"{column}_from_mix"] = (round(part * scale, 3) + 0.0 for part in split)
        else:                                               # what this device or country does to the CTR of the whole site
            rates = [_rate(cell[f"c_{period}"], cell[f"i_{period}"]) for period in ("prev", "now")]
            shown = [cell[f"i_{period}"] / days[period] for period in ("prev", "now")]
            own = 0.0 if None in rates else (rates[1] - rates[0]) * 2 * shown[0] * shown[1] / sum(shown)
            total["ctr_points_own"], total["ctr_points_from_mix"] = (round(100 * part, 3) + 0.0 for part in _parts(cell, "c", own, whole, days))
        out += [total, *lines]
    what = "pages" if item == "url" else "searches"
    return out, [*([f"CHECK: {' and '.join(f'{min(99.9, round(100 * part, 1)):g}% of the impressions {WHEN[period]}' for period, part in short)} have a position in your data, so the average positions are only for those and the change in position isn't split"] if short else []),
                 f"new and lost {what} had impressions in one of the two periods only. A rare one can come and go by chance and so can one Google stops naming",
                 ("" if what == "pages" else f"both, same place: the average position moved by less than {SAME_PLACE:g} on the same device and in the same country. ")
                 + "from_impressions values each change in impressions at the click rate of both periods together, from_device_country is a shift to devices or countries with another click rate and the rest is from_click_rate",
                 "ctr_points and position: own is what happened within the group on the same device and in the same country, from_device_country is a shift between those and from_mix is its impressions going up or down, which moves an average that it's better or worse than. The groups of the site add up to its whole change",
                 *R.day_notes(ndays, a, b, excluded, table)]


def daily_devices(cfg, d, a, b, excluded, st):
    """From the table that query_cohorts reads, so that its parts add up to these totals."""
    table, position, _item, _condition = source(st)
    return (f"SELECT {d.day_text()} AS day, {R._period_col(d, a)} AS period, COALESCE(device, '') AS device, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions(position)} "
            f"FROM {d.table(table)} WHERE {R._common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2, 3 ORDER BY 1")


def on_both_sql(cfg, d, a, b, excluded, st):
    """The searches and pages that phone and desktop both had in both periods, so that the two devices are compared on the same things."""
    now = R._period_col(d, a) + " = 'now'"
    cells = [(device, period) for device in (PHONE, DESKTOP) for period in ("prev", "now")]
    column = lambda name, device, period: f"{name}_{device.lower()}_{period}"
    each = ", ".join(f"SUM(CASE WHEN device = '{device}' AND {now if period == 'now' else f'NOT ({now})'}{' AND sum_position IS NOT NULL' if name == 'k' else ''} THEN {source_column} ELSE 0 END) AS {column(name, device, period)}"
                     for device, period in cells for name, source_column in (("c", "clicks"), ("i", "impressions"), ("p", "sum_position"), ("k", "impressions")))
    return (f"SELECT 'all' AS value, COUNT(*) AS items, " + ", ".join(f"SUM({column(name, *cell)}) AS {column(name, *cell)}" for cell in cells for name in "cipk")
            + f" FROM (SELECT query, url, {each} FROM {d.table(URL)} WHERE {R._common(cfg, d, a, b, excluded, st)} AND {named(d)} GROUP BY 1, 2) t WHERE "
            + " AND ".join(f"{column('i', *cell)} > 0" for cell in cells))


def derive_on_both(raw, cfg, a, b, excluded, ndays):
    days = ndays.get(URL, {})
    if not days.get("now") or not days.get("prev"):
        raise ValueError(f"a period has no days with data (current {days.get('now', 0)}, comparison {days.get('prev', 0)}); check the dates and exclusions")
    if not raw or not raw[0]["items"]:
        raise ValueError("no search and page had impressions on phone and desktop in both periods, so there's nothing to compare")
    out = []
    for device in (PHONE, DESKTOP):
        cell = {f"{name}_{period}": raw[0][f"{name}_{device.lower()}_{period}"] for name in "cipk" for period in ("prev", "now")}
        row = _row("same searches and pages", device, "all", dict(cell, items=raw[0]["items"]), days, (cell["c_now"] / days["now"] - cell["c_prev"] / days["prev"], 0, 0))
        out.append({name: value for name, value in row.items() if name not in ("state", "from_impressions", "from_device_country", "from_click_rate")})
    short = [f"{device} {WHEN[period]}" for device in (PHONE, DESKTOP) for period in ("prev", "now") if raw[0][f"k_{device.lower()}_{period}"] < raw[0][f"i_{device.lower()}_{period}"]]
    return out, [*([f"CHECK: some impressions have no position in your data ({', '.join(short)}), and the average positions are only for the others"] if short else []), "only the searches and pages that had impressions on phone and on desktop in both periods; items is how many", NAMED_NOTE, *R.day_notes(ndays, a, b, excluded, URL)]


R.REPORTS.update({
    "query_cohorts": Report(cohorts_sql, derive_cohorts, "searches you had in both periods, new ones and lost ones, and what each group did to clicks, impressions, CTR and position"),
    "daily_devices": Report(daily_devices, lambda raw, cfg, a, b, excluded, ndays: ([dict(row, day=str(row["day"])[:10]) for row in raw], R.day_notes(ndays, a, b, excluded, source(cfg.get("_search_type"))[0])), "daily clicks, impressions and position by device for both periods (input for the tests in explain_metrics)"),
    "same_on_devices": Report(on_both_sql, derive_on_both, "phone against desktop on the searches and pages that both had in both periods", table=URL),
})
