"""Which pages to work on first. It reads four reports and puts what they found for one page in one place.

A page can be in several reports for the same clicks: one that lost its position is fading and may also be just off page
one. So the estimates of a page are never added up. The largest one orders the list and the others are shown beside it.
There's no score: the order is extra clicks a month, worked out from the site's own click rates and its own past."""
import datetime as dt

from .findings import Findings, as_number

MONTH = 365 / 12
# These two look for things that take months to show, so they read further back than the dates that were asked for.
HISTORY = {"fading_pages": 17 * 28, "page_switching": 26 * 7}
LOCAL = ("index_status",)                       # only in the local copy, and only after its own pull
WHAT = {"low_ctr": "Fewer clicks than its position should bring", "near_page_one": "Just off page one", "fading": "Losing clicks", "competing": "Takes turns with another page"}


def start_for(report, start, end):
    """The first day a report reads, for the cost estimate as well."""
    earlier = dt.date.fromisoformat(end) - dt.timedelta(days=HISTORY.get(report, 1) - 1)
    return min(start, str(earlier))


def a_month(clicks, days):
    return round(clicks / days * MONTH) if days else None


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
                     "clicks": clicks, "expected_clicks": round(expected, 1)}, f"{clicks:,.0f} clicks in {days} days where your own click rate for the position gives {expected:,.0f}"


def near_page_one(rows, days):
    pages = {}
    for row in rows:
        pages.setdefault(row["page"], []).append(row)
    for page, queries in pages.items():
        first, aim = queries[0], queries[0]["aim"]
        places = f"position {first['position']}" if len(queries) == 1 else f"{len(queries)} queries, the largest at position {first['position']}"
        yield page, {"what": "near_page_one", "extra_clicks_a_month": a_month(sum(as_number(row["extra_clicks"]) for row in queries), days), "queries": [row["query"] for row in queries],
                     "position": first["position"], "aim": aim}, f"{places}, estimated at position {aim} with the impressions it has now"


def fading(rows):
    for row in rows:
        if row["kind"] == "fading":
            text = (f"{row['clicks_per_day_peak']} clicks a day at its best ({row['peak']}) and {row['clicks_per_day_now']} now, mostly through {row['mostly']}; "
                    f"the largest fall started around {row['biggest_drop']}")
            yield row["page"], {"what": "fading", "extra_clicks_a_month": round(as_number(row["lost_per_day"]) * MONTH), "queries": [], "mostly": row["mostly"],
                                "biggest_drop": row["biggest_drop"], "last_year_pct": row["last_year_pct"]}, text


def competing(rows):
    for row in rows:
        if row["kind"] == "swapping":
            for page, other in ((row["page"], row["other_page"]), (row["other_page"], row["page"])):
                yield page, {"what": "competing", "extra_clicks_a_month": None, "queries": [row["query"]], "other_page": other, "switches": row["switches"]}, \
                    f"Google changed between it and {other} {row['switches']} times in {row['weeks']} weeks for \"{row['query']}\""


def next_check(items):
    """What to look at first. Two pages that take turns can be why both lose clicks, so that comes before the rest."""
    found = next((figures for figures in items if figures["what"] == "competing"), items[0])
    kind = found["what"]
    if kind == "low_ctr":
        return "search for it and look at what's above you, then at your title and snippet"
    if kind == "near_page_one":
        return "compare the page with the results on page one and see which of your pages link to it"
    if kind == "competing":
        return f"read it next to {found['other_page']} and see whether they answer the same search"
    return {"lower position": f"see what changed on the page and in its results around {found['biggest_drop']}",
            "fewer impressions": "see whether people still search for this, or whether another page of yours shows for it now"}.get(
                found["mostly"], "search for it and look at what's above you, then at your title and snippet")


def by_page(found, moved):
    """[(page, [finding, ...])], the largest estimate first in the list and in each page. Pages that have moved are left out."""
    pages = {}
    for page, figures, text in found:
        if page not in moved:
            pages.setdefault(page, []).append((figures, text))
    size = lambda item: item[0]["extra_clicks_a_month"] or 0
    for items in pages.values():
        items.sort(key=size, reverse=True)
    return sorted(pages.items(), key=lambda entry: (-size(entry[1][0]), entry[0]))


def opportunities(ctx, top=10):
    start, end = ctx["start"], ctx["end"]
    findings = Findings(f"Which pages to work on first: {start}..{end} (search type {ctx['search_type']})")
    results = {}
    for report in ("ctr_gap", "near_page_one", "page_queries", "fading_pages", "page_switching", *LOCAL):
        try:
            results[report] = ctx["run"](report, start_for(report, start, end), end)
            findings.sources.append(results[report]["folder"])
        except SystemExit as error:
            if report in LOCAL:
                findings.limit(f"whether Google has these pages in its index wasn't checked ({error})")
            else:
                findings.add(f"{report} couldn't be worked out: {error}", report, "not_measured", what=report, why=str(error))
    rows = lambda report: results[report]["rows"] if report in results else []
    days = lambda report: results[report]["windows"][0]["days_with_data"].get("searchdata_url_impression", {}).get("now", 0) if report in results else 0

    replaced = {row["page"] if row["latest_page"] != row["page"] else row["other_page"]: row["latest_page"] for row in rows("page_switching") if row["kind"] == "replaced"}
    gone = {row["page"] for row in rows("fading_pages") if as_number(row["clicks_per_day_now"]) < .05 * as_number(row["clicks_per_day_peak"])}
    moved = {page: latest for page, latest in replaced.items() if page in gone}
    problems = {row["key"]: row for row in rows("index_status") if row["level"] == "page"}
    top_queries = {}
    for row in rows("page_queries"):
        top_queries.setdefault(row["page"], []).append(row["query"])

    found = [*low_ctr(rows("ctr_gap"), days("ctr_gap")), *near_page_one(rows("near_page_one"), days("near_page_one")), *fading(rows("fading_pages")), *competing(rows("page_switching"))]
    sources = {"low_ctr": "ctr_gap", "near_page_one": "near_page_one", "fading": "fading_pages", "competing": "page_switching"}
    pages = by_page(found, moved)
    for page, items in pages[:top]:
        largest = items[0][0]
        extra = largest["extra_clicks_a_month"]
        queries = list(dict.fromkeys(query for figures, _text in items for query in figures["queries"])) or top_queries.get(page, [])
        parts = [f"{page}: " + (f"about {extra:,} more clicks a month. " if extra else "no estimate. ")]
        for figures, text in items:
            own = f" (about {figures['extra_clicks_a_month']:,} a month)" if len(items) > 1 and figures["extra_clicks_a_month"] else ""
            parts.append(f"{WHAT[figures['what']]}{own}: {text}. ")
        problem = problems.get(page)
        if problem:
            parts.append(f"Index problem: {problem['problem']} ({problem['state']}). ")
        parts.append(f"Queries: {shown_queries(queries)}. " if queries else "Google names no queries for it in these dates. ")
        check = "inspect the page in Search Console, because the index problem comes first" if problem else next_check([figures for figures, _text in items])
        findings.add("".join(parts) + f"Next: {check}.", ", ".join(dict.fromkeys(sources[figures["what"]] for figures, _text in items)), "page_to_work_on",
                     page=page, extra_clicks_a_month=extra, found=[figures for figures, _text in items], queries=queries,
                     index_problem=problem["problem"] if problem else None, next_check=check)
    if not pages:
        findings.add("No page stands out in these reports.", ", ".join(sources.values()), "nothing_to_work_on")
    if len(pages) > top:
        findings.add(f"{len(pages) - top} more pages have something smaller. They're in the reports.", ", ".join(sources.values()), "more_pages", pages=len(pages) - top)
    if moved:
        findings.add("Left out because another page has taken over: " + "; ".join(f"{page} (now {latest})" for page, latest in moved.items()) + ".", "page_switching", "moved", pages=moved)
    findings.limit("extra clicks are what the page would get if the one thing named were put right and searches stayed as they are. They aren't a forecast")
    findings.limit("a page's estimates can be for the same clicks, so the largest is used and they're never added up. Don't add up the pages either")
    if "ctr_gap" in results or "near_page_one" in results:
        findings.limit("the click rates are your own at each position, from the queries Google names and without brand queries")
    if any(figures["what"] == "fading" for _page, figures, _text in found):
        findings.limit("losing clicks is measured against the page's best 12 weeks in the last 16 months, so its estimate is a full recovery to that")
    for report in results:
        for note in results[report]["notes"]:
            if note.startswith("CHECK"):
                findings.limit(f"{report}: {note[len('CHECK: '):]}")
    for known_break in ctx["cfg"].get("known_breaks", []):
        findings.limit(f"known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}")
    return findings
