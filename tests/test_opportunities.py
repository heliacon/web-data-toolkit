"""The list of pages to work on first, on a made-up site where the right answers were built in."""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "site")]
import showcase  # noqa: E402
from toolkit import insights as I  # noqa: E402
from toolkit import opportunities as O  # noqa: E402
from toolkit import run  # noqa: E402
from toolkit.summary import summary  # noqa: E402

HOME = f"https://{showcase.HOST}"
CFG = {"query_classes": {"brand_regex": "acme"}}


def row(query, clicks, impressions, position, url="https://a.com/x"):
    return {"url": url, "query": query, "clicks": clicks, "impressions": impressions, "position_sum": (position - 1) * impressions}


def context(**reports):
    """A playbook's context where each report gives the rows in reports, or stops with a message when that is a string."""
    asked = {}

    def go(name, start, end, *_more, **_opts):
        asked[name] = (start, end)
        given = reports.get(name, [])
        if isinstance(given, str):
            raise SystemExit(given)
        return {"rows": given, "notes": [], "folder": name, "windows": [{"days_with_data": {"searchdata_url_impression": {"now": 28}}}]}
    return {"run": go, "start": "2026-11-02", "end": "2026-11-29", "compare": "previous", "search_type": "WEB", "cfg": {}, "asked": asked}


def fading(page, peak=20.0, now=10.0, **more):
    return dict({"page": page, "kind": "fading", "peak": "2026-01-01..2026-03-25", "clicks_per_day_peak": peak, "clicks_per_day_now": now, "lost_per_day": peak - now,
                 "mostly": "lower position", "biggest_drop": "2026-06-01", "last_year_pct": -40.0}, **more)


def near(query, page, extra):
    return {"query": query, "page": page, "clicks": 1, "impressions": 900, "position": 12.0, "aim": 8, "extra_clicks": extra}


def swap(kind="swapping", **more):
    return dict({"query": "q", "kind": kind, "switches": 4, "weeks": 20, "page": "A", "other_page": "B", "latest_page": "B"}, **more)


def pages_of(findings):
    return {entry["figures"]["page"]: entry["figures"] for entry in findings.data if entry["name"] == "page_to_work_on"}


class ExampleSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); folder = pathlib.Path(cls.tmp.name)
        showcase.make_growth(folder)
        cls.config, out = str(folder / "growth.json"), io.StringIO()
        with contextlib.redirect_stdout(out):
            run.main(["ask", "opportunities", *("--start", showcase.LAST_28[0], "--end", showcase.LAST_28[1]), "--config", cls.config, "--out", str(folder / "runs"), "--json"])
        cls.said = json.loads(out.getvalue().strip().splitlines()[-1])
        cls.pages = {entry["figures"]["page"][len(HOME):]: entry["figures"] for entry in cls.said["data"] if entry["name"] == "page_to_work_on"}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_built_in_problems_are_found_for_the_right_reason(self):
        found = {page: [one["what"] for one in figures["found"]] for page, figures in self.pages.items()}
        self.assertEqual(found["/guides/camp-coffee/"], ["low_ctr"])
        self.assertEqual(found["/guides/best-tents-2025/"], ["fading"])
        self.assertEqual(found["/guides/knots/"], ["fading"])
        self.assertEqual(found["/shop/camping-chairs/"], ["fading", "competing"])
        self.assertIn("2026-07-13", self.pages["/guides/knots/"]["next_check"])
        self.assertIn("/guides/best-camping-chairs/", self.pages["/shop/camping-chairs/"]["next_check"])

    def test_a_seasonal_page_and_one_that_redirects_are_not_listed(self):
        self.assertNotIn("/guides/keeping-cool/", self.pages)
        self.assertNotIn("/shop/trail-shoes-old/", self.pages)
        moved = next(entry["figures"]["pages"] for entry in self.said["data"] if entry["name"] == "moved")
        self.assertEqual(moved, {f"{HOME}/shop/trail-shoes-old/": f"{HOME}/shop/trail-shoes/"})

    def test_the_order_is_extra_clicks_a_month_and_every_page_has_its_queries(self):
        sizes = [figures["extra_clicks_a_month"] for figures in self.pages.values()]
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        self.assertTrue(all(figures["queries"] for figures in self.pages.values()))
        # built with a fifth of the clicks, so the month is short of about four times what it got
        self.assertAlmostEqual(self.pages["/guides/camp-coffee/"]["extra_clicks_a_month"] / (574 / 28 * O.MONTH), 4, delta=.4)

    def test_the_pack_hides_the_queries_in_the_findings(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run.main(["pack", self.said["saved"], "--redact-queries", "--config", self.config])
        text = pathlib.Path(out.getvalue().strip().splitlines()[-1]).read_text()
        for page in self.pages.values():
            for query in page["queries"]:
                self.assertNotIn(f'"{query}"', text)


class OnePage(unittest.TestCase):
    def test_estimates_of_one_page_are_not_added_up(self):
        found = O.opportunities(context(fading_pages=[fading("A")], near_page_one=[near("q", "A", 100.0), near("r", "A", 40.0)]))
        page = pages_of(found)["A"]
        self.assertEqual([one["extra_clicks_a_month"] for one in page["found"]], [304, 152])        # 10 a day, and 140 in 28 days
        self.assertEqual(page["extra_clicks_a_month"], 304)

    def test_a_replaced_page_is_left_out_only_when_its_clicks_have_gone(self):
        replaced = [swap("replaced")]
        self.assertNotIn("A", pages_of(O.opportunities(context(page_switching=replaced, fading_pages=[fading("A", now=0.0)]))))
        self.assertIn("A", pages_of(O.opportunities(context(page_switching=replaced, fading_pages=[fading("A", now=10.0)]))))      # it lost one query and has others

    def test_pages_that_take_turns_have_no_estimate_and_name_each_other(self):
        pages = pages_of(O.opportunities(context(page_switching=[swap()])))
        self.assertEqual({page: (figures["extra_clicks_a_month"], figures["found"][0]["other_page"]) for page, figures in pages.items()}, {"A": (None, "B"), "B": (None, "A")})

    def test_an_index_problem_comes_first(self):
        problem = [{"level": "page", "key": "A", "problem": "not indexed", "state": "Crawled - currently not indexed"}]
        page = pages_of(O.opportunities(context(fading_pages=[fading("A")], index_status=problem)))["A"]
        self.assertEqual(page["index_problem"], "not indexed")
        self.assertIn("inspect the page", page["next_check"])

    def test_a_report_that_cannot_run_is_said_and_the_rest_still_runs(self):
        found = O.opportunities(context(fading_pages="needs at least 168 days", index_status="no table", near_page_one=[near("q", "A", 100.0)]))
        self.assertIn("A", pages_of(found))
        self.assertEqual([entry["figures"]["what"] for entry in found.data if entry["name"] == "not_measured"], ["fading_pages"])
        self.assertTrue(any("wasn't checked" in limit for limit in found.limits))

    def test_nothing_found_says_so(self):
        found = O.opportunities(context())
        self.assertEqual(summary(found.as_data()), ["No page stands out in these dates."])

    def test_the_long_reports_read_further_back_and_never_less_than_was_asked(self):
        ctx = context()
        O.opportunities(ctx)
        self.assertEqual({name: dates[0] for name, dates in ctx["asked"].items() if dates[0] != "2026-11-02"}, {"fading_pages": "2025-08-11", "page_switching": "2026-06-01"})
        self.assertEqual(O.start_for("fading_pages", "2024-01-01", "2026-11-29"), "2024-01-01")

    def test_only_ten_pages_are_listed_and_the_rest_are_counted(self):
        found = O.opportunities(context(near_page_one=[near(f"q{n}", f"P{n:02d}", 100.0 + n) for n in range(13)]))
        self.assertEqual(list(pages_of(found)), [f"P{n:02d}" for n in range(12, 2, -1)])
        self.assertEqual(found.figures("more_pages"), {"pages": 3})
        self.assertEqual(len(summary(found.as_data())), 5)


class NearPageOne(unittest.TestCase):
    curve = [row(f"q{n}", 100, 1000, 8) for n in range(4)]

    def found(self, *rows):
        return {(r["query"], r["page"]): r for r in I.derive_near_page_one(self.curve + list(rows), CFG, None, None, [], {})[0]}

    def test_the_estimate_is_your_own_click_rate_at_position_8(self):
        found = self.found(row("far", 10, 1000, 12), row("page one", 10, 1000, 10), row("page three", 1, 1000, 21))
        self.assertEqual([key[0] for key in found], ["far"])
        self.assertAlmostEqual(found["far", "https://a.com/x"]["extra_clicks"], 90, delta=.1)

    def test_a_query_counts_for_one_page_only(self):
        self.assertEqual(set(self.found(row("two", 1, 1000, 12, "https://a.com/1"), row("two", 1, 500, 14, "https://a.com/2"))), {("two", "https://a.com/1")})
        # the page Google shows most is already on page one, so there's nothing to gain from the other
        self.assertEqual(self.found(row("two", 50, 1000, 6, "https://a.com/1"), row("two", 1, 500, 14, "https://a.com/2")), {})

    def test_with_no_query_on_page_one_there_is_nothing_to_compare_with(self):
        with self.assertRaisesRegex(ValueError, "no click rate of your own"):
            I.derive_near_page_one([row("far", 10, 1000, 12)], CFG, None, None, [], {})

    def test_the_chart_does_not_call_an_estimate_a_change(self):
        from toolkit.charts import diverging
        rows = [{"q": name, "extra": 5.0} for name in "abc"]
        self.assertNotIn("change in", diverging(rows, "q", "extra", "extra clicks", changes=False).lower())
        self.assertIn("change in extra clicks", diverging(rows, "q", "extra", "extra clicks"))

    def test_each_page_gets_its_top_queries(self):
        rows = [row(name, clicks, 100, 3, page) for name, clicks, page in (("a", 1, "https://a.com/1"), ("b", 9, "https://a.com/1"), ("c", 5, "https://a.com/1"), ("d", 2, "https://a.com/1"), ("e", 0, "https://a.com/2"))]
        self.assertEqual([r["query"] for r in I.derive_page_queries(rows, CFG, None, None, [], {})[0]], ["b", "c", "d", "e"])


if __name__ == "__main__":
    unittest.main()
