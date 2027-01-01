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
                 "mostly": "lower position", "biggest_drop": "2026-06-01", "last_year_pct": -40.0, "last_year_clicks_per_day": 16.0, "shown_last_4_weeks_pct": 60.0}, **more)


def near(query, page, extra):
    return {"query": query, "page": page, "clicks": 1, "impressions": 900, "position": 12.0, "aim": 8, "extra_clicks": extra}


def swap(kind="swapping", **more):
    return dict({"query": "q", "kind": kind, "switches": 4, "weeks": 20, "page": "A", "other_page": "B", "latest_page": "B", "page_weeks": 10, "page_clicks": 700, "other_weeks": 10, "other_clicks": 700}, **more)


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
        moved = next(entry["figures"]["pages"] for entry in self.said["data"] if entry["name"] == "redirected")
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

    def gone(self, **reports):
        found = O.opportunities(context(**reports))
        return found.figures("gone"), pages_of(found)

    def test_a_page_google_hardly_shows_any_more_is_not_work(self):
        # redirected long before the weeks page_switching reads, so nothing says where it went
        left_out, pages = self.gone(fading_pages=[fading("A", now=0.0, shown_last_4_weeks_pct=0.0), fading("C", shown_last_4_weeks_pct=5.0)])
        self.assertEqual((left_out, set(pages)), ({"pages": {"A": None}}, {"C"}))
        # weeks of its old clicks are still in the 12-week average
        self.assertEqual(self.gone(fading_pages=[fading("A", now=10.0, shown_last_4_weeks_pct=4.9)], page_switching=[swap("replaced")])[0], {"pages": {"A": "B"}})
        # a query that brought it no clicks doesn't say where the page went
        self.assertEqual(self.gone(fading_pages=[fading("A", shown_last_4_weeks_pct=0.0)], page_switching=[swap("replaced", page_clicks=0)])[0], {"pages": {"A": None}})

    def test_both_older_pages_of_a_chain_have_been_replaced(self):
        chain = [swap("replaced", page="B", other_page="A", latest_page="C")]
        self.assertEqual(O.replacements(chain), {("q", "A"): "C", ("q", "B"): "C"})
        self.assertEqual(O.replacements([swap("replaced", page="A", other_page="B", latest_page="A")]), {("q", "B"): "A"})
        self.assertEqual(O.replacements([swap()]), {})

    def test_a_page_that_redirects_is_left_out_whatever_its_numbers_say(self):
        redirect = [{"level": "page", "key": "A", "problem": "Google chose another page", "state": "Page with redirect", "google_canonical": "N"}]
        found = O.opportunities(context(fading_pages=[fading("A")], index_status=redirect))
        self.assertEqual((found.figures("redirected"), found.figures("gone"), pages_of(found)), ({"pages": {"A": "N"}}, None, {}))
        self.assertNotIn("hardly", " ".join(text for text, _source in found.items))
        # a redirect that Google no longer shows is said once, as a redirect
        both = O.opportunities(context(fading_pages=[fading("A", shown_last_4_weeks_pct=0.0)], index_status=redirect))
        self.assertEqual((both.figures("redirected"), both.figures("gone")), ({"pages": {"A": "N"}}, None))

    def test_a_page_that_vanished_because_of_an_index_problem_stays_in_the_list(self):
        noindex = {"level": "page", "key": "A", "problem": "not indexed", "state": "Excluded by 'noindex' tag", "google_canonical": None}
        vanished = fading("A", now=0.0, shown_last_4_weeks_pct=0.0)
        found = O.opportunities(context(fading_pages=[vanished], index_status=[noindex]))
        self.assertEqual((pages_of(found)["A"]["index_problem"], found.figures("gone")), ("not indexed", None))
        self.assertIsNone(found.figures("other_index_problems"))
        self.assertIn("Excluded by 'noindex' tag", found.items[0][0]); self.assertIn("index_status", found.items[0][1])
        # Google chose another page for it, or the queries that brought its clicks moved, so it has been replaced
        chosen = O.opportunities(context(fading_pages=[vanished], index_status=[dict(noindex, google_canonical="N")]))
        self.assertEqual((chosen.figures("gone"), pages_of(chosen)), ({"pages": {"A": "N"}}, {}))
        self.assertIn("A (now N, index check: Excluded by 'noindex' tag)", " ".join(text for text, _source in chosen.items))
        moved = lambda clicks: self.gone(fading_pages=[vanished], index_status=[noindex], page_switching=[swap("replaced", page_clicks=clicks)])
        self.assertEqual(moved(700), ({"pages": {"A": "B"}}, {}))
        for minor in (0, 70):                                     # it lost 20 clicks a day and these queries brought 0 and 1
            self.assertEqual((moved(minor)[0], set(moved(minor)[1])), (None, {"A"}))
        # a slash at the end is the same page
        slash = "https://a.com/x"
        self.assertEqual(set(self.gone(fading_pages=[dict(vanished, page=slash + "/")], index_status=[dict(noindex, key=slash + "/", google_canonical=slash)])[1]), {slash + "/"})

    def test_index_problems_on_pages_in_no_report_are_counted(self):
        rows = [{"level": "page", "key": f"P{n}", "problem": "not indexed", "state": "Not found (404)", "google_canonical": None} for n in range(5)]
        found = O.opportunities(context(index_status=rows))
        self.assertEqual((found.figures("other_index_problems")["pages"], len(found.figures("other_index_problems")["first"])), (5, 3))
        self.assertIn("P2 (Not found (404)); and 2 more", " ".join(text for text, _source in found.items))

    def test_a_redirect_or_an_unseasonal_page_in_no_list_is_still_counted(self):
        found = O.opportunities(context(index_status=[{"level": "page", "key": "old", "problem": "not indexed", "state": "Page with redirect", "google_canonical": "new"}]))
        self.assertEqual((found.figures("other_index_problems")["pages"], found.figures("redirected")), (1, None))
        moved = {"level": "page", "key": "S", "problem": "Google chose another page", "state": "Duplicate", "google_canonical": "Z"}
        found = O.opportunities(context(fading_pages=[fading("S", kind="seasonal", shown_last_4_weeks_pct=1.0)], index_status=[moved]))
        self.assertEqual(found.figures("other_index_problems")["pages"], 1)

    def test_an_index_problem_is_named_for_a_page_that_is_not_shown_in_the_list(self):
        problem = lambda page: [{"level": "page", "key": page, "problem": "not indexed", "state": "Not found (404)", "google_canonical": None}]
        # its only finding was taking turns with a page that's gone
        found = O.opportunities(context(page_switching=[swap()], fading_pages=[fading("B", now=0.0, shown_last_4_weeks_pct=0.0)], index_status=problem("A")))
        self.assertEqual(found.figures("other_index_problems")["first"], [{"page": "A", "state": "Not found (404)"}])
        self.assertEqual(summary(found.as_data()), ["No page stands out in these dates.", "1 page that isn't in the list has an index problem."])
        # it's the eleventh page
        found = O.opportunities(context(near_page_one=[near(f"q{n}", f"P{n:02d}", 100.0 + n) for n in range(11)], index_status=problem("P00")))
        self.assertEqual(found.figures("other_index_problems")["pages"], 1)

    def test_a_page_does_not_take_turns_with_one_that_is_gone(self):
        self.assertEqual(self.gone(page_switching=[swap()], fading_pages=[fading("B", now=0.0, shown_last_4_weeks_pct=0.0)]), ({"pages": {"B": None}}, {}))

    def test_a_minor_query_that_moved_does_not_decide_what_to_check(self):
        # the page lost 10 clicks a day; the query brought it 10 a day in one case and 1 in the other
        check = lambda clicks: pages_of(O.opportunities(context(page_switching=[swap("replaced", page_clicks=clicks)], fading_pages=[fading("A")])))["A"]["next_check"]
        self.assertIn("whether B was meant", check(700)); self.assertIn("what changed on the page", check(70))

    def test_a_page_with_no_clicks_last_year_still_gets_an_estimate(self):
        text = O.opportunities(context(fading_pages=[fading("A", last_year_pct=None, last_year_clicks_per_day=0.0)])).items[0][0]
        self.assertIn("about 304 more clicks a month", text); self.assertIn("no clicks in the same weeks last year", text); self.assertNotIn("16 months of data", text)

    def test_a_query_that_moved_to_another_page_is_not_nearly_on_page_one(self):
        _left, pages = self.gone(near_page_one=[near("q", "A", 50.0), near("r", "A", 20.0)], page_switching=[swap("replaced")])
        self.assertEqual(pages["A"]["found"][0]["queries"], ["r"])
        self.assertEqual(self.gone(near_page_one=[near("q", "A", 50.0)], page_switching=[swap("replaced")])[1], {})

    def test_a_page_that_lost_one_query_stays_and_names_the_page_that_has_it(self):
        found = O.opportunities(context(page_switching=[swap("replaced")], fading_pages=[fading("A")]))
        self.assertIn('B now shows for "q" instead', found.items[0][0])
        self.assertIn("whether B was meant to take over", pages_of(found)["A"]["next_check"])

    def test_weak_queries_are_not_given_as_the_whole_page(self):
        weak = [{"level": "query", "key": query, "page": "A", "clicks": 100, "expected_clicks": 400.0} for query in "qr"]
        found = O.opportunities(context(ctr_gap=weak))
        self.assertIn("2 of its queries got 200 clicks", found.items[0][0])
        self.assertEqual((pages_of(found)["A"]["found"][0]["of"], pages_of(found)["A"]["extra_clicks_a_month"]), ("queries", 652))
        whole = O.opportunities(context(ctr_gap=[{"level": "page", "key": "A", "page": "A", "clicks": 900, "expected_clicks": 1500.0}] + weak))
        self.assertEqual((pages_of(whole)["A"]["found"][0]["clicks"], pages_of(whole)["A"]["queries"]), (900, ["q", "r"]))
        self.assertNotIn("of its queries got", whole.items[0][0])

    def test_without_a_last_year_a_fall_may_be_the_season(self):
        found = O.opportunities(context(fading_pages=[fading("A", peak=500.0, last_year_pct=None, last_year_clicks_per_day=None), fading("B")]))
        self.assertEqual({page: figures["extra_clicks_a_month"] for page, figures in pages_of(found).items()}, {"B": 304, "A": None})
        self.assertEqual(summary(found.as_data())[1], "A: no estimate. It's down from its best, which may only be the season.")

    def test_discover_gets_no_advice_about_queries(self):
        ctx = dict(context(fading_pages=[fading("A")]), search_type="DISCOVER")
        found = O.opportunities(ctx)
        self.assertEqual(set(ctx["asked"]), {"fading_pages", "index_status"})
        self.assertNotIn("Queries", found.items[0][0])
        self.assertNotIn("search for", found.items[0][0])

    def test_what_a_page_without_queries_says_and_where_its_queries_came_from(self):
        text, source = O.opportunities(context(fading_pages=[fading("A")])).items[0]
        self.assertIn("brand, rare and anonymised", text)
        text, source = O.opportunities(context(fading_pages=[fading("A")], page_queries=[{"page": "A", "query": name} for name in "abcde"])).items[0]
        self.assertIn('"a", "b", "c" and 2 more', text)
        self.assertEqual(source, "fading_pages, page_queries")

    def test_a_warning_from_a_report_is_passed_on(self):
        ctx = context(); plain = ctx["run"]
        ctx["run"] = lambda name, *dates: dict(plain(name, *dates), notes=["CHECK: a warning", "an ordinary note", "CHECK: no brand_regex in the config"])
        limits = O.opportunities(ctx).limits
        self.assertEqual([limits.count(text) for text in ("a warning", "an ordinary note", "no brand_regex in the config")], [1, 0, 0])

    def test_the_limits_match_the_config_and_the_dates(self):
        ctx = context(near_page_one=[near("q", "A", 100.0)], fading_pages=[fading("A")])
        ctx["cfg"] = {"known_breaks": [{"date": "2026-12-05", "what": "later"}, {"date": "2026-10-01", "what": "earlier"}]}
        limits = " | ".join(O.opportunities(ctx).limits)
        self.assertIn("with brand queries in them", limits)
        self.assertEqual(("earlier" in limits, "later" in limits), (True, False))
        self.assertIn("never added up", limits)
        self.assertIn("full recovery", limits)
        self.assertIn("without brand queries", " | ".join(O.opportunities(dict(ctx, cfg=CFG)).limits))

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


class PageDays(unittest.TestCase):
    """BUG-1378: one day of page data gave an estimate for a month, 426 clicks higher than the whole month gave."""
    REPORTS = dict(near_page_one=[near("q", "A", 100.0)], fading_pages=[fading("B", days_now=80, days_peak=84)], page_switching=[swap()])

    def found(self, there, start="2026-11-02", end="2026-11-29", **more):
        ctx = dict(context(**self.REPORTS), start=start, end=end, **more); go = ctx["run"]
        ctx["run"] = lambda *words, **opts: {**go(*words, **opts), "windows": [{"days_with_data": {"searchdata_url_impression": {"now": there}}}]}
        return O.opportunities(ctx)

    def test_too_few_days_give_no_estimate_and_no_order(self):
        for there, start, end, more, asked in ((1, "2026-11-01", "2026-11-29", {}, 29), (0, "2026-11-01", "2026-11-29", {}, 29), (13, "2026-11-02", "2026-11-29", {}, 28), (6, "2026-11-24", "2026-11-29", {}, 6),
                                               (6, "2026-11-20", "2026-11-29", {"exclude": ["2026-11-21"]}, 9)):
            with self.subTest(there=there, asked=asked):
                found = self.found(there, start, end, **more)
                whole = there == asked                  # short dates without a gap: a page that fades is measured over months of its own
                self.assertEqual("B" in pages_of(found), whole); self.assertEqual(bool(pages_of(found)), whole)
                self.assertFalse([one for page in pages_of(found).values() for one in page["found"] if one["what"] in ("near_page_one", "low_ctr")]); self.assertIsNone(found.figures("nothing_to_work_on"))
                self.assertIn(f"Your dates are only {asked} days. Monthly" if whole else f"Page data for {there} of {asked} days. Monthly opportunities withheld.", found.markdown().split("## Findings")[0])
                self.assertEqual({key: found.figures("opportunities_withheld")[key] for key in ("days_with_data", "days")}, {"days_with_data": there, "days": asked})

    def test_enough_days_give_both_with_the_days_beside_them(self):
        for there, start, asked in ((28, "2026-11-02", 28), (14, "2026-11-02", 28), (7, "2026-11-23", 7)):
            with self.subTest(there=there, asked=asked):
                found = self.found(there, start); pages = pages_of(found)
                self.assertIsNone(found.figures("opportunities_withheld"))
                self.assertEqual(pages["A"]["extra_clicks_a_month"], round(100 / there * O.MONTH))
                # the one that comes first has its own days, and the other has both
                self.assertEqual(pages["A"]["coverage"], {"days_with_data": there, "days": asked})
                self.assertEqual(pages["B"]["coverage"], {"days_with_data": 80, "days": 84, "days_with_data_at_its_best": 84})
                for page in pages.values():
                    self.assertTrue(all(one["coverage"] for one in page["found"] if one["extra_clicks_a_month"] is not None))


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
        with self.assertRaisesRegex(ValueError, "there are 0 with 0"):
            I.derive_near_page_one([row("far", 10, 1000, 12)], CFG, None, None, [], {})

    def test_the_click_rate_needs_enough_queries_around_position_8(self):
        one = lambda impressions, position, clicks=8: row(f"at {position} {impressions}", clicks, impressions, position)
        for rows in ([one(1000, 2), one(1000, 3), one(1000, 5)], [one(19, 8), one(1000, 9)], [one(100, 7), one(100, 8), one(100, 9)]):
            with self.assertRaisesRegex(ValueError, "it takes 3 queries with 500 impressions"):
                I.derive_near_page_one(rows + [row("far", 10, 1000, 12)], CFG, None, None, [], {})

    def test_small_queries_and_ones_with_nothing_to_gain_are_left_out(self):
        self.assertEqual(self.found(row("rare", 0, 99, 12), row("does well", 200, 1000, 12)), {})
        self.assertEqual([key[0] for key in self.found(row("less", 50, 1000, 12), row("more", 5, 1000, 12))], ["more", "less"])

    def test_links_to_a_part_of_a_page_are_the_same_page(self):
        split = [row("s", 1, 600, 12, "https://a.com/1"), row("s", 1, 600, 14, "https://a.com/1#part"), row("s", 1, 900, 13, "https://a.com/2")]
        found = self.found(*split)
        self.assertEqual({key: (r["impressions"], r["position"]) for key, r in found.items()}, {("s", "https://a.com/1"): (1200, 13.0)})
        queries = I.derive_page_queries(split, CFG, None, None, [], {})[0]
        self.assertEqual([(r["page"], r["query"], r["position"]) for r in queries], [("https://a.com/1", "s", 13.0), ("https://a.com/2", "s", 13.0)])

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
