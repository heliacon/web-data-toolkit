"""What changed in Google's index between your checks, and your sitemap against the pages Google shows. Both read what
GSC-setup/basic_index_check.py keeps. The reports register themselves in reports.REPORTS."""
from . import insights as I
from . import lists
from . import reports as R
from .reports import D, URL, Report

HISTORY, SITEMAP = "index_history", "sitemap_pages"
LATE = 7                                        # days after your last day that a check still counts, because search data is a few days behind


def clicks_sql(cfg, d, a, excluded, st):
    return f"SELECT url AS clicked, SUM(clicks) AS clicks, SUM(impressions) AS impressions FROM {URL} WHERE {R._common(cfg, d, a, a, excluded, st)} GROUP BY 1"


def checks_sql(cfg, d, a, b, excluded, st):
    site = d.string(cfg["site_url"])
    return (f"SELECT h.url, h.checked_at, h.verdict, h.coverage_state, h.google_canonical, COALESCE(c.clicks, 0) AS clicks, COALESCE(c.impressions, 0) AS impressions, s.first_seen, "
            f"(SELECT MIN(first_seen) FROM {SITEMAP} WHERE site_url = {site}) AS sitemap_start FROM {HISTORY} h LEFT JOIN ({clicks_sql(cfg, d, a, excluded, st)}) c ON c.clicked = h.url "
            f"LEFT JOIN {SITEMAP} s ON s.site_url = h.site_url AND s.url = h.url WHERE h.site_url = {site} AND SUBSTR(h.checked_at, 1, 10) <= '{a[1] + R.dt.timedelta(days=LATE)}'")


def rows_in(table):
    return lambda cfg, d, a, b, excluded, st: (f"SELECT '{table}' AS source_table, 'now' AS period, COUNT(*) AS days FROM {table} WHERE site_url = {d.string(cfg['site_url'])}"
                                                    f"\n UNION ALL \n{R.page_days_sql(cfg, d, a, excluded, st)}")


def derive_changes(raw, cfg, a, b, excluded, ndays):
    if not raw:
        raise ValueError(f"no pages were checked up to {LATE} days after {a[1]}: run GSC-setup/basic_index_check.py")
    pages, out, once, old, quiet, measured = {}, [], 0, 0, 0, R.has_page_data(ndays)
    for row in raw:
        pages.setdefault(row["url"], []).append(row)
    day, inside = lambda row: row["checked_at"][:10], lambda row: row["verdict"] == "PASS"
    for url, checks in pages.items():
        checks.sort(key=lambda row: row["checked_at"])
        now, earlier = checks[-1], [row for row in checks if day(row) < str(a[0])]
        before = earlier[-1] if earlier else checks[0]
        base = {"page": url, "clicks": now["clicks"] if measured else None, "impressions": now["impressions"] if measured else None, "state_before": before["coverage_state"], "state_now": now["coverage_state"], "checked_before": day(before), "checked_now": day(now)}
        once += len(checks) == 1
        old += before is now and len(checks) > 1
        if inside(before) != inside(now):
            row = dict(base, what="came in" if inside(now) else "dropped out")
            first = next((n for n, check in enumerate(checks) if inside(check)), None)
            # The day a page was put in the sitemap is only known when an earlier read didn't have it.
            # A page that was in the index before that came back, so there's no time to the first index to give.
            if inside(now) and first and now["first_seen"] and now["first_seen"][:10] > now["sitemap_start"][:10] and day(checks[first]) >= now["first_seen"][:10]:
                since = D(now["first_seen"][:10])
                row.update(days_least=max(0, (D(day(checks[first - 1])) - since).days), days_most=(D(day(checks[first])) - since).days)
            out.append(row)
        elif measured and inside(now) and not now["clicks"]:
            quiet += 1
            out.append(dict(base, what="indexed, no clicks"))
    order = {"dropped out": 0, "came in": 1, "indexed, no clicks": 2}
    out.sort(key=lambda row: (order[row["what"]], -(row["clicks"] or 0), -(row["impressions"] or 0), row["page"]))
    out = [{"what": row.pop("what"), **row, "days_least": row.get("days_least"), "days_most": row.get("days_most")} for row in out]
    dropped, came = (sum(row["what"] == what for row in out) for what in ("dropped out", "came in"))
    return out, [f"of the {len(pages)} pages checked, up to {LATE} days after {a[1]}, {dropped} dropped out of the index, {came} came in" + (f" and {quiet} are indexed and had no clicks in your dates" if measured else ". Which of the others had clicks isn't known"),
                 *([f"CHECK: {once} of them have one check only, so nobody can say if they changed. Run GSC-setup/basic_index_check.py every week"] if once else []),
                 *([f"CHECK: {old} of them haven't been checked since {a[0]}, so a change after that isn't in here"] if old else []),
                 "a change happened at some point between the two checks. days_least and days_most are how long a page took to get in after it was first in your sitemap",
                 "clicks are from the searches Google names, so a page with none can still have had a few"]


def sitemap_sql(cfg, d, a, b, excluded, st):
    site = d.string(cfg["site_url"])
    return (f"SELECT 'sitemap' AS kind, url, first_seen, last_seen, NULL AS state, 0 AS clicks, 0 AS impressions FROM {SITEMAP} WHERE site_url = {site}\n UNION ALL \n"
            f"SELECT 'shown' AS kind, clicked, NULL, NULL, NULL, clicks, impressions FROM ({clicks_sql(cfg, d, a, excluded, st)}) q WHERE impressions > 0\n UNION ALL \n"
            f"SELECT 'state' AS kind, url, NULL, NULL, coverage_state, 0, 0 FROM {I.INDEX} WHERE site_url = {site}\n UNION ALL \n"
            f"SELECT 'unread' AS kind, sitemap, NULL, NULL, NULL, 0, 0 FROM sitemap_status WHERE site_url = {site} AND COALESCE(read_error, '') <> ''")


def derive_sitemap(raw, cfg, a, b, excluded, ndays):
    host, kinds = cfg.get("host", ""), {"sitemap": {}, "shown": {}, "state": {}, "unread": {}}
    for row in sorted((row for row in raw if row["url"]), key=lambda row: (row["last_seen"] or "", row["url"]), reverse=True):        # /a and /a/ are one page, and the latest read says whether it's in there
        kept = kinds[row["kind"]].setdefault(lists.url_key(row["url"], host), dict(row, clicks=0, impressions=0))
        kept["first_seen"] = min(kept["first_seen"] or "", row["first_seen"] or "")
        kept["clicks"], kept["impressions"] = kept["clicks"] + (row["clicks"] or 0), kept["impressions"] + (row["impressions"] or 0)
    listed, shown, states, unread = kinds["sitemap"], kinds["shown"], kinds["state"], kinds["unread"]
    if not listed:
        raise ValueError("no sitemap pages for this property: run GSC-setup/basic_index_check.py")
    if not shown:
        raise ValueError("no page was shown in this period")
    latest = max(row["last_seen"] for row in listed.values())
    current = {key: row for key, row in listed.items() if row["last_seen"] == latest or unread}
    state = lambda key: states.get(key, {}).get("state") or ""
    out = [{"what": "shown, not in the sitemap", "page": I.page_of(row["url"]), "clicks": row["clicks"], "impressions": row["impressions"], "state": state(key), "in_sitemap_since": ""} for key, row in shown.items() if key not in current]
    out.sort(key=lambda row: (-row["clicks"], -row["impressions"], row["page"]))
    missing = [{"what": "in the sitemap, not shown", "page": row["url"], "clicks": 0, "impressions": 0, "state": state(key), "in_sitemap_since": row["first_seen"][:10]} for key, row in current.items() if key not in shown]
    return out + sorted(missing, key=lambda row: row["page"]), [
        f"{len(current) - len(missing)} of the {len(current)} pages in your sitemaps were shown in your dates, and {len(out)} pages were shown that aren't in one. The sitemaps were read on {latest[:10]}",
        *([f"CHECK: {len(unread)} sitemap{'' if len(unread) == 1 else 's'} couldn't be read, so a page listed as not in a sitemap can be in that one"] if unread else []),
        "state is from your last index check and empty for pages you haven't checked", "not shown means that no search Google names showed the page in your dates. It can still be in the index"]


CURRENT_ONLY = ("index_changes", "sitemap_gaps")
R.REPORTS.update({
    "index_changes": Report(checks_sql, derive_changes, "pages that dropped out of Google's index or came in between your checks, how long that took, and indexed pages with no clicks (local copy; needs basic_index_check.py)",
                            plan=lambda *asked: I.only_current(*asked), table=HISTORY, days=rows_in(HISTORY), local=True),
    "sitemap_gaps": Report(sitemap_sql, derive_sitemap, "pages in your sitemap that Google didn't show, and pages it showed that aren't in one (local copy; needs basic_index_check.py)",
                           plan=lambda *asked: I.only_current(*asked), table=SITEMAP, days=rows_in(SITEMAP), local=True),
})
