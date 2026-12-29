"""Traffic scenarios: the example has the true click rate built in, and the small cases are worked out by hand."""
import contextlib
import json
import pathlib
import shutil
import sqlite3
import statistics
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "site")]
import showcase  # noqa: E402
from toolkit import fetch as F, scenarios as S  # noqa: E402
from toolkit.charts import chart_for  # noqa: E402

CFG = {"query_classes": {"brand_regex": "acme"}}


def row(query, clicks, shown, place, period="now", url=None):
    return {"url": url or f"https://a.com/{query}", "query": query, "period": period, "clicks": clicks, "impressions": shown, "position_sum": (place - 1) * shown}


# a tidy site: at 3 it's 12% and at 8 it's 4%, and the queries at each are 80%, 90%, 110% and 120% of that
USUAL = [row(f"{place} {n}", rate * 10 * part, 1000, place) for place, rate in ((3, 12), (8, 4)) for n, part in enumerate((.8, .9, 1.1, 1.2))]
LOW, _MIDDLE, HIGH = statistics.quantiles([.8, .9, 1.1, 1.2] * 2, n=4)


def derive(*rows, cfg=CFG):
    out, notes = S.derive_scenarios([*USUAL, *rows], cfg, ("2026-11-02", "2026-11-29"), ("2026-10-05", "2026-11-01"), [], {S.URL: {"now": 28, "prev": 28}})
    every = {entry["scenario"]: entry for entry in out if entry["level"] == "all"}
    return every, [entry for entry in out if entry["level"] == "query"], " ".join(notes)


class ByHand(unittest.TestCase):
    def setUp(self):
        real = S.R.day_notes
        S.R.day_notes = lambda *_args: []
        self.addCleanup(setattr, S.R, "day_notes", real)

    def test_to_position_8(self):
        # the query itself is at 13, so 8 is still 4%: 2,000 impressions bring 80 on the curve
        every, (entry,), _notes = derive(row("tents", 10, 2000, 13))
        self.assertEqual((entry["scenario"], entry["query"], entry["position"], entry["position_aimed_at"], entry["clicks"]), (S.TO_8, "tents", 13.0, 8, 10))
        self.assertEqual((entry["clicks_low"], entry["clicks_high"]), (round(80 * LOW, 1), round(80 * HIGH, 1)))
        self.assertEqual((entry["extra_low"], entry["extra_high"]), (round(80 * LOW - 10, 1), round(80 * HIGH - 10, 1)))
        self.assertEqual([name for name in every if every[name]["queries"]], [S.TO_8])

    def test_the_places_it_starts_from(self):
        found = {entry["query"] for entry in derive(*(row(str(place), 1, 500, place) for place in (10.4, 10.6, 15.4, 15.6)))[1] if entry["scenario"] == S.TO_8}
        self.assertEqual(found, {"10.6", "15.4"})

    def test_back_to_the_old_position(self):
        rows = [row("fell", 10, 2000, 18), row("fell", 200, 1500, 3, "prev"), row("slipped", 5, 1000, 19), row("slipped", 5, 1000, 18.2, "prev"), row("rose", 5, 1000, 17), row("rose", 1, 1000, 19, "prev"),
                row("rare", 1, 99, 16), row("rare", 9, 900, 3, "prev"), row("was rare", 1, 900, 20), row("was rare", 9, 99, 3, "prev"), row("new", 1, 900, 14)]
        entry, = [entry for entry in derive(*rows)[1] if entry["scenario"] == S.BACK]
        self.assertEqual((entry["query"], entry["position"], entry["position_aimed_at"]), ("fell", 18.0, 3.0))
        self.assertEqual((entry["clicks_low"], entry["clicks_high"]), (round(240 * LOW, 1), round(240 * HIGH, 1)))

    def test_a_query_counts_for_its_main_page_only(self):
        rows = [row("tents", 10, 2000, 13, url="https://a.com/one"), row("tents", 5, 600, 14, url="https://a.com/two"), row("tents", 3, 300, 13, url="https://a.com/one#sizes")]
        every, (entry,), _notes = derive(*rows)
        self.assertEqual((entry["page"], entry["impressions"], entry["clicks"], every[S.TO_8]["queries"]), ("https://a.com/one", 2300, 13, 1))

    def test_a_position_you_have_nothing_at_is_left_out(self):
        every, _entries, notes = derive(row("fell", 1, 2000, 12), row("fell", 9, 900, 1, "prev"))
        self.assertEqual(every[S.BACK]["queries"], 0)
        self.assertIn("1 left out, because you have too few other queries at the position", notes)

    def test_half_the_gap(self):
        every, entries, _notes = derive(row("poor", 100, 10000, 8), *(row(f"more {n}", 35 + n % 2 * 10, 1000, 8) for n in range(20)))
        entry, = [entry for entry in entries if entry["scenario"] == S.HALF]
        low, high = entry["clicks_low"], entry["clicks_high"]
        self.assertEqual((entry["query"], entry["clicks"], entry["position_aimed_at"]), ("poor", 100, None))
        self.assertLess(low, high)
        self.assertAlmostEqual((low + high) / 2, 100 + (400 - 100) / 2, delta=3)          # 4% of 10,000 is 400, and half the way is 250
        self.assertEqual(every[S.HALF]["queries"], 1)

    def test_a_query_alone_at_its_place_does_not_narrow_the_range(self):
        alone = [row(f"alone {n}", 200 - 10 * n, 5000, n) for n in range(9, 20) if n != 13]
        _every, entries, _notes = derive(row("tents", 10, 2000, 13), *alone)
        entry, = [entry for entry in entries if entry["query"] == "tents"]
        self.assertEqual((entry["clicks_low"], entry["clicks_high"]), (round(80 * LOW, 1), round(80 * HIGH, 1)))

    def test_nobody_does_worse_and_nobody_gets_more_clicks_than_impressions(self):
        _every, entries, _notes = derive(row("good", 78, 2000, 13), row("best", 99, 2000, 13))
        entry, = [entry for entry in entries if entry["query"] == "good"]          # between low and high already
        self.assertEqual((entry["extra_low"], entry["clicks_low"]), (0, 78))
        self.assertNotIn("best", [entry["query"] for entry in entries])             # already above the high one
        # everybody at 3 gets 90%, and the upper quarter at 8 does twice as well as the curve, which would be 180%
        rows = [row(f"3 {n}", 900, 1000, 3) for n in range(3)] + [row(f"8 {n}", clicks, 1000, 8) for n, clicks in enumerate((1, 1, 1, 1, 80, 80, 80, 80))]
        out, _notes = S.derive_scenarios([*rows, row("fell", 1, 1000, 18), row("fell", 9, 900, 3, "prev")], CFG, None, None, [], {})
        self.assertEqual([entry["clicks_high"] for entry in out if entry["scenario"] == S.BACK], [1000, 1000])

    def test_one_query_can_be_in_two_scenarios(self):
        every, entries, _notes = derive(row("tents", 10, 2000, 13), row("tents", 90, 900, 3, "prev"))
        self.assertEqual([(entry["scenario"], entry["query"]) for entry in entries], [(S.TO_8, "tents"), (S.BACK, "tents")])

    def test_the_chart_has_one_bar_for_each_scenario_with_clicks(self):
        out = [{"scenario": name, "level": level, "extra_low": 1, "extra_high": high} for name, level, high in (("a<b", "all", 5), ("a<b", "query", 5), ("c", "all", 0))]
        chart = chart_for("traffic_scenarios", out)[0]
        self.assertEqual((chart.count("<rect"), "a&lt;b" in chart, chart_for("traffic_scenarios", out[2:])[0]), (1, True, ""))

    def test_the_row_for_all_has_every_query_and_there_is_no_grand_total(self):
        every, entries, notes = derive(*(row(f"q{n:02d}", 1, 1000 + n, 13) for n in range(40)))
        self.assertEqual((every[S.TO_8]["queries"], len(entries), every[S.TO_8]["clicks"]), (40, 25, 40))
        self.assertAlmostEqual(every[S.TO_8]["extra_high"], sum((1000 + n) * .04 * HIGH - 1 for n in range(40)), delta=.2)
        self.assertEqual([entry["query"] for entry in entries[:2]], ["q39", "q38"])
        self.assertEqual(list(every), [S.TO_8, S.BACK, S.HALF])
        for words in ("don't add the scenarios up", "Impressions are held still", "the 25 biggest queries of each are listed"):
            self.assertIn(words, notes)

    def test_too_few_queries_for_a_range_is_refused(self):
        with self.assertRaisesRegex(ValueError, "need 8 queries that should get 5 clicks or more, and there are 0"):
            S.derive_scenarios([row("a", 40, 1000, 8), row("b", 0, 20, 8)], CFG, None, None, [], {})


class TheExample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        showcase.make_growth(cls.tmp.name)
        cls.cfg = json.loads((pathlib.Path(cls.tmp.name) / "growth.json").read_text())

    def test_the_truth_is_near_the_range(self):
        res = F.run_report("traffic_scenarios", self.cfg, "sqlite", "2026-07-06", "2026-08-02")
        rows = {(entry["scenario"], entry["query"]): entry for entry in res["rows"]}
        knots, coffee, eight = rows[S.BACK, "knots for camping"], rows[S.HALF, "how to make coffee when camping"], rows[S.TO_8, None]
        for entry, truth in ((knots, knots["impressions"] * showcase.click_rate(3.1)), (coffee, coffee["clicks"] * 3), (eight, eight["impressions"] * showcase.click_rate(8))):
            with self.subTest(scenario=entry["scenario"]):
                self.assertLess(entry["clicks_low"] * .9, truth)
                self.assertGreater(entry["clicks_high"] * 1.1, truth)
        self.assertIn("1,", chart_for("traffic_scenarios", res["rows"])[0])

    def test_brand_and_unnamed_queries_are_left_out(self):
        path = pathlib.Path(self.tmp.name) / "more.db"
        shutil.copy(self.cfg["sqlite_db"], path)
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            for query, hidden in (("fernway tents", 0), ("", 1), ("plain tents", 0)):
                db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", ("2026-07-20", self.cfg["site_url"], "https://www.example.com/x", query, hidden, 0, "gbr", "WEB", "MOBILE", 5000, 1, 60000))
        rows = F.run_report("traffic_scenarios", dict(self.cfg, sqlite_db=str(path)), "sqlite", "2026-07-06", "2026-08-02")["rows"]
        self.assertEqual({row["query"] for row in rows if row["page"] == "https://www.example.com/x"}, {"plain tents"})

    def test_discover_and_dates_without_data_are_refused(self):
        with self.assertRaisesRegex(SystemExit, "have no positions"):
            F.run_report("traffic_scenarios", self.cfg, "sqlite", "2026-07-06", "2026-08-02", "previous", "DISCOVER")
        with self.assertRaisesRegex(SystemExit, "no named query"):
            F.run_report("traffic_scenarios", self.cfg, "sqlite", "2020-07-06", "2020-08-02")


if __name__ == "__main__":
    unittest.main()
