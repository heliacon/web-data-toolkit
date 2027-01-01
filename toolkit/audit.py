"""Every page in one of ten groups by what the data says about it, with the reason. A page goes in the first group that fits, in the order of
GROUPS. Nothing here says that a page should go: search data doesn't know what a page is for."""
import datetime as dt

from . import lists
from .findings import Findings, as_number
from .opportunities import LOCAL, competing, days_asked, enough, gone_pages, low_ctr, near_page_one, start_for

NEW, MOST = 90, .8                              # days a page is new, and the share of the clicks that the pages to protect bring
GROUPS = {
    "check indexing": "pages Google doesn't have in its index, or where it chose another page",
    "no data": "pages in your list with no row in the search data",
    "too early": f"pages less than {NEW} days old",
    "seasonal": "pages that are down from their best, but not on the same weeks last year",
    "refresh": "pages that have been losing clicks for months",
    "consolidate": "pages that take turns with another page for the same search",
    "improve": "pages with a low click rate for their position, or just off page one",
    "review": "pages where something happened that only you can judge",
    "not known": "pages without data in these dates, so their clicks say nothing",
    "no traffic": "pages that Google showed and nobody clicked in all of the data",
    "protect": f"the pages behind {MOST:.0%} of your clicks, when nothing is wrong with them",
    "leave": "pages with some clicks where nothing stands out",
}
NEXT = {"check indexing": "inspect them in Search Console", "no data": "see whether they're linked to and in your sitemap", "too early": "look again in three months", "seasonal": "get them ready before their season",
        "refresh": "see what changed on them or in their results", "consolidate": "read the two pages side by side", "improve": "look at the title and what ranks above them",
        "review": "read the reason beside each one", "not known": "pull the days that are missing and run this again", "no traffic": "see whether people reach them another way before you decide anything", "protect": "take care when you change them", "leave": "nothing"}


def to_protect(pages):
    """The fewest pages that bring most of the clicks."""
    total, so_far, out = sum(row["clicks"] for row in pages), 0, set()
    for row in sorted(pages, key=lambda row: (-row["clicks"], row["page"])):
        if not row["clicks"] or so_far >= MOST * total:
            break
        so_far += row["clicks"]
        out.add(row["page"])
    return out


def is_new(row, end):
    """Whether a page is new, from its own date or from the day Google first showed it. A page that was there when the data starts has no known age."""
    since = str(dt.date.fromisoformat(end) - dt.timedelta(days=NEW - 1))
    if row["published"]:
        return row["published"] >= since
    known = row["data_start"] and row["first_seen"] > str(dt.date.fromisoformat(row["data_start"]) + dt.timedelta(days=27))
    return bool(known and row["first_seen"] >= since)


def one_name(pages, host):
    """A function that gives rows with every page written as in pages, so that http, https and a slash at the end don't make two of one page."""
    names = {lists.url_key(row["page"], host): row["page"] for row in pages}
    name = lambda url: names.get(lists.url_key(url, host), url) if url else url

    def respell(rows):
        out = [{column: name(value) if column in ("page", "other_page", "latest_page", "google_canonical", "user_canonical") else value for column, value in row.items()} for row in rows]
        return [row for row in out if not row.get("other_page") or row["page"] != row["other_page"]]
    return name, respell


def index_problems(rows, name):
    """{page: its row in index_status}. An address that Google only swapped for another spelling of the same page has no problem."""
    out = {}
    for row in rows:
        page = name(row["key"])
        written = page == row["key"]
        if row["level"] != "page" or row.get("another_spelling_is_fine") == "yes" or not written and (row["state"] == "Page with redirect" or row["google_canonical"] and name(row["google_canonical"]) == page):
            continue
        if written or page not in out:
            out[page] = dict(row, key=page, google_canonical=name(row["google_canonical"]))
    return out


def content_audit(ctx, top=3):
    start, end, search_type = ctx["start"], ctx["end"], ctx["search_type"]
    findings, results = Findings(f"What to do with each page: {start}..{end} (search type {search_type})"), {}
    results["page_list"] = ctx["run"]("page_list", start, end)
    for report in ("fading_pages", "page_switching", "ctr_gap", "near_page_one", *LOCAL):
        try:
            results[report] = ctx["run"](report, start_for(report, start, end), end)
        except (SystemExit, ValueError) as error:
            findings.limit(f"whether Google has the pages in its index wasn't checked ({error})" if report in LOCAL else f"{report} couldn't be worked out, so nothing is sorted by it: {error}")
    findings.sources += [result["folder"] for result in results.values()]
    gaps = [note[len("CHECK: "):] for note in results["page_list"]["notes"] if note.startswith("CHECK: page data is missing")]
    pages, out = results["page_list"]["rows"], []
    measured = not pages or pages[0]["clicks"] is not None
    # What's wrong with the data comes before anything else, because every group below the index check rests on clicks.
    findings.limits[:0] = [gap if measured else gap.split(", so clicks")[0] + ". Recommendations based on traffic aren't available, so only the index check, pages without any data and new pages are sorted" for gap in gaps]
    name, respell = one_name(pages, ctx["cfg"].get("host", ""))
    rows = lambda report: respell(results[report]["rows"]) if report in results else []
    days = lambda report: results[report]["windows"][0]["days_with_data"].get("searchdata_url_impression", {}).get("now", 0) if report in results else 0
    problems = index_problems(rows("index_status"), name)
    falling = {}
    for row in rows("fading_pages"):
        if as_number(row["lost_per_day"]) > as_number(falling.get(row["page"], row)["lost_per_day"]) or row["page"] not in falling:
            falling[row["page"]] = row
    redirects, hardly = gone_pages(list(falling.values()), rows("page_switching"), problems)
    swaps = {page: figures for page, figures, _text in competing(rows("page_switching"))}
    weak = {}
    asked = days_asked(start, end, ctx.get("exclude"))
    there = max([days(report) for report in ("ctr_gap", "near_page_one") if report in results], default=asked)
    if not enough(there, asked):
        findings.limit(f"no page is in the group improve, because there's page data for {there} of {asked} day{'' if asked == 1 else 's'} and that's too few to judge a click rate by")
    for page, _figures, text in [*low_ctr(rows("ctr_gap"), days("ctr_gap")), *near_page_one(rows("near_page_one"), days("near_page_one"))] if enough(there, asked) else []:
        weak.setdefault(page, text)
    best = to_protect(pages) if measured else set()
    for row in pages:
        page, down = row["page"], falling.get(row["page"])
        problem = problems.get(page)
        if page in redirects or problem and problem["state"] == "Page with redirect":
            group, why = "review", "it redirects" + (f" to {redirects[page]}" if redirects.get(page) else "")
        elif problem:
            group, why = "check indexing", f"{problem['problem']} ({problem['state']})"
        elif row["seen"] == "never":
            group, why = "no data", "no row for it in the search data"
        elif is_new(row, end):
            group, why = "too early", f"published {row['published']}" if row["published"] else f"first impression on {row['first_seen']}"
        elif not measured:
            group, why = "not known", "there's no page data for these dates"
        elif down and down["kind"] == "seasonal" and not hardly.get(page):
            group, why = "seasonal", f"{down['clicks_per_day_now']} clicks a day now, {down['clicks_per_day_peak']} at its best ({down['peak']}), and last year was the same"
        elif page in hardly:
            group, why = "review", "Google hardly shows it any more" + (f", and {hardly[page]} shows for its searches now" if hardly[page] else "")
        elif down and down["kind"] == "fading" and down["last_year_clicks_per_day"] is not None:
            group, why = "refresh", f"from {down['clicks_per_day_peak']} clicks a day at its best ({down['peak']}) to {down['clicks_per_day_now']} now, mostly through {down['mostly']}"
        elif page in swaps:
            group, why = "consolidate", f"takes turns with {swaps[page]['other_page']} for \"{swaps[page]['queries'][0]}\""
        elif page in weak:
            group, why = "improve", weak[page]
        elif down and down["kind"] == "fading":
            group, why = "review", f"down from {down['clicks_per_day_peak']} to {down['clicks_per_day_now']} clicks a day, with no last year to tell whether it's the season"
        elif not row["clicks_all"]:
            group, why = "no traffic", f"{row['impressions_all']:,} impressions and no clicks since {row['first_seen']}"
        elif not row["clicks"]:
            group, why = "review", f"it had {row['clicks_all']:,} clicks before and none in these dates"
        else:
            group, why = ("protect", "one of the pages that bring most of your clicks") if page in best else ("leave", "nothing stands out")
        out.append({"group": group, "page": page, "clicks": row["clicks"], "impressions": row["impressions"], "clicks_all": row["clicks_all"], "why": why, "in_list": row["in_list"]})
    order = list(GROUPS)
    out.sort(key=lambda row: (order.index(row["group"]), -(row["clicks"] or 0), -row["clicks_all"], row["page"]))
    folder = ctx["table"]("audit_pages", out, ["a page is in the first group that fits, in the order they're shown", "clicks and impressions are for your dates and clicks_all is for all of the data"], start, end)
    findings.sources.append(folder)
    for group, what in GROUPS.items():
        found = [row for row in out if row["group"] == group]
        if found:
            clicks = sum(row["clicks"] for row in found) if measured else None
            findings.add(f"{group.capitalize()} ({what}): {len(found):,} page{'' if len(found) == 1 else 's'}" + (f" with {clicks:,} clicks. " if measured else ". ") + " ".join(f"{row['page']}: {row['why']}." for row in found[:top])
                         + (f" The other {len(found) - top:,} are in audit_pages." if len(found) > top else "") + f" Next: {NEXT[group]}.", "audit_pages", "audit_group", group=group, pages=len(found), clicks=clicks, first=[row["page"] for row in found[:top]])
    findings.limit("search data doesn't know what a page is for. Support pages, legal pages and pages people reach another way can be fine without a click from Google, so nothing here says to remove one")
    findings.limit("no data and no traffic aren't the same: a page with no data has no row in the search data, though Google may have shown it for searches it doesn't name, and a page with no traffic has impressions and no clicks")
    if not any(row["in_list"] for row in pages):
        findings.limit("without a list of your pages, the ones with no impressions are missing. Add --file with a sitemap or a list from your CMS")
    for result in results.values():
        for note in result["notes"]:
            if note.startswith("CHECK"):
                findings.limit(note[len("CHECK: "):])
    return findings
