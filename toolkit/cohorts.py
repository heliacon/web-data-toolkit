"""Reports that follow the same searches from one period to the next. An average such as CTR or position moves when searches
come and go, even when nothing happened to the ones you keep, so these split each change into parts that add up to it.
They register themselves in reports.REPORTS and follow the same rules."""
from . import reports as R
from .measures import KEPT
from .reports import SITE, URL, Report, named

SAME_PLACE = .5                                 # positions closer than this are the same place
PHONE, DESKTOP = "MOBILE", "DESKTOP"
STATES = (*KEPT, "new", "lost", "not named")
NO_QUERIES = ("DISCOVER", "GOOGLE_NEWS")
NAMED_NOTE = "only queries that Google names are in here"


def source(search_type):
    """The table, its position column and what is followed. Discover and Google News have no queries, so there it's pages."""
    return (URL, "sum_position", "url", "url <> ''") if search_type in NO_QUERIES else (SITE, "sum_top_position", "query", None)


def cohorts_sql(cfg, d, a, b, excluded, st):
    """Sums for each group of searches: in both periods (by what happened to its position), new, lost and not named. A search is
    compared with itself on the same device and in the same country, because its CTR and position also change when it's only shown to
    other people. The crossed sums are what one period would have had at the other one's click rates and positions: _at_ for the
    search as a whole and _in_ device by device and country by country. A device or country that's only there in one period keeps its own."""
    table, position, item, condition = source(st)
    now, where = R._period_col(d, a) + " = 'now'", R._common(cfg, d, a, b, excluded, st)
    cell = lambda column, period: f"SUM(CASE WHEN {now if period == 'now' else f'NOT ({now})'} THEN {column} ELSE {'NULL' if column == position else 0} END)"
    sums = [(name, period) for name in ("c", "i", "p") for period in ("prev", "now")]
    crossed = [(name, here, there) for name in ("c", "p") for here, there in (("now", "prev"), ("prev", "now"))]
    added = ", ".join(f"SUM({name}_{period}) AS {name}_{period}" for name, period in sums)
    out = []
    for level, value in (("site", "'all'"), ("device", "COALESCE(device, '')"), ("country", "COALESCE(country, '')")):
        cells = (f"SELECT {value} AS value, CASE WHEN {condition or named(d)} THEN {item} END AS item, COALESCE(device, '') AS on_device, COALESCE(country, '') AS in_country, "
                 + ", ".join(f"{cell(column, period)} AS {name}_{period}" for column, name in zip(("clicks", "impressions", position), ("c", "i", "p")) for period in ("prev", "now"))
                 + f" FROM {d.table(table)} WHERE {where} GROUP BY 1, 2, 3, 4")
        each = (f"SELECT value, item, {added}, SUM(CASE WHEN i_prev > 0 AND i_now > 0 THEN i_prev + i_now ELSE 0 END) AS i_shared, "
                + ", ".join(f"SUM(CASE WHEN i_{there} = 0 THEN {name}_{here} ELSE i_{here} * 1.0 * {name}_{there} / i_{there} END) AS {name}_{there}_in_{here}" for name, here, there in crossed)
                + f" FROM ({cells}) cells GROUP BY 1, 2")
        moved = "(p_now_in_prev - p_prev + p_now - p_prev_in_now) * 1.0 / NULLIF(i_shared, 0)"
        state = (f"CASE WHEN item IS NULL THEN 'not named' WHEN i_prev = 0 THEN 'new' WHEN i_now = 0 THEN 'lost' WHEN p_prev IS NULL OR p_now IS NULL THEN 'both' "
                 f"WHEN {moved} <= -{SAME_PLACE} THEN 'both, higher' WHEN {moved} >= {SAME_PLACE} THEN 'both, lower' ELSE 'both, same place' END")
        out.append(f"SELECT '{level}' AS level, value, {state} AS state, COUNT(*) AS items, {added}, "
                   + ", ".join(f"SUM(i_{here} * 1.0 * {name}_{there} / NULLIF(i_{there}, 0)) AS {name}_{there}_at_{here}, SUM({name}_{there}_in_{here}) AS {name}_{there}_in_{here}" for name, here, there in crossed)
                   + f" FROM ({each}) t WHERE i_prev + i_now > 0 GROUP BY 1, 2, 3")
    return "\n UNION ALL \n".join(out)


def _add(cells):
    return {name: (None if all(cell[name] is None for cell in cells) else sum(cell[name] or 0 for cell in cells)) for name in ("items", "c_prev", "c_now", "i_prev", "i_now", "p_prev", "p_now")}


def _change(cell, days, state):
    """The change in clicks per day in three parts that add up to it: the impressions of the searches, their mix of devices and
    countries, and their click rates. A change in impressions is worth the average of the two periods' click rates."""
    prev, now = cell["c_prev"] / days["prev"], cell["c_now"] / days["now"]
    if not cell["i_prev"] or not cell["i_now"]:             # it was only there in one of the periods
        return now - prev, now - prev, 0.0
    impressions, both = (((cell[f"c_prev_{how}_now"] or 0) / days["now"] - prev + now - (cell[f"c_now_{how}_prev"] or 0) / days["prev"]) / 2 for how in ("at", "in"))
    return now - prev, impressions, both - impressions


def _own(cell, name, days, how="in"):
    """A group's own change: each search's change in CTR or position times its average impressions a day, device by device and
    country by country (how is "in") or for the search as a whole ("at"). One that was only there in one of the periods has none."""
    if not cell["i_prev"] or not cell["i_now"] or cell[f"{name}_prev"] is None or cell[f"{name}_now"] is None:
        return 0.0
    return (((cell[f"{name}_now_{how}_prev"] or 0) - cell[f"{name}_prev"]) / days["prev"] + (cell[f"{name}_now"] - (cell[f"{name}_prev_{how}_now"] or 0)) / days["now"]) / 2


def _parts(cell, name, own, whole, days):
    """What a group does to the average of the whole site, as (its own change, the change in its impressions). With i for
    impressions a day and r for the CTR or position, the change of an average is exactly the sum over the searches of
    (mean i x change in r + change in i x (mean r - the site's mean r)) / the site's mean i. So a search that nothing happened to
    has no part in it, whatever comes and goes around it."""
    daily = lambda one, column: [(one[f"{column}_{period}"] or 0) / days[period] for period in ("prev", "now")]
    (shown, sums), (all_shown, all_sums) = ([daily(one, "i"), daily(one, name)] for one in (cell, whole))
    average, per_day = sum(total / count for total, count in zip(all_sums, all_shown)) / 2, sum(all_shown) / 2
    return own / per_day, (sums[1] - sums[0] - own - average * (shown[1] - shown[0])) / per_day


def _rate(part, whole):
    return part / whole if whole and part is not None else None


def _row(level, value, state, cell, days, parts):
    change, from_impressions, from_mix = parts
    ctr, position = ([_rate(cell[f"{name}_{period}"], cell[f"i_{period}"]) for period in ("prev", "now")] for name in ("c", "p"))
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
    out = []
    for (level, value), states in sorted(groups.items(), key=lambda entry: (("site", "device", "country").index(entry[0][0]), -sum(cell["i_now"] + cell["i_prev"] for cell in entry[1].values()), entry[0][1])):
        ordered = [(state, states[state]) for state in STATES if state in states]
        cell, parts = _add(states.values()), [_change(one, days, state) for state, one in ordered]
        total = _row(level, value, "all", cell, days, [sum(part[index] for part in parts) for index in range(3)])
        lines = [_row(level, value, state, one, days, part) for (state, one), part in zip(ordered, parts)] if level != "country" else []
        if level == "site":
            for name, column, scale in (("c", "ctr_points", 100), ("p", "position", 1)):
                if whole[f"{name}_prev"] is None or whole[f"{name}_now"] is None:
                    continue
                found = []
                for _state, one in ordered:
                    (own, _mix), (together, mix) = (_parts(one, name, _own(one, name, days, how), whole, days) for how in ("in", "at"))
                    found.append((own, together - own, mix))
                for row, split in [*zip(lines, found), (total, [sum(part) for part in zip(*found)])]:
                    row[f"{column}_own"], row[f"{column}_from_device_country"], row[f"{column}_from_mix"] = (round(part * scale, 3) + 0.0 for part in split)
        else:                                               # what this device or country does to the CTR of the whole site
            rates = [_rate(cell[f"c_{period}"], cell[f"i_{period}"]) for period in ("prev", "now")]
            own = 0.0 if None in rates else (rates[1] - rates[0]) * sum(cell[f"i_{period}"] / days[period] for period in ("prev", "now")) / 2
            total["ctr_points_own"], total["ctr_points_from_mix"] = (round(100 * part, 3) + 0.0 for part in _parts(cell, "c", own, whole, days))
        out += [total, *lines]
    what = "pages" if item == "url" else "searches"
    return out, [f"new and lost {what} had impressions in one of the two periods only. A rare one can come and go by chance and so can one Google stops naming",
                 ("" if what == "pages" else f"both, same place: the average position moved by less than {SAME_PLACE:g} on the same device and in the same country. ")
                 + "from_impressions values each change in impressions at the average of the two click rates, from_device_country is a shift to devices or countries with another click rate and the rest is from_click_rate",
                 "ctr_points and position: own is what happened within the group on the same device and in the same country, from_device_country is a shift between those and from_mix is its impressions going up or down, which moves an average that it's better or worse than. The groups of the site add up to its whole change",
                 *R.day_notes(ndays, a, b, excluded, table)]


def daily_devices(cfg, d, a, b, excluded, st):
    """From the table that query_cohorts reads, so that its parts add up to these totals."""
    table, position, _item, _condition = source(st)
    return (f"SELECT {d.day_text()} AS day, {R._period_col(d, a)} AS period, COALESCE(device, '') AS device, SUM(clicks) AS clicks, SUM(impressions) AS impressions, SUM({position}) AS position_sum "
            f"FROM {d.table(table)} WHERE {R._common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2, 3 ORDER BY 1")


def on_both_sql(cfg, d, a, b, excluded, st):
    """The searches and pages that phone and desktop both had in both periods, so that the two devices are compared on the same things."""
    now = R._period_col(d, a) + " = 'now'"
    cells = [(device, period) for device in (PHONE, DESKTOP) for period in ("prev", "now")]
    column = lambda name, device, period: f"{name}_{device.lower()}_{period}"
    each = ", ".join(f"SUM(CASE WHEN device = '{device}' AND {now if period == 'now' else f'NOT ({now})'} THEN {source_column} ELSE 0 END) AS {column(name, device, period)}"
                     for device, period in cells for name, source_column in (("c", "clicks"), ("i", "impressions"), ("p", "sum_position")))
    return (f"SELECT 'all' AS value, COUNT(*) AS items, " + ", ".join(f"SUM({column(name, *cell)}) AS {column(name, *cell)}" for cell in cells for name in ("c", "i", "p"))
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
        cell = {f"{name}_{period}": raw[0][f"{name}_{device.lower()}_{period}"] for name in ("c", "i", "p") for period in ("prev", "now")}
        row = _row("same searches and pages", device, "all", dict(cell, items=raw[0]["items"]), days, (cell["c_now"] / days["now"] - cell["c_prev"] / days["prev"], 0, 0))
        out.append({name: value for name, value in row.items() if name not in ("state", "from_impressions", "from_device_country", "from_click_rate")})
    return out, ["only the searches and pages that had impressions on phone and on desktop in both periods; items is how many", NAMED_NOTE, *R.day_notes(ndays, a, b, excluded, URL)]


R.REPORTS.update({
    "query_cohorts": Report(cohorts_sql, derive_cohorts, "searches you had in both periods, new ones and lost ones, and what each group did to clicks, impressions, CTR and position"),
    "daily_devices": Report(daily_devices, lambda raw, cfg, a, b, excluded, ndays: ([dict(row, day=str(row["day"])[:10]) for row in raw], R.day_notes(ndays, a, b, excluded, source(cfg.get("_search_type"))[0])), "daily clicks, impressions and position by device for both periods (input for the tests in explain_metrics)"),
    "same_on_devices": Report(on_both_sql, derive_on_both, "phone against desktop on the searches and pages that both had in both periods", table=URL),
})
