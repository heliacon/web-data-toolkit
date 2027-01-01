"""Content and links: every page with what's known about it, topics without a clear page, pages that could link to a page, pages nobody links
to and when topics are in season. The reports register themselves in reports.REPORTS."""
import datetime as dt
import math
import re

from . import insights as I
from . import lists
from . import reports as R
from .reports import D, NAMED_NOTE, URL, Report, named

LOOK_BACK = 486                                 # days: the 16 months that Search Console keeps
GROWN, WEAK, CLEAR, LEAST = 20, 10, .6, 100     # % more impressions, the position past page one, the share that makes a page the clear one, impressions
LISTED, YEAR, MOST_YEARS = 50, 364, 5
WEEKS, LEAD, AGREE, STANDS_OUT, GAPS = 52, 56, .6, 1.3, 4        # weeks in a year, days to prepare, how alike two years have to be, how far a peak is above the average, and the weeks of a year that can be missing


# ---------- every page ----------

def page_list_sql(cfg, d, a, b, excluded, st):
    since = str(a[0] - dt.timedelta(days=LOOK_BACK))
    where = (f"site_url = {d.string(cfg['site_url'])} AND search_type = {d.string(st)} AND data_date >= {d.date(since)} AND data_date <= {d.date(str(a[1]))}"
             + (f" AND data_date NOT IN ({', '.join(d.date(day) for day in excluded)})" if excluded else ""))
    now = f"data_date >= {d.date(str(a[0]))}"
    whole = getattr(d, "counted", d).table(URL)
    return (f"SELECT url, SUM(CASE WHEN {now} THEN clicks ELSE 0 END) AS clicks, SUM(CASE WHEN {now} THEN impressions ELSE 0 END) AS impressions, SUM(clicks) AS clicks_all, "
            f"SUM(impressions) AS impressions_all, MIN(data_date) AS first_seen, MAX(data_date) AS last_seen, (SELECT MIN(data_date) FROM {whole} WHERE {where}) AS data_start "
            f"FROM {d.table(URL)} WHERE {where} AND impressions > 0 GROUP BY url")


def derive_page_list(raw, cfg, a, b, excluded, ndays):
    host, pages, notes = cfg.get("host", ""), {}, []
    for row in raw:
        if not row["url"]:                      # Google names no page for some Discover rows
            continue
        key = lists.url_key(row["url"], host)
        page = pages.setdefault(key, {"page": I.page_of(row["url"]), "clicks": 0, "impressions": 0, "clicks_all": 0, "impressions_all": 0, "first_seen": "9", "last_seen": "", "most": (-1, -1)})
        most = (row["impressions"] or 0, row["impressions_all"] or 0)
        if most > page["most"]:                 # the spelling that Google shows most, in these dates when it's in them
            page["page"], page["most"] = I.page_of(row["url"]), most
        for name in ("clicks", "impressions", "clicks_all", "impressions_all"):
            page[name] += row[name] or 0
        page["first_seen"], page["last_seen"] = min(page["first_seen"], str(row["first_seen"])[:10]), max(page["last_seen"], str(row["last_seen"])[:10])
    path = cfg.get("_file") or (cfg.get("files") or {}).get("pages")
    left = {}
    listed = lists.pages_in(path, host, left) if path else {}
    for page in pages.values():
        del page["most"]
    blank = {"clicks": 0, "impressions": 0, "clicks_all": 0, "impressions_all": 0, "first_seen": "", "last_seen": ""}
    out = [dict(page, in_list="" if not path else "yes" if key in listed else "no", published=listed.get(key, {}).get("published", "")) for key, page in pages.items()]
    out += [dict(blank, page=one["url"], in_list="yes", published=one["published"]) for key, one in listed.items() if key not in pages]
    start = min((str(row["data_start"])[:10] for row in raw if row["data_start"]), default="")
    measured = R.has_page_data(ndays)
    for row in out:
        if not measured:                         # 0 would say that nobody clicked
            row["clicks"] = row["impressions"] = None
        row["seen"] = "in these dates" if row["impressions"] else "not known" if not measured and row["impressions_all"] else "before these dates" if row["impressions_all"] else "never"
        row["data_start"] = start
    out.sort(key=lambda row: (*((-row["clicks"], -row["impressions"]) if measured else (-row["clicks_all"], -row["impressions_all"])), row["page"]))
    if not out:
        raise ValueError("there are no pages in the data or in a list")
    if path:
        known = sum(key in pages for key in listed)
        notes.append(f"{known} of the {len(listed)} pages in your list are in the search data, and {len(pages) - known} page{' in the data isn' if len(pages) - known == 1 else 's in the data aren'}'t in your list")
        if left["addresses"] or left["dates"]:
            notes.append("CHECK: " + " and ".join([*([f"{left['addresses']} line{'' if left['addresses'] == 1 else 's'} of your list had no address that could be read"] if left["addresses"] else []),
                                                   *([f"{left['dates']} date{' was' if left['dates'] == 1 else 's were'}n't written like 2026-11-30, so the age of those pages isn't known from your list"] if left["dates"] else [])]))
        if left["files"]:
            notes.append(f"{left['files']} line{' of your list is a file, a redirect or an error, so it isn' if left['files'] == 1 else 's of your list are files, redirects or errors, so they aren'}'t in here")
        if not known:
            notes.append("CHECK: none of the pages in your list are in the data, so look at the addresses first")
    else:
        notes.append('there was no list of your pages, so pages with no impressions are missing: add --file, or "files": {"pages": "..."} in the config')
    return out, notes + [f"clicks and impressions are for {a[0]}..{a[1]}, and the columns with all in them go back to {start}",
                         "never means that no search Google names showed the page. A pull from the API leaves out searches it doesn't name, so a page can have had a few impressions"]


# ---------- topics without a page ----------

def gaps_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT url, query, {R._period_col(d, a)} AS period, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_position')} FROM {d.table(URL)} "
            f"WHERE {R._common(cfg, d, a, b, excluded, st)} AND {named(d)}{I.not_brand(cfg, d)} GROUP BY 1, 2, 3")


def derive_gaps(raw, cfg, a, b, excluded, ndays):
    if not raw:
        raise ValueError("no named queries in these periods")
    weights = {}
    for row in raw:
        weights[row["query"]] = weights.get(row["query"], 0) + (row["impressions"] or 0)
    names, days, topics = I.topic_names(weights), ndays.get(URL, {}), {}
    if not days.get("now") or not days.get("prev"):
        raise ValueError("this needs data in both periods, because it looks for topics that grow")
    for row in raw:
        topic = topics.setdefault(names[row["query"]], {"now": [0, 0, 0.0, 0], "prev": [0, 0, 0.0, 0], "pages": {}, "queries": {}})
        for index, value in enumerate((row["clicks"], row["impressions"], row["position_sum"], R.placed(row))):
            topic[row["period"]][index] += value or 0
        if row["period"] == "now":
            page = topic["pages"].setdefault(lists.url_key(row["url"], cfg.get("host", "")), [0, 0.0, {}, 0])
            page[2][I.page_of(row["url"])] = page[2].get(I.page_of(row["url"]), 0) + (row["impressions"] or 0)
            page[0] += row["impressions"] or 0
            page[1] += row["position_sum"] or 0
            page[3] += R.placed(row)
            topic["queries"][row["query"]] = topic["queries"].get(row["query"], 0) + (row["impressions"] or 0)
    out, clear, unsure = [], 0, 0
    for name, topic in topics.items():
        (clicks, shown, places, placed), before = topic["now"], topic["prev"][1]
        if name == "(no topic)" or shown < LEAST or shown / days["now"] < (1 + GROWN / 100) * before / days["prev"]:
            continue
        if placed < R.MOSTLY * shown:                          # a weak position is a claim about most of its impressions
            unsure += 1
            continue
        if places / placed + 1 <= WEAK:
            continue
        most, at, written, sure = max(topic["pages"].items(), key=lambda item: (item[1][0], item[0]))[1]
        page = max(written, key=lambda name: (written[name], name))
        if most >= CLEAR * shown:
            clear += 1
            continue
        out.append({"topic": name, "queries": len(topic["queries"]), "impressions_per_day_now": round(shown / days["now"], 1), "impressions_per_day_prev": round(before / days["prev"], 1),
                    "change_pct": R.pct(shown / days["now"] - before / days["prev"], before / days["prev"], 1), "clicks": clicks, "position": round(places / placed + 1, 1), "pages": len(topic["pages"]),
                    "main_page": page, "main_page_share_pct": R.pct(most, shown, 1), "main_page_position": round(at / sure + 1, 1) if sure else None,
                    "examples": " | ".join(sorted(topic["queries"], key=lambda query: (-topic["queries"][query], query))[:3])})
    out.sort(key=lambda row: (row["impressions_per_day_prev"] - row["impressions_per_day_now"], row["topic"]))
    return out[:LISTED], [I.brand_note(cfg), NAMED_NOTE,
                          f"a topic is listed when it has {LEAST} impressions or more, {GROWN}% more a day than before, an average position past {WEAK} and no page with {CLEAR:.0%} of its impressions",
                          "Search Console only knows the searches your site already appeared for, so a topic you have nothing about isn't here at all",
                          "more impressions can also come from the season or from a better position. Add --compare yoy to take the season out",
                          *([f"{clear} growing topic{'s have' if clear > 1 else ' has'} a weak position and a clear page, so there the page needs work and not a new one"] if clear else []),
                          *([f"CHECK: {unsure} growing topic{' is' if unsure == 1 else 's are'} left out, because fewer than half of {'its' if unsure == 1 else 'their'} impressions have a position in your data"] if unsure else [])]


# ---------- links between your pages ----------

def links_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT url, query, {I.KNOWN} FROM {d.table(URL)} WHERE {R._common(cfg, d, a, a, excluded, st)} "
            f"AND {named(d)}{I.not_brand(cfg, d)} GROUP BY 1, 2 HAVING SUM(impressions) >= {I.LEAST_QUERY_IMPRESSIONS}")


def links_file(cfg):
    path = cfg.get("_file") or (cfg.get("files") or {}).get("links")
    return lists.links_in(path, cfg.get("host", "")) if path else None


def derive_links(raw, cfg, a, b, excluded, ndays):
    """Pages that show for the same searches as this one, or for searches with the same two words next to each other."""
    host, target = cfg.get("host", ""), cfg["_part"]["page"]
    key, links, pages = lists.url_key(target, host), links_file(cfg), {}
    for row in I.by_page_and_query(raw):
        pages.setdefault(lists.url_key(row["url"], host), []).append(row)
    if key not in pages:
        raise ValueError(f"no named searches with {I.LEAST_QUERY_IMPRESSIONS} impressions or more for this page")
    folded = lambda query: {phrase for phrase in I.phrases(query) if len(phrase) == 2}
    own, own_phrases, out, linked = {row["query"] for row in pages[key]}, set(), [], 0
    for row in pages[key]:
        own_phrases |= folded(row["query"])
    for other, rows in pages.items():
        if other == key:
            continue
        same, near = [row for row in rows if row["query"] in own], [row for row in rows if row["query"] not in own and folded(row["query"]) & own_phrases]
        if not same and not near:
            continue
        if links is not None and (other, key) in links:
            linked += 1
            continue
        best = sorted(same or near, key=lambda row: (-row["impressions"], row["query"]))
        out.append({"page": rows[0]["url"], "shared_searches": len(same), "similar_searches": len(near), "examples": " | ".join(row["query"] for row in best[:3]),
                    "clicks": sum(row["clicks"] for row in rows), "impressions": sum(row["impressions"] for row in rows),
                    "crawled": "" if links is None else "yes" if any(other in pair for pair in links) else "no"})
    out.sort(key=lambda row: (-row["shared_searches"], -row["similar_searches"], -row["clicks"], row["page"]))
    notes = [NAMED_NOTE, "similar searches have two words next to each other that a search of this page has too. Read both pages before you add a link, because words can match when the subject doesn't"]
    notes.append("these are candidates: without a crawl nobody knows which of them link to it already. Add --file with a crawler's list of links" if links is None
                 else f"{linked} page{'' if linked == 1 else 's'} that already link{'s' if linked == 1 else ''} to it {'is' if linked == 1 else 'are'} left out")
    return out[:LISTED], notes


def orphans_sql(cfg, d, a, b, excluded, st):
    return f"SELECT url, SUM(clicks) AS clicks, SUM(impressions) AS impressions FROM {d.table(URL)} WHERE {R._common(cfg, d, a, a, excluded, st)} AND impressions > 0 GROUP BY 1"


def plan_orphans(cfg, start, end, compare, opts):
    lists.path_of(cfg, "links", "a crawler's list of links")
    return I.only_current(cfg, start, end, compare, opts)


def own_page(cfg, key):
    """Whether a url_key is on this site: any name in a domain property, and otherwise the host with or without www."""
    def bare(address):
        """The name alone, without www, http or a port, and in the letters that a domain is registered with."""
        name = re.sub(r"^(https?://)?(www\.)?", "", (address or "").strip().lower())
        name = re.split(r"[/?:]", name, maxsplit=1)[0]
        try:
            return name if name.isascii() else name.encode("idna").decode()
        except UnicodeError:
            return name
    name, site = bare(key), cfg.get("site_url") or ""
    if site.startswith("sc-domain:"):
        return name == bare(site[10:]) or name.endswith("." + bare(site[10:]))
    own = bare(cfg.get("host") or site)
    return not own or name == own


def derive_orphans(raw, cfg, a, b, excluded, ndays):
    host = cfg.get("host", "")
    every, pages = lists.links_in(lists.path_of(cfg, "links", "a crawler's list of links"), host), {}
    links = {pair for pair in every if own_page(cfg, pair[0])}                # a link on somebody else's site doesn't help a visitor of yours to find the page
    linked, linking, crawled = {to for _from, to in links}, {source for source, _to in links}, {one for pair in links for one in pair}
    for row in raw:
        if row["url"]:
            page = pages.setdefault(lists.url_key(row["url"], host), {"page": I.page_of(row["url"]), "clicks": 0, "impressions": 0})
            page["clicks"] += row["clicks"] or 0
            page["impressions"] += row["impressions"] or 0
    if not pages:
        raise ValueError("no page was shown in this period")
    known = sum(key in crawled for key in pages)
    if not known:
        raise ValueError("none of the pages in the search data are in this crawl, so look at the addresses first")
    out = [dict(page, links_out="yes" if key in linking else "no") for key, page in pages.items() if key not in linked and "/" in key]        # the home page has no path
    out.sort(key=lambda row: (-row["clicks"], -row["impressions"], row["page"]))
    return out, [f"{len(out)} of the {len(pages)} pages that Google showed {'has' if len(out) == 1 else 'have'} no link from another page in the crawl",
                 *([f"CHECK: the crawl only has {known} of those {len(pages)} pages, so a page can have links the crawl never saw"] if known < .9 * len(pages) else []),
                 "links_out says whether the crawl has a link from the page. A link that only a script adds may not be in the file",
                 *([f"{len(every) - len(links):,} links from other websites are left out"] if len(links) < len(every) else [])]


# ---------- when topics are in season ----------

def plan_calendar(cfg, start, end, compare, opts):
    if opts.get("search_type") in R.NO_QUERIES:
        raise ValueError("Discover and Google News have no searches")
    last = D(end)
    return [("", (last - dt.timedelta(days=MOST_YEARS * YEAR - 1), last), (last - dt.timedelta(days=MOST_YEARS * YEAR - 1), last))]


def calendar_sql(cfg, d, a, b, excluded, st):
    where, week = R._common(cfg, d, a, a, excluded, st), R.week_of(d, a[0])
    whole = getattr(d, "counted", d).table(R.SITE)
    return (f"SELECT query, {week} AS week_number, SUM(clicks) AS clicks, SUM(impressions) AS impressions, 0 AS days FROM {d.table(R.SITE)} WHERE {where} AND {named(d)}{I.not_brand(cfg, d)} GROUP BY 1, 2\n UNION ALL \n"
            f"SELECT NULL AS query, {week} AS week_number, 0 AS clicks, 0 AS impressions, COUNT(DISTINCT data_date) AS days FROM {whole} WHERE {where} GROUP BY 2")


def alike(one, other):
    """The correlation of two years."""
    mean = [sum(values) / len(values) for values in (one, other)]
    apart = [math.sqrt(sum((value - middle) ** 2 for value in values)) for values, middle in zip((one, other), mean)]
    return sum((x - mean[0]) * (y - mean[1]) for x, y in zip(one, other)) / (apart[0] * apart[1]) if all(apart) else 0


def derive_calendar(raw, cfg, a, b, excluded, ndays):
    days = {row["week_number"]: row["days"] for row in raw if row["days"]}
    years, whole = 0, lambda week: days.get(week, 0) >= 5
    last = MOST_YEARS * WEEKS - 1
    while years < MOST_YEARS and sum(not whole(last - years * WEEKS - week) for week in range(WEEKS)) <= GAPS and whole(last - years * WEEKS - WEEKS + 1):
        years += 1
    if years < 2:
        have, seen = round(sum(days.values()) / 30.4), sorted(days)
        if seen and last - seen[0] + 1 >= 2 * WEEKS:
            holes = [a[0] + dt.timedelta(days=7 * week) for week in range(last - 2 * WEEKS + 1, last + 1) if not whole(week)]
            raise ValueError(f"a season takes two full years to see, and {len(holes)} weeks in the last two have fewer than 5 days of data. The first one starts on {holes[0]}, so pull those days or leave fewer out")
        raise ValueError(f"a season takes two full years to see and the data has about {have} months. Search Console only keeps 16 months, so keep pulling, or use the bulk export")
    first, weights = (MOST_YEARS - years) * WEEKS, {}
    rows = [row for row in raw if row["query"] and row["week_number"] >= first]
    for row in rows:
        weights[row["query"]] = weights.get(row["query"], 0) + (row["impressions"] or 0)
    names, topics = I.topic_names(weights), {}
    for row in rows:
        topic = topics.setdefault(names[row["query"]], {"weeks": [[0.0] * WEEKS for _ in range(years)], "queries": {}})
        year, week = divmod(row["week_number"] - first, WEEKS)
        topic["weeks"][year][week] += (row["clicks"] or 0) / days.get(row["week_number"], 7)
        topic["queries"][row["query"]] = topic["queries"].get(row["query"], 0) + (row["clicks"] or 0)
    out, flat, thin, begin = [], 0, 0, a[1] + dt.timedelta(days=1)
    for name, topic in topics.items():
        if name == "(no topic)":
            continue
        if min(sum(year) * 7 for year in topic["weeks"]) < LEAST:
            thin += 1
            continue
        flat_out = [value for year in topic["weeks"] for value in year]                    # a week without enough days gets the middle of the whole weeks around it
        for place in range(len(flat_out)):
            if not whole(first + place):
                around = [next((flat_out[at] for at in side if whole(first + at)), None) for side in (range(place - 1, -1, -1), range(place + 1, len(flat_out)))]
                around = [value for value in around if value is not None]
                topic["weeks"][place // WEEKS][place % WEEKS] = sum(around) / len(around)
        # Each year against its own average, so that growth isn't taken for a season, and over five weeks, so that one odd week isn't a peak.
        smooth = [[sum(year[(week + near) % WEEKS] for near in range(-2, 3)) / 5 / (sum(year) / WEEKS) for week in range(WEEKS)] for year in topic["weeks"]]
        same = min(alike(smooth[n], smooth[m]) for n in range(years) for m in range(n))
        usual = [sum(year[week] for year in smooth) / years for week in range(WEEKS)]
        peak = max(range(WEEKS), key=lambda week: usual[week])
        if same < AGREE or usual[peak] < STANDS_OUT:
            flat += 1
            continue
        rise = next(back for back in range(WEEKS) if usual[(peak - back - 1) % WEEKS] <= 1)
        fall = next(on for on in range(WEEKS) if usual[(peak + on + 1) % WEEKS] <= 1)
        top = begin + dt.timedelta(days=7 * peak)
        out.append({"topic": name, "prepare_from": str(top - dt.timedelta(days=7 * rise + LEAD)), "starts_to_rise": str(top - dt.timedelta(days=7 * rise)), "peak_week": str(top), "back_to_usual": str(top + dt.timedelta(days=7 * (fall + 1))),
                    "peak_pct_of_usual": round(100 * usual[peak]), "years": years, "alike": round(same, 2), "clicks_a_year": round(sum(sum(year) for year in topic["weeks"]) * 7 / years),
                    "queries": len(topic["queries"]), "examples": " | ".join(sorted(topic["queries"], key=lambda query: (-topic["queries"][query], query))[:3])})
    out.sort(key=lambda row: (row["starts_to_rise"], row["topic"]))
    return out, [I.brand_note(cfg), NAMED_NOTE, f"it's from {years} full years of clicks up to {a[1]}, each against its own average. The dates are for the next time and are the first day of a week",
                 f"starts_to_rise is the first week above the topic's own average. prepare_from is {LEAD // 7} weeks before that, which is a rule of thumb and not something your data says",
                 f"{flat} topic{'' if flat == 1 else 's'} had no peak or not the same one every year, and {thin} had fewer than {LEAST} clicks in a year",
                 *(["CHECK: two years can be alike by luck, so three are better"] if years == 2 else [])]


R.REPORTS.update({
    "page_list": Report(page_list_sql, derive_page_list, "every page in your data or in your own list (--file): clicks, impressions, and when Google first and last showed it", plan=lambda *asked: I.only_current(*asked), table=URL),
    "content_gaps": Report(gaps_sql, derive_gaps, "topics that grow, where you're past page one and no page of yours is the clear one", table=URL),
    "internal_links": Report(links_sql, R.from_positions(derive_links, 0), "one page (--page): your pages that could link to it, from the searches they share (--file with a crawl leaves out links that exist)", plan=lambda *asked: I.only_current(*asked), table=URL, days=R.days_with_places, needs="page"),
    "orphan_pages": Report(orphans_sql, derive_orphans, "pages that Google shows and no other page links to (--file with a crawler's list of links)", plan=plan_orphans, table=URL),
    "seasonal_calendar": Report(calendar_sql, derive_calendar, "when each topic starts to rise and peaks, from two full years or more", plan=plan_calendar),
})
CURRENT_ONLY = ("page_list", "internal_links", "orphan_pages", "seasonal_calendar")
