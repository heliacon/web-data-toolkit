"""Which pages to work on first. It puts what four reports found for a page in one place.
Two more add the page's queries and any index problem.

A page can be in several reports for the same clicks: one that lost its position is fading and may also be just off page
one. So the estimates of a page are never added up. The largest one orders the list and the others are shown beside it.
There's no score: the order is extra clicks a month, worked out from the site's own click rates and its own past."""
import datetime as dt
import math

from .findings import Findings, as_number
from .reports import D, URL, calendar_days, days_read

MONTH = 365 / 12
# These two look for things that take months to show, so they read further back than the dates that were asked for.
HISTORY = {"fading_pages": 17 * 28, "page_switching": 26 * 7}
BY_QUERY = ("ctr_gap", "near_page_one", "page_queries", "page_switching")
MAIN = .5                                       # a handover explains a fall when those queries brought at least this share of the clicks it lost
HARDLY = 5                                      # a page shown for less than this % of the impressions it had at its best has gone from Google
# A figure for a month needs page data on this many of the days you asked for, and on this share of them. A week has each weekday once.
ENOUGH_DAYS, ENOUGH_SHARE = 7, .5
LOCAL = ("index_status",)                       # only in the local copy, and only after its own pull
NO_QUERIES = ("DISCOVER", "GOOGLE_NEWS")
WHAT = {"low_ctr": "Fewer clicks than its position should bring", "near_page_one": "Just off page one", "fading": "Losing clicks", "down": "Down from its best", "competing": "Takes turns with another page"}


def start_for(report, start, end):
    """The first day a report reads, for the cost estimate as well."""
    earlier = dt.date.fromisoformat(end) - dt.timedelta(days=HISTORY.get(report, 1) - 1)
    return min(start, str(earlier))


def a_month(clicks, days):
    return round(clicks / days * MONTH) if days else None


def enough(there, asked):
    """Whether page data on this many days can stand for a month."""
    return there >= ENOUGH_DAYS and there >= ENOUGH_SHARE * asked


def days_asked(start, end, excluded=()):
    return calendar_days((D(start), D(end)), sorted({str(day)[:10] for day in excluded or ()}))


def few(there, asked, where=""):
    """What there is, and for short dates without a gap that it's the dates that are short."""
    return f"Your dates are only {asked} day{'' if asked == 1 else 's'}{where}" if there >= asked else f"Page data for {there} of {asked} day{'' if asked == 1 else 's'}{where}"


def withheld(there, asked, what="Monthly opportunities"):
    return (f"{few(there, asked)}. {what} withheld. "
            f"They need page data on at least {ENOUGH_DAYS} days and on half of the days you asked for.")


def coverage(there, asked):
    """Goes with each estimate, for a program that only reads the number."""
    return {"days_with_data": there, "days": asked}


def shown_queries(queries, most=3):
    more = f" and {len(queries) - most} more" if len(queries) > most else ""
    return ", ".join(f'"{query}"' for query in queries[:most]) + more


def low_ctr(rows, days):
    """The page's own row when it has one. Otherwise its queries, which are different clicks and so can be added."""
    pages = {}
    for row in rows:
        if row["level"] in ("page", "query"):
            pages.setdefault(row["page"], {}).setdefault(row["level"], []).append(row)
    for page, found in pages.items():
        queries = found.get("query", [])
        used = found.get("page") or queries
        clicks, expected = (sum(as_number(row[column]) for row in used) for column in ("clicks", "expected_clicks"))
        yield page, {"what": "low_ctr", "extra_clicks_a_month": a_month(expected - clicks, days), "queries": [row["key"] for row in queries],
                     "of": "page" if "page" in found else "queries", "clicks": clicks, "expected_clicks": round(expected, 1)}, \
            ("" if "page" in found else f"{len(queries)} of its queries got " if len(queries) > 1 else "one of its queries got ") + f"{clicks:,.0f} clicks in {days} days where your own click rate for the position gives {expected:,.0f}"


def near_page_one(rows, days):
    pages = {}
    for row in rows:
        pages.setdefault(row["page"], []).append(row)
    for page, queries in pages.items():
        first, aim = queries[0], queries[0]["aim"]
        places = f"position {first['position']}" if len(queries) == 1 else f"{len(queries)} queries, the largest at position {first['position']}"
        yield page, {"what": "near_page_one", "extra_clicks_a_month": a_month(sum(as_number(row["extra_clicks"]) for row in queries), days), "queries": [row["query"] for row in queries],
                     "position": first["position"], "aim": aim}, f"{places}, estimated around position {aim} with the impressions it has now"


def fading(rows):
    for row in rows:
        if row["kind"] == "fading":
            text = (f"{row['clicks_per_day_peak']} clicks a day at its best ({row['peak']}) and {row['clicks_per_day_now']} now, mostly through {row['mostly']}; "
                    f"the largest fall started around {row['biggest_drop']}")
            known = row["last_year_clicks_per_day"] is not None
            if not known:
                text += "; there's no last year to compare with, so it may only be the season"
            elif not as_number(row["last_year_clicks_per_day"]):
                text += "; it had no clicks in the same weeks last year, so nobody can say how much of this is its season"
            yield row["page"], {"what": "fading" if known else "down", "extra_clicks_a_month": round(as_number(row["lost_per_day"]) * MONTH) if known else None, "queries": [], "mostly": row["mostly"],
                                "biggest_drop": row["biggest_drop"], "last_year_pct": row["last_year_pct"],
                                "coverage": {**coverage(row.get("days_now"), 84), "days_with_data_at_its_best": row.get("days_peak")}}, text


def competing(rows):
    for row in rows:
        if row["kind"] == "swapping":
            for page, other in ((row["page"], row["other_page"]), (row["other_page"], row["page"])):
                yield page, {"what": "competing", "extra_clicks_a_month": None, "queries": [row["query"]], "other_page": other, "switches": row["switches"]}, \
                    f"Google changed between it and {other} {row['switches']} times in {row['weeks']} weeks for \"{row['query']}\""


def next_check(items, search_type="WEB"):
    """What to look at first. Two pages that take turns can be why both lose clicks, so that comes before the rest."""
    found = next((figures for figures in items if figures["what"] == "competing"), items[0])
    kind = found["what"]
    if kind == "down":
        return "run this again when you have 16 months of data, or look at Google Trends for its season"
    if search_type in NO_QUERIES:
        return f"see what changed on the page around {found['biggest_drop']} and whether its subject is still news"
    if kind == "low_ctr":
        return "search for it and look at what's above you, then at your title and snippet"
    if kind == "near_page_one":
        return "compare the page with the results on page one and see which of your pages link to it"
    if kind == "competing":
        return f"read it next to {found['other_page']} and see whether they answer the same search"
    return {"lower position": f"see what changed on the page and in its results around {found['biggest_drop']}",
            "fewer impressions": "see whether people still search for this, or whether another page of yours shows for it now"}.get(
                found["mostly"], "search for it and look at what's above you, then at your title and snippet")


def by_page(found, gone):
    """[(page, [finding, ...])], the largest estimate first in the list and in each page. Pages in gone are left out."""
    pages = {}
    for page, figures, text in found:
        if page not in gone:
            pages.setdefault(page, []).append((figures, text))
    estimate = lambda item: item[0]["extra_clicks_a_month"] or 0
    for items in pages.values():
        items.sort(key=estimate, reverse=True)
    return sorted(pages.items(), key=lambda entry: (-estimate(entry[1][0]), entry[0]))


def replacements(rows):
    """{(query, old page): the page that shows for it now} from page_switching. In a chain both older pages have been replaced."""
    return {(row["query"], page): row["latest_page"] for row in rows if row["kind"] == "replaced" for page in (row["page"], row["other_page"]) if page != row["latest_page"]}


def took_over(page, lost_per_day, switching_rows, share=MAIN):
    """The page that now shows for the queries behind most of the clicks a page lost, or None. With share=0 it's the page
    that has the largest part of them, however small."""
    brought = {}
    for row in switching_rows:
        for column, side in (("page", "page"), ("other_page", "other")):
            if row["kind"] == "replaced" and row[column] == page != row["latest_page"]:
                brought[row["latest_page"]] = brought.get(row["latest_page"], 0) + as_number(row[f"{side}_clicks"]) / (7 * int(row[f"{side}_weeks"]))
    latest = max(brought, key=brought.get, default=None)
    return latest if latest and brought[latest] and brought[latest] >= share * lost_per_day else None


def google_chose(page, row):
    """The other page that Google shows in its place, from the index check. A slash at the end makes no difference."""
    chosen = (row or {}).get("google_canonical") or ""
    return chosen if chosen.rstrip("/") != page.rstrip("/") else None


def gone_pages(fading_rows, switching_rows, problems):
    """Two of {page: the page that took over, or None}: pages that redirect, and pages Google hardly shows any more.
    There's nothing to improve on those, so they don't go in the list. A page that's gone because of an index problem
    stays in it, because that may be a mistake, unless another page has taken over most of its clicks."""
    lost = {row["page"]: as_number(row["lost_per_day"]) for row in fading_rows}
    redirects = {page: google_chose(page, row) or took_over(page, lost.get(page, 0), switching_rows, 0) for page, row in problems.items() if row["state"] == "Page with redirect"}
    hardly = {}
    for row in fading_rows:
        page = row["page"]
        if as_number(row["shown_last_4_weeks_pct"]) < HARDLY and page not in redirects:
            problem = problems.get(page)
            now = google_chose(page, problem) or took_over(page, lost[page], switching_rows, MAIN if problem else 0)
            if now or not problem:
                hardly[page] = now
    return redirects, hardly


def about_gone(latest, problem):
    """What is known about a page that was left out, in brackets: where it went and what the index check says."""
    known = [f"now {latest}"] if latest else []
    if problem:
        known.append(f"index check: {problem['state']}")
    return f" ({', '.join(known)})" if known else ""


def describe(page, items, queries, problem, handed_over, instead, search_type):
    """The sentence of one page, and what to check first. instead is the page that took over most of its clicks."""
    largest = items[0][0]
    extra = largest["extra_clicks_a_month"]
    parts = [f"{page}: " + (f"could be about {extra:,} more clicks a month. " if extra else "no estimate. ")]
    for figures, text in items:
        own = f" (about {figures['extra_clicks_a_month']:,} a month)" if len(items) > 1 and figures["extra_clicks_a_month"] else ""
        parts.append(f"{WHAT[figures['what']]}{own}: {text}. ")
    parts += [f"{latest} now shows for \"{query}\" instead. " for query, latest in handed_over]
    if problem:
        parts.append(f"Index problem: {problem['problem']} ({problem['state']}). ")
    if search_type not in NO_QUERIES:
        parts.append(f"Queries: {shown_queries(queries)}. " if queries else "Queries: none to show, because brand, rare and anonymised ones are left out. ")
    if problem:
        check = "inspect the page in Search Console, because the index problem comes first"
    elif instead:
        check = f"see whether {instead} was meant to take over from it"
    else:
        check = next_check([figures for figures, _text in items], search_type)
    return "".join(parts) + f"Next: {check}.", check


def opportunities(ctx, top=10):
    start, end, search_type = ctx["start"], ctx["end"], ctx["search_type"]
    findings = Findings(f"Which pages to work on first: {start}..{end} (search type {search_type})")
    results = {}
    for report in ("ctr_gap", "near_page_one", "page_queries", "fading_pages", "page_switching", *LOCAL):
        if report in BY_QUERY and search_type in NO_QUERIES:
            continue
        try:
            results[report] = ctx["run"](report, start_for(report, start, end), end)
            findings.sources.append(results[report]["folder"])
        except SystemExit as error:
            if report in LOCAL:
                findings.limit(f"whether Google has these pages in its index wasn't checked ({error})")
            else:
                findings.add(f"{report} couldn't be worked out: {error}", report, "not_measured", what=report, why=str(error))
    gaps = next(([note] for result in results.values() for note in result["notes"] if note.startswith("CHECK: page data is missing")), [])
    findings.limits[:0] = [note[len("CHECK: "):] for note in gaps]              # before anything that rests on it
    rows = lambda report: results[report]["rows"] if report in results else []
    days = lambda report: days_read(results[report]["windows"][0]["days_with_data"]) if report in results else 0

    problems = {row["key"]: row for row in rows("index_status") if row["level"] == "page"}
    replaced = replacements(rows("page_switching"))
    redirects, hardly = gone_pages(rows("fading_pages"), rows("page_switching"), problems)
    gone = {**hardly, **redirects}
    lost = {row["page"]: as_number(row["lost_per_day"]) for row in rows("fading_pages") if row["kind"] == "fading"}
    top_queries = {}
    for row in rows("page_queries"):
        top_queries.setdefault(row["page"], []).append(row["query"])

    # Each of these three reads the page data of your dates, so they have the same days. Discover has none of them, and fading_pages checks its own 12 weeks.
    asked, read = days_asked(start, end, ctx.get("exclude")), [report for report in ("ctr_gap", "near_page_one", "page_queries") if report in results]
    with_pages = max((results[report]["windows"][0]["days_with_data"].get(URL, {}).get("now", 0) for report in read), default=asked)
    there = max((days(report) for report in read if report != "page_queries"), default=with_pages)          # the estimates only read the days with a position
    gone_days, thin = not enough(with_pages, asked), not enough(there, asked)
    if thin:
        findings.add(withheld(there, asked) if gone_days else withheld(there, asked).replace("Page data", "Positions", 1).replace("need page data", "need positions", 1), ", ".join(read), "opportunities_withheld", **coverage(there, asked), days_needed=max(ENOUGH_DAYS, math.ceil(ENOUGH_SHARE * asked)))
    near = [row for row in rows("near_page_one") if (row["query"], row["page"]) not in replaced]
    found = [*low_ctr(rows("ctr_gap"), days("ctr_gap")), *near_page_one(near, days("near_page_one"))] if not thin else []
    # These two read months of their own, so short dates don't matter to them. Days that are missing do.
    found += [*fading(rows("fading_pages")), *competing(rows("page_switching"))] if not gone_days or with_pages >= asked else []
    for _page, figures, _text in found:
        if figures["what"] in ("low_ctr", "near_page_one"):
            figures["coverage"] = coverage(there, asked)
    came_from = {"low_ctr": "ctr_gap", "near_page_one": "near_page_one", "fading": "fading_pages", "down": "fading_pages", "competing": "page_switching"}
    looked_at = ", ".join(report for report in results if report in came_from.values()) or "none"
    # Taking turns with a page that's gone is over, so there's nothing to compare it with.
    pages = by_page([one for one in found if one[1].get("other_page") not in gone], gone)
    for page, items in pages[:top]:
        queries = list(dict.fromkeys(query for figures, _text in items for query in figures["queries"]))
        problem, handed_over = problems.get(page), [(query, latest) for (query, old), latest in replaced.items() if old == page]
        sources = [came_from[figures["what"]] for figures, _text in items]
        if not queries and page in top_queries:
            queries = top_queries[page]
            sources.append("page_queries")
        sources += ["page_switching"] * bool(handed_over) + ["index_status"] * bool(problem)
        instead = took_over(page, lost[page], rows("page_switching")) if page in lost else None
        text, check = describe(page, items, queries, problem, handed_over, instead, search_type)
        findings.add(text, ", ".join(dict.fromkeys(sources)), "page_to_work_on", page=page, extra_clicks_a_month=items[0][0]["extra_clicks_a_month"], coverage=items[0][0].get("coverage"),
                     found=[figures for figures, _text in items], queries=queries, index_problem=problem["problem"] if problem else None, next_check=check)
    if not pages and not thin:
        findings.add("No page stands out in these reports.", looked_at, "nothing_to_work_on")
    if len(pages) > top:
        left = len(pages) - top
        findings.add(f"{left} more page{' is' if left == 1 else 's are'} in the reports, with a smaller estimate or none.", looked_at, "more_pages", pages=left)
    listed = {page for page, _figures, _text in found}
    shown = {page for page, _items in pages[:top]}
    others = [(page, row) for page, row in problems.items() if page not in shown and not (page in gone and page in listed)]
    if others:
        findings.add(f"Pages with an index problem that aren't in the list above: {len(others)}. " + "; ".join(f"{page} ({row['state']})" for page, row in others[:3])
                     + (f"; and {len(others) - 3} more" if len(others) > 3 else "") + ". That's right for pages you redirected, removed or marked noindex. The report index_status has them all.",
                     "index_status", "other_index_problems", pages=len(others), first=[{"page": page, "state": row["state"]} for page, row in others[:3]])
    for name, why, after, those in (("redirected", "they redirect", "", redirects),
                                    ("gone", "Google hardly shows them any more", " That's right for a page you redirected or removed, or one that's out of season. If it's neither, inspect it in Search Console first.", hardly)):
        left_out = {page: latest for page, latest in those.items() if page in listed}
        if left_out:
            findings.add(f"Left out because {why}: " + "; ".join(page + about_gone(latest, None if name == "redirected" else problems.get(page)) for page, latest in left_out.items()) + "." + after,
                         "index_status" if name == "redirected" else "fading_pages, page_switching" + ", index_status" * bool(problems), name, pages=left_out)
    if not thin or pages:
        findings.limit("extra clicks are what the page would get if the one thing named were put right and searches stayed as they are. They aren't a forecast")
        findings.limit("a page's estimates can be for the same clicks, so the largest is used and they're never added up. Don't add up the pages either")
    if search_type in NO_QUERIES:
        findings.limit("this search type has no queries or positions, so only pages that have been losing clicks can be found")
    elif not thin and ("ctr_gap" in results or "near_page_one" in results):
        branded = "without brand queries" if ctx["cfg"].get("query_classes", {}).get("brand_regex") else "with brand queries in them, because the config has no brand_regex"
        findings.limit(f"the click rates are your own at each position, from the queries Google names and {branded}")
    if any(figures["what"] == "fading" for _page, figures, _text in found):
        findings.limit("losing clicks is measured against the page's best 12 weeks in the last 16 months, so its estimate is a full recovery to that")
    for result in results.values():
        for note in result["notes"]:
            if note.startswith("CHECK") and "brand_regex" not in note:
                findings.limit(note[len("CHECK: "):])
    for known_break in ctx["cfg"].get("known_breaks", []):
        if known_break["date"] <= end:
            findings.limit(f"known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}")
    return findings
