"""Regression tests on synthetic data. They need only the Python standard library.

Run from the repository root:  python3 -m unittest discover tests
"""
import pathlib
import re
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "GSC-setup"))
sys.path.insert(0, str(ROOT))
import import_log  # noqa: E402

SITE = "sc-domain:example.com"
BIGQUERY_ONLY = {"url_appearance_breakdown.sql"}   # needs the export's search-appearance columns
LOCAL_ONLY_DIRS = {"bing"}                         # Bing tables exist only in the local copy (basic_bing_pull.py)


from toolkit.demo import schema  # noqa: E402  (one reader of the pull script's SCHEMA)


def new_db(test):
    db = sqlite3.connect(":memory:")
    test.addCleanup(db.close)
    db.executescript(schema())
    import_log.ensure(db)
    return db


def site_row(db, day, query, clicks, impressions, position=5.0, anonymised=0):
    db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)",
               (day, SITE, query, anonymised, "gbr", "WEB", "DESKTOP",
                impressions, clicks, (position - 1) * impressions))


def url_row(db, day, url, query, clicks, impressions, position=5.0, anonymised=0):
    db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (day, SITE, url, query, anonymised, 0, "gbr", "WEB", "DESKTOP",
                impressions, clicks, (position - 1) * impressions))


def run(db, report):
    return db.execute((ROOT / "queries" / report).read_text()).fetchall()


class EveryReportRuns(unittest.TestCase):
    def test_every_read_of_a_table_is_for_one_property(self):
        """BUG-1248: a BigQuery dataset can hold more than one property, and a report without this adds them together."""
        for path in sorted((ROOT / "queries").rglob("*.sql")):
            sql = "\n".join(line.split("--")[0] for line in path.read_text().splitlines())
            with self.subTest(path.name):
                self.assertEqual(len(re.findall(r"(?:FROM|JOIN)\s+`?[\w.-]*searchdata_", sql)), sql.count("site_url = 'sc-domain:example.com'"))

    def test_every_local_report_runs(self):
        db = new_db(self)
        site_row(db, "2026-09-10", "squat", 5, 100)
        url_row(db, "2026-09-10", "https://example.com/blog/a", "squat", 5, 100)
        reports = sorted(p for p in (ROOT / "queries").rglob("*.sql") if p.name not in BIGQUERY_ONLY and p.parent.name not in LOCAL_ONLY_DIRS)
        self.assertGreaterEqual(len(reports), 35)
        for path in reports:
            with self.subTest(report=path.name):
                db.execute(path.read_text()).fetchall()


class NewLost(unittest.TestCase):
    def setUp(self):
        self.db = new_db(self)
        # A: absent before, clicks now.  B: 0 clicks before, clicks now.
        # C: clicks before, 0 clicks now.  D: clicks in both.  E: absent now, clicks before.
        for q, prev, now in (("b", 0, 10), ("c", 10, 0), ("d", 5, 5)):
            site_row(self.db, "2026-08-10", q, prev, 100)
            site_row(self.db, "2026-09-10", q, now, 100)
        site_row(self.db, "2026-09-10", "a", 10, 100)
        site_row(self.db, "2026-08-10", "e", 7, 100)

    def test_zero_click_transitions_count(self):
        got = {(r[1], r[0]) for r in run(self.db, "site/comparisons/site_new_lost_queries.sql")}
        self.assertEqual(got, {("a", "new"), ("b", "new"), ("c", "lost"), ("e", "lost")})

    def test_pages(self):
        db = new_db(self)
        url_row(db, "2026-08-10", "https://example.com/b", "x", 0, 100)
        url_row(db, "2026-09-10", "https://example.com/b", "x", 10, 100)
        url_row(db, "2026-08-10", "https://example.com/c", "x", 10, 100)
        url_row(db, "2026-09-10", "https://example.com/c", "x", 0, 100)
        got = {(r[1], r[0]) for r in run(db, "url/comparisons/url_new_lost_pages.sql")}
        self.assertEqual(got, {("https://example.com/b", "new"), ("https://example.com/c", "lost")})

    def test_a_long_list_of_lost_rows_does_not_hide_the_new_ones(self):
        db = new_db(self)
        for i in range(250):
            for status, day in (("lost", "2026-08-10"), ("new", "2026-09-10")):
                site_row(db, day, f"{status} {i}", 1 + i, 1000)
                url_row(db, day, f"https://example.com/{status}-{i}", "x", 1 + i, 1000)
        for report in ("site/comparisons/site_new_lost_queries.sql", "url/comparisons/url_new_lost_pages.sql"):
            rows = run(db, report)
            with self.subTest(report=report):
                self.assertEqual([r[0] for r in rows], ["lost"] * 100 + ["new"] * 100)
                self.assertEqual([r[3] for r in rows[:100]], list(range(250, 150, -1)))     # the most clicks first
                self.assertEqual([r[2] for r in rows[100:]], list(range(250, 150, -1)))


class Coverage(unittest.TestCase):
    """BUG-1365: with no page data in September, 341 pages with clicks in August were all listed as lost."""
    LISTS = ("site/comparisons/site_new_lost_queries.sql", "url/comparisons/url_new_lost_pages.sql", "site/site_query_movers.sql", "url/url_page_movers.sql")
    COMPARE = [f"{kind}/comparisons/{kind}_compare_{span}.sql" for kind in ("site", "url") for span in ("wow", "mom", "yoy")]

    def site(self, *months, gone=(), search_type="WEB", site=SITE):
        """Ten days of two queries and two pages in each month. The ones in gone aren't there in September."""
        db = new_db(self)
        for month in months:
            for day in range(10, 20):
                for name in ("kept", "other"):
                    if month == 9 and name in gone:
                        continue
                    site_row(db, f"2026-{month:02d}-{day}", name, 3, 100)
                    url_row(db, f"2026-{month:02d}-{day}", f"https://example.com/blog/{name}", "x", 3, 100)
        for table in ("site", "url"):
            db.execute(f"UPDATE searchdata_{table}_impression SET search_type = ?, site_url = ?", (search_type, site))
        return db

    def rows(self, db, report):
        db.row_factory = sqlite3.Row
        return [dict(row) for row in run(db, report)]

    def test_a_period_without_data_gives_one_row_that_says_so(self):
        for months, days, note in (((8,), (0, 10), "no data in the current period"), ((9,), (10, 0), "no data in the previous period"), ((), (0, 0), "no data in either period")):
            db = self.site(*months)
            for report in self.LISTS:
                with self.subTest(report=report, months=months):
                    row, = self.rows(db, report)
                    self.assertEqual((row.pop("days_now"), row.pop("days_prev"), row.pop("note"), row.pop("status", "no data")), (*days, note, "no data"))
                    self.assertEqual(set(row.values()), {None})

    def test_other_data_does_not_fill_a_period(self):
        """Another property or search type with data in September says nothing about this one."""
        for other in ({"search_type": "IMAGE"}, {"site": "sc-domain:example.org"}):
            db = self.site(8)
            for table in ("site", "url"):
                db.executemany(f"INSERT INTO searchdata_{table}_impression VALUES ({','.join('?' * (10 if table == 'site' else 12))})", self.site(9, **other).execute(f"SELECT * FROM searchdata_{table}_impression").fetchall())
            for report in self.LISTS:
                self.assertEqual([row["note"] for row in self.rows(db, report)], ["no data in the current period"], report)

    def test_a_page_that_really_disappeared_is_still_listed(self):
        db = self.site(8, 9, gone=("other",))
        for report in self.LISTS:
            with self.subTest(report=report):
                rows = [row for row in self.rows(db, report) if "other" in (row.get("query") or row.get("url"))]
                self.assertEqual([(row["clicks_now"], row["clicks_prev"], row["days_now"], row["days_prev"], row["note"]) for row in rows], [(0, 30, 10, 10, "")])

    def test_nothing_changed_is_an_empty_list(self):
        for report in self.LISTS[:2]:
            self.assertEqual(self.rows(self.site(8, 9), report), [])

    def test_a_day_with_only_anonymised_queries_is_a_day_with_data(self):
        db = self.site(8)
        site_row(db, "2026-09-10", "", 1, 10, anonymised=1)
        self.assertEqual([(row["days_now"], row["note"]) for row in self.rows(db, self.LISTS[0])], [(1, "")] * 2)

    def test_the_comparisons_give_the_days_with_data(self):
        db = new_db(self)
        for day, url in (("2026-09-23", "/blog/a"), ("2026-09-24", "/blog/a"), ("2026-09-25", "/shop/a"), ("2026-09-20", "/blog/a"), ("2026-08-20", "/blog/a"), ("2025-08-20", "/blog/a")):
            site_row(db, day, "q", 1, 10); url_row(db, day, f"https://example.com{url}", "q", 1, 10)
        for report, days in zip(self.COMPARE, [(3, 1), (4, 1), (5, 1)] * 2):
            row, = self.rows(db, report)
            self.assertEqual((row["days_now"], row["days_prev"]), days, report)
            self.assertEqual(row["clicks_now"], days[0] - report.startswith("url"), report)                  # a day without the folder is still a day with data


class KnownPositions(unittest.TestCase):
    """BUG-1366: a row without a position was left out of the sum and not of the impressions, so the average came out near 1."""
    def rows(self, path, half, none=False):
        """What a file gives when every position is 8. half takes it from half of the rows of each query, page, device and country, and none from all of them."""
        db = new_db(self); db.row_factory = sqlite3.Row
        for day in ("2026-08-20", "2026-08-21", "2025-09-10", "2026-09-17", "2026-09-18", "2026-09-24", "2026-09-25"):
            for query in ("squat", "lunge"):
                for country, device in (("gbr", "DESKTOP"), ("gbr", "MOBILE"), ("usa", "DESKTOP"), ("usa", "MOBILE")):
                    db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,0,?,'WEB',?,300,2,2100.0)", (day, SITE, query, country, device))
                    for url in ("a", "b"):
                        db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,0,0,?,'WEB',?,300,2,2100.0)", (day, SITE, f"https://example.com/blog/{url}", query, country, device))
        for table, column in (("site", "sum_top_position"), ("url", "sum_position")):
            if half or none:
                db.execute(f"UPDATE searchdata_{table}_impression SET {column} = NULL" + ("" if none else " WHERE (country = 'usa') = (device = 'MOBILE')"))
        sql = path.read_text()                                      # position 8 is page one, and the two files that list page two need it to be 18
        return [dict(row) for row in db.execute(sql.replace("avg_position > 10\n", "avg_position > 1\n"))]

    FILES = [path for path in sorted((ROOT / "queries").rglob("*.sql")) if path.parent.name not in LOCAL_ONLY_DIRS and path.name not in BIGQUERY_ONLY and "position" in path.read_text().split("\nWHERE")[0].lower()]

    def test_every_average_is_for_the_impressions_with_a_position(self):
        checked = 0
        for path in self.FILES:
            whole, half, none = self.rows(path, False), self.rows(path, True), self.rows(path, False, none=True)
            averages = [name for name in (whole or [{}])[0] if name in ("avg_position", "position_now", "position_prev")]
            if not averages:
                continue
            checked += 1
            with self.subTest(path.name):
                self.assertEqual([row[name] for row in half for name in averages], [8.0] * len(half) * len(averages))
                shares = [name for name in whole[0] if name.startswith("position_known_pct")]
                self.assertEqual(len(shares), len(averages))
                self.assertEqual([{row[name] for row in rows for name in shares} for rows in (whole, half)], [{100.0}, {50.0}])
                self.assertEqual({row[name] for row in none for name in averages}, {None} if none else set())
                # clicks and impressions don't depend on it, and neither does anything when every position is known
                plain = lambda rows: [{name: value for name, value in row.items() if name not in shares} for row in rows]
                self.assertEqual(plain(half), plain(whole))
        self.assertGreaterEqual(checked, 24)

    def test_a_query_without_a_position_is_not_past_20(self):
        path = ROOT / "queries/site/site_position_buckets.sql"
        bands = lambda rows: {row["bucket"]: (row["queries"], row["impressions"], row["position_known_pct"]) for row in rows}
        self.assertEqual(list(bands(self.rows(path, False))), ["2 (more than 3, up to 10)"])
        self.assertEqual(set(share for _queries, _shown, share in bands(self.rows(path, True)).values()), {50.0})
        self.assertEqual(list(bands(self.rows(path, False, none=True))), ["5 (position not known)"])


class Weekly(unittest.TestCase):
    def test_a_week_across_the_year_end_is_one_week_that_starts_on_monday(self):
        db = new_db(self)
        for day in ("2025-12-29", "2025-12-31", "2026-01-01", "2026-01-04", "2026-01-05"):
            site_row(db, day, "squat", 1, 10)
        rows = run(db, "site/trends/site_trend_weekly.sql")
        self.assertEqual([(r[0], r[1]) for r in rows], [("2025-12-29", 4), ("2026-01-05", 1)])

    def test_url_weekly(self):
        db = new_db(self)
        for day in ("2025-12-31", "2026-01-01"):
            url_row(db, day, "https://example.com/blog/a", "squat", 1, 10)
        rows = run(db, "url/trends/url_trend_weekly.sql")
        self.assertEqual([(r[0], r[1]) for r in rows], [("2025-12-29", 2)])


class StrikingDistance(unittest.TestCase):
    POSITIONS = {"p10": 10.0, "p10_5": 10.5, "p20": 20.0, "p20_5": 20.5}

    def test_site_more_than_10_up_to_20(self):
        db = new_db(self)
        for q, pos in self.POSITIONS.items():
            site_row(db, "2026-09-10", q, 1, 200, position=pos)
        got = {r[0] for r in run(db, "site/site_striking_distance.sql")}
        self.assertEqual(got, {"p10_5", "p20"})

    def test_url_more_than_10_up_to_20(self):
        db = new_db(self)
        for q, pos in self.POSITIONS.items():
            url_row(db, "2026-09-10", "https://example.com/blog/a", q, 1, 200, position=pos)
        got = {r[1] for r in run(db, "url/url_striking_distance.sql")}
        self.assertEqual(got, {"p10_5", "p20"})


class Footprint(unittest.TestCase):
    def test_anonymised_rows_stay_in_totals_but_not_in_the_query_count(self):
        db = new_db(self)
        url_row(db, "2026-09-10", "https://example.com/a", "squat", 3, 30)
        url_row(db, "2026-09-10", "https://example.com/b", "", 2, 20, anonymised=1)
        (month, queries, pages, clicks, impressions), = run(db, "url/trends/url_footprint_trend.sql")
        self.assertEqual((month, queries, pages, clicks, impressions), ("2026-09", 1, 2, 5, 50))


class ImportLog(unittest.TestCase):
    T = "searchdata_site_impression"
    BQ = import_log.bigquery_source("proj", "searchconsole")

    def api_import(self, db, day, rows):
        for i in range(rows):
            site_row(db, day, f"q{i}", 1, 10)
        import_log.record_api(db, self.T, day, SITE, "WEB", rows)

    def test_bigquery_replaces_an_old_api_day(self):
        db = new_db(self)
        self.api_import(db, "2025-01-01", 3)
        self.assertTrue(import_log.bigquery_needs_import(db, self.T, "2025-01-01", SITE, self.BQ, 0, recent=False))
        import_log.record_bigquery(db, self.T, "2025-01-01", SITE, self.BQ, 0, 4)
        self.assertFalse(import_log.bigquery_needs_import(db, self.T, "2025-01-01", SITE, self.BQ, 0, recent=False))

    def test_a_revised_export_is_imported_again(self):
        db = new_db(self)
        import_log.record_bigquery(db, self.T, "2025-01-01", SITE, self.BQ, 0, 4)
        self.assertTrue(import_log.bigquery_needs_import(db, self.T, "2025-01-01", SITE, self.BQ, 1, recent=False))

    def test_imports_are_tracked_per_dataset(self):
        db = new_db(self)
        import_log.record_bigquery(db, self.T, "2025-01-01", SITE, self.BQ, 0, 4)
        other = import_log.bigquery_source("proj", "other_property")
        self.assertTrue(import_log.bigquery_needs_import(db, self.T, "2025-01-01", SITE, other, 0, recent=False))

    def test_api_never_writes_over_bigquery_even_in_the_refresh_window(self):
        db = new_db(self)
        import_log.record_bigquery(db, self.T, "2026-09-10", SITE, self.BQ, 0, 4)
        reason = import_log.api_skip_reason(db, self.T, "2026-09-10", SITE, "WEB", refresh_from="2026-09-01")
        self.assertEqual(reason, "BigQuery imported this day")

    def test_api_refreshes_its_own_recent_days(self):
        db = new_db(self)
        self.api_import(db, "2026-09-10", 2)
        self.assertIsNone(import_log.api_skip_reason(db, self.T, "2026-09-10", SITE, "WEB", "2026-09-01"))

    def test_an_empty_api_day_is_not_fetched_again(self):
        db = new_db(self)
        self.api_import(db, "2025-01-01", 0)
        self.assertEqual(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, "WEB", "2026-09-01"),
                         "imported before")

    def test_a_database_from_before_the_log_is_not_fetched_again(self):
        db = new_db(self)
        site_row(db, "2025-01-01", "squat", 1, 10)
        # API rows (no anonymised rows): the rule from before the log, per search type.
        self.assertEqual(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, "WEB", "2026-09-01"),
                         "imported before the import log")
        self.assertIsNone(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, "IMAGE", "2026-09-01"))
        # Inside the refresh window too: the rows may be BigQuery's from a quiet day.
        self.assertEqual(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, "WEB", "2024-01-01"),
                         "imported before the import log")
        self.assertIsNone(import_log.api_skip_reason(db, self.T, "2025-01-02", SITE, "WEB", "2026-09-01"))
        # Anonymised rows: BigQuery wrote the day, so the API never writes over it.
        site_row(db, "2025-01-01", "", 1, 10, anonymised=1)
        for search_type, refresh_from in (("WEB", "2024-01-01"), ("IMAGE", "2026-09-01")):
            self.assertEqual(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, search_type, refresh_from),
                             "BigQuery rows from before the import log")

    def test_bigquery_replaces_the_api_log_entries(self):
        db = new_db(self)
        self.api_import(db, "2025-01-01", 3)
        import_log.record_bigquery(db, self.T, "2025-01-01", SITE, self.BQ, 0, 4)
        rows = db.execute("SELECT source, search_type FROM import_log").fetchall()
        self.assertEqual(rows, [(self.BQ, "ALL")])


class BigQueryCompatible(unittest.TestCase):
    def test_no_aggregate_of_an_aggregate(self):
        """In HAVING and ORDER BY, BigQuery reads a name as the SELECT alias, so SUM(impressions) next to
        `SUM(impressions) AS impressions` is a SUM of a SUM and the query fails. SQLite accepts it."""
        import re
        for path in sorted((ROOT / "queries").rglob("*.sql")):
            sql = re.sub(r"--.*", "", path.read_text())
            with self.subTest(path=path.name):
                for m in re.finditer(r"\b(?:HAVING|ORDER\s+BY)\b(.*?)(?=\bORDER\s+BY\b|\bLIMIT\b|;|\Z)", sql, re.I | re.S):
                    select = sql[sql.upper().rindex("SELECT", 0, m.start()):m.start()]              # the SELECT it belongs to
                    aliases = set(re.findall(r"\b(?:SUM|COUNT|MIN|MAX|AVG)\([^()]*\)\s+AS\s+(\w+)", select, re.I))
                    for inside in re.findall(r"\b(?:SUM|COUNT|MIN|MAX|AVG)\(([^()]*)\)", m[1], re.I):
                        self.assertFalse(aliases & set(re.findall(r"\w+", inside)), f"{inside} is an aggregate already: {m[0].strip()}")

    def test_no_report_uses_a_bare_union(self):
        """BigQuery rejects UNION without ALL or DISTINCT; SQLite has no UNION DISTINCT, so reports use UNION ALL."""
        import re
        for path in (ROOT / "queries").rglob("*.sql"):
            with self.subTest(report=path.name):
                self.assertIsNone(re.search(r"\bUNION\b(?!\s+(ALL|DISTINCT)\b)", path.read_text(), re.I))


class YearOverYear(unittest.TestCase):
    def test_previous_period_is_364_days_back_on_the_same_weekdays(self):
        import datetime as dt, re
        for path in (ROOT / "queries").rglob("*yoy*.sql"):
            with self.subTest(report=path.name):
                (a, b), (c, d) = [tuple(dt.date.fromisoformat(x) for x in m)
                                  for m in dict.fromkeys(re.findall(r"BETWEEN '([0-9-]+)' AND '([0-9-]+)'", path.read_text()))]
                self.assertEqual((a - c).days, 364)
                self.assertEqual((b - d).days, 364)
                self.assertEqual(a.weekday(), c.weekday())


class Movers(unittest.TestCase):
    def test_the_two_default_periods_have_the_same_number_of_days(self):
        import datetime as dt, re
        for report in ("site/site_query_movers.sql", "url/url_page_movers.sql"):
            periods = list(dict.fromkeys(re.findall(r"BETWEEN '([\d-]+)' AND '([\d-]+)'", (ROOT / "queries" / report).read_text())))
            days = [(dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days for a, b in periods]
            with self.subTest(report=report):
                self.assertEqual((len(days), len(set(days))), (2, 1), periods)

    def test_each_page_appears_once_whatever_period_it_is_in(self):
        db = new_db(self)
        url_row(db, "2026-08-10", "https://example.com/both", "x", 5, 50)
        url_row(db, "2026-09-10", "https://example.com/both", "x", 9, 50)
        url_row(db, "2026-09-10", "https://example.com/now", "x", 4, 50)
        url_row(db, "2026-08-10", "https://example.com/before", "x", 7, 50)
        rows = run(db, "url/url_page_movers.sql")
        self.assertEqual(sorted((r[0], r[3]) for r in rows),
                         [("https://example.com/before", -7), ("https://example.com/both", 4), ("https://example.com/now", 4)])


if __name__ == "__main__":
    unittest.main()
