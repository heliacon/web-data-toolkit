"""A move of pages to new addresses: what was kept, page by page and week by week. --file has the old and the new addresses, --start is the
first day after the move, and everything is compared with the days before it. The reports register themselves in reports.REPORTS."""
from . import insights as I
from . import lists
from . import reports as R
from .reports import URL, Report, named

ALL, REST = "all moved pages", "pages that didn't move"


def plan_moves(cfg, start, end, compare, opts):
    lists.moves_in(lists.path_of(cfg, "moves", "a file with the old and new addresses"), cfg.get("host", ""))
    if opts.get("page") or opts.get("group"):
        raise ValueError("a page or a group can't be picked here, because a move is about two addresses. The result has every page and group")
    return R.plan_single(cfg, start, end, compare, opts)


def moved_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT url, CASE WHEN {named(d)} THEN query END AS query, {R._period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions "
            f"FROM {d.table(URL)} WHERE {R._common(cfg, d, a, b, excluded, st)} AND impressions > 0 GROUP BY 1, 2, 3")


class Moves:
    """Which side of the move an address is on."""
    def __init__(self, cfg):
        self.cfg, self.host = cfg, cfg.get("host", "")
        self.moves, self.old_of = lists.moves_in(lists.path_of(cfg, "moves", "a file with the old and new addresses"), self.host), {}
        for old, target, new in self.moves.values():
            self.old_of.setdefault(target, (new, []))[1].append(old)

    def side(self, url):
        """(the key of the new address, 'old' or 'new'), or (None, 'rest') for a page that isn't in the move."""
        key = lists.url_key(url, self.host)
        return (self.moves[key][1], "old") if key in self.moves else (key, "new") if key in self.old_of else (None, "rest")

    def group(self, target):
        return lists.segment_of(self.cfg, self.old_of[target][0])


def cell():
    return {"prev": 0, "now": 0, "old_now": 0, "shown": 0, "shown_old": 0, "before": {}, "after": set()}


def derive_moved(raw, cfg, a, b, excluded, ndays):
    days, moved = ndays.get(URL, {}), Moves(cfg)
    if not days.get("now") or not days.get("prev"):
        raise ValueError("this needs data from before and after the move. --start is the first day after it")
    cells, rest, showing, names = {target: cell() for target in moved.old_of}, cell(), {}, {}
    for row in raw:
        if not row["url"]:
            continue
        target, side = moved.side(row["url"])
        one, clicks, shown = cells[target] if target else rest, row["clicks"] or 0, row["impressions"] or 0
        one[row["period"]] += clicks
        if row["period"] == "now":
            one["shown"] += shown
            one["old_now"], one["shown_old"] = one["old_now"] + clicks * (side == "old"), one["shown_old"] + shown * (side == "old")
        if row["query"] is not None:
            if row["period"] == "now":
                one["after"].add(row["query"])
                key = target or lists.url_key(row["url"], moved.host)
                names.setdefault(key, I.page_of(row["url"]))
                on = showing.setdefault(row["query"], {})
                on[key] = on.get(key, 0) + shown
            elif clicks:
                one["before"][row["query"]] = one["before"].get(row["query"], 0) + clicks
    if not any(one["prev"] or one["shown"] for one in cells.values()):
        raise ValueError("none of the pages in the file are in the data, so look at the addresses first")

    def line(level, key, parts, **more):
        """parts are the new pages in this row."""
        total = {name: sum(one[name] for one in parts) for name in ("prev", "now", "shown", "shown_old")}
        before = sum(len(one["before"]) for one in parts)
        return {"level": level, "key": key, "clicks_per_day_before": round(total["prev"] / days["prev"], 2), "clicks_per_day_now": round(total["now"] / days["now"], 2),
                "kept_pct": R.pct(total["now"] / days["now"], total["prev"] / days["prev"], 1), "searches_before": before,
                "searches_kept": sum(len(one["before"].keys() & one["after"]) for one in parts), "old_address_pct": R.pct(total["shown_old"], total["shown"], 1), **more}

    pages, groups = [], {}
    for target, (new, old) in moved.old_of.items():
        one, elsewhere = cells[target], {}
        groups.setdefault(moved.group(target), []).append(one)
        for query, clicks in one["before"].items():
            if query not in one["after"] and showing.get(query):
                other = max(showing[query], key=lambda key: (showing[query][key], key))
                spot = elsewhere.setdefault(other, [0, 0])
                spot[0], spot[1] = spot[0] + 1, spot[1] + clicks
        most = max(elsewhere, key=lambda key: (elsewhere[key][1], key), default=None)
        pages.append(line("page", new, [one], group=moved.group(target), old_pages=len(old), old_page=old[0], searches_elsewhere=sum(count for count, _clicks in elsewhere.values()), shown_instead=names.get(most, "")))
    pages.sort(key=lambda row: (row["clicks_per_day_now"] - row["clicks_per_day_before"], row["key"]))
    out = [line("all", ALL, list(cells.values()), old_pages=len(moved.moves))]
    out += sorted((line("group", name, parts, old_pages=sum(len(old) for target, (_new, old) in moved.old_of.items() if moved.group(target) == name)) for name, parts in groups.items()), key=lambda row: (-row["clicks_per_day_before"], row["key"]))
    out.append(dict(line("rest", REST, [rest]), old_address_pct=None))
    unseen = sum(not one["prev"] and not one["shown"] for one in cells.values())
    return out + pages, R.day_notes(ndays, a, b, excluded, URL) + [
        "an old page and its new one are counted together, before and after, so clicks the new page already had are in both",
        "a search is kept when the new or the old address still shows for it. searches_elsewhere are now shown with another page of yours, and shown_instead is the one with most of them",
        "old_address_pct is how much of the impressions still go to the old addresses", f"compare it with the row {REST!r}, because the season and Google's updates move both",
        *([f"{unseen} of the {len(cells)} new pages have no data on either side of the move, so nothing is known about them"] if unseen else [])]


def weeks_sql(cfg, d, a, b, excluded, st):
    where, after = R._common(cfg, d, a, b, excluded, st), f"data_date >= {d.date(str(a[0]))}"
    week = f"CASE WHEN {after} THEN {R.week_of(d, a[0])} ELSE -1 END"
    whole = getattr(d, "whole", d).table(URL)
    return (f"SELECT url, {week} AS week, SUM(clicks) AS clicks, 0 AS days FROM {d.table(URL)} WHERE {where} GROUP BY 1, 2\n UNION ALL \n"
            f"SELECT NULL AS url, {week} AS week, 0 AS clicks, COUNT(DISTINCT data_date) AS days FROM {whole} WHERE {where} GROUP BY 2")


def derive_weeks(raw, cfg, a, b, excluded, ndays):
    moved, days, sums = Moves(cfg), {row["week"]: row["days"] for row in raw if row["days"]}, {}
    if not days.get(-1) or len(days) < 2:
        raise ValueError("this needs data from before and after the move. --start is the first day after it")
    for row in raw:
        if row["url"]:
            target, side = moved.side(row["url"])
            for name in (ALL, moved.group(target)) if target else (REST,):
                one = sums.setdefault(name, {}).setdefault(row["week"], [0, 0])
                one[0] += row["clicks"] or 0
                one[1] += (row["clicks"] or 0) * (side == "new")
    out = []
    for name in sorted(sums, key=lambda name: (name != ALL, name == REST, -sums[name].get(-1, [0])[0], name)):
        before = sums[name].get(-1, [0, 0])[0] / days[-1]
        for week in sorted(week for week in days if week >= 0):
            clicks, new = sums[name].get(week, [0, 0])
            out.append({"group": name, "week": week + 1, "week_start": str(a[0] + R.dt.timedelta(days=7 * week)), "days": days[week], "clicks_per_day": round(clicks / days[week], 2), "clicks_per_day_before": round(before, 2),
                        "pct_of_before": R.pct(clicks / days[week], before, 1), "from_new_address_pct": R.pct(new, clicks, 1) if name != REST else None})
    return out, R.day_notes(ndays, a, b, excluded, URL) + ["week 1 starts on the first day after the move, and pct_of_before is against the average day before it", "a week with fewer than 7 days can be high or low only because of its weekdays"]


R.REPORTS.update({
    "moved_pages": Report(moved_sql, derive_moved, "a move to new addresses (--file with old and new): clicks and searches kept, by page and page group", plan=plan_moves, table=URL),
    "moved_weeks": Report(weeks_sql, derive_weeks, "a move to new addresses (--file with old and new): clicks a day for each week after it, against the days before", plan=plan_moves, table=URL),
})
