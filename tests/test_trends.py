"""Recovery, rising topics, where a change is, query types, AI share by group, and the reports that read a file from another tool. The answers
are known from how the example sites were made (site/showcase.py) or from the few rows a test puts in itself."""
import datetime as dt
import json
import pathlib
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT / "site"))

from toolkit import demo, fetch, outside, trends  # noqa: E402
from toolkit.config import load_config  # noqa: E402
import showcase  # noqa: E402

HOME, SITE, NOVEMBER = "https://www.example.com", "sc-domain:example.com", ("2026-11-02", "2026-11-29")


AI_TABLE = (ROOT / "GSC-setup" / "basic_ai_pull.py").read_text(encoding="utf-8").split('SCHEMA = """')[1].split('"""')[0]


def as_text(runner):
    """The runner with its rows the way bq sends them: everything is text and NULL is empty."""
    def run(sql, cfg):
        rows, count = runner(sql, cfg)
        return fetch.coerce([{name: "" if value is None else str(value) for name, value in row.items()} for row in rows]), count
    return run


class Examples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = pathlib.Path(cls.tmp.name)
        for make in (showcase.make_growth, showcase.make_files, showcase.make_trends, showcase.make_mixed, showcase.make_moved):
            make(cls.folder)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def report(self, name, site, start=NOVEMBER[0], end=NOVEMBER[1], **opts):
        return fetch.run_report(name, load_config(str(self.folder / f"{site}.json")), "sqlite", start, end, "previous", "WEB", [], opts)

    def test_the_guides_came_back_and_the_shop_never_fell(self):
        got = self.report("update_recovery", "trends", "2026-05-01")
        core = {row["segment"]: row for row in got["rows"] if "2026-05-21" in row["window"]}
        self.assertEqual((core["guides"]["state"], core["shop"]["state"]), ("back", "no clear fall"))
        self.assertAlmostEqual(core["guides"]["lowest_pct"], -45, delta=4)
        self.assertLessEqual(abs((dt.date.fromisoformat(core["guides"]["first_back_week_to"]) - showcase.HOME_AGAIN).days), 10)
        self.assertLess((dt.date.fromisoformat(core["guides"]["lowest_week_to"]) - showcase.CORE).days, trends.SOON)

    def test_a_steady_rise_is_a_topic_and_one_busy_week_is_not(self):
        got = self.report("rising_topics", "trends")
        self.assertEqual([row["topic"] for row in got["rows"]], ["heated vest"])
        self.assertAlmostEqual(got["rows"][0]["change_pct"], 100 * (1.05 ** 8 - 1), delta=8)
        self.assertEqual(got["rows"][0]["with"], "about the same position or a lower one")
        self.assertIn("1 other topic is up on the first four weeks but not in every step", " ".join(got["notes"]))

    def test_phones_in_the_usa_fell_and_nothing_else(self):
        rows = {(row["level"], row["value"]): row for row in self.report("where_it_changed", "trends")["rows"]}
        fell = rows["country and device", "usa, MOBILE"]
        self.assertEqual(fell["on_the_same_searches"], "a lower position"); self.assertLess(fell["clicks_change_pct"], -20)
        for value in ("usa, DESKTOP", "gbr, MOBILE", "gbr, DESKTOP"):
            self.assertLess(abs(rows["country and device", value]["clicks_change_pct"]), 8, value)
        for row in rows.values():                                # the three parts are the whole change
            self.assertAlmostEqual(row["from_same_searches"] + row["from_other_searches"] + row["from_unnamed_searches"], row["clicks_change_per_day"], delta=.03)

    def test_every_search_has_one_type(self):
        rows = self.report("query_type_searches", "mixed")["rows"]
        self.assertEqual(len({row["query"] for row in rows}), len(rows))
        self.assertTrue(all(row["words"] >= trends.LONG_WORDS for row in rows if row["query_type"] == "long"))

    def test_sessions_that_do_not_fit_the_clicks(self):
        got = self.report("analytics_compare", "growth")
        state = {row["page"].replace(HOME, ""): row["state"] for row in got["rows"][1:]}
        self.assertEqual((state["/shop/tarp/"], state["/shop/dry-bag/"], state["/account/login"]), ("clicks but no sessions", "far fewer sessions than usual", "only in Google Analytics"))
        self.assertEqual(state["/shop/walking-pole/"], "not in your file")
        self.assertNotIn("far more sessions than usual", state.values())
        self.assertIn("usual is 85 sessions for 100 clicks", " ".join(got["notes"])); self.assertNotIn("CHECK", " ".join(got["notes"]))
        self.assertIn("CHECK: the file says 20261102 to 20261129", " ".join(self.report("analytics_compare", "growth", "2026-11-09")["notes"]))

    def test_the_page_wanted_and_the_page_shown(self):
        rows = {row["query"]: row for row in self.report("wrong_page", "growth")["rows"]}
        self.assertEqual(rows["best tents 2025"]["state"][:12], "another page"); self.assertEqual(rows["best tents 2025"]["page_shown"], f"{HOME}/guides/best-tents-2025/")
        self.assertTrue(all(row["state"] in ("another page", "another page, and yours shows too", "not seen", "the right page") for row in rows.values()))

    def test_what_a_page_earned(self):
        rows = {row["page"].replace(HOME, ""): row for row in self.report("page_value", "growth")["rows"] if row["level"] == "page"}
        chairs, cool = rows["/shop/camping-chairs/"], rows["/guides/keeping-cool/"]
        self.assertEqual((chairs["return"], chairs["roi_pct"]), (5200 * .4 - 200, 940.0))            # a margin of 40%
        self.assertEqual((cool["return"], cool["roi_pct"], cool["revenue"]), (None, None, None))       # no revenue isn't a loss
        self.assertEqual(rows["/guides/best-tents-2025/"]["few_conversions"], "yes")

    def test_visits_from_an_export_and_from_a_log(self):
        rows = {row["assistant"]: row for row in self.report("ai_visits", "growth")["rows"]}
        self.assertEqual({name: row["visits"] for name, row in rows.items()}, {"ChatGPT": 430, "Perplexity": 64, "Gemini": 41})
        self.assertEqual((rows["ChatGPT"]["top_page"], rows["ChatGPT"]["key_events"]), ("/guides/camp-coffee", 10))
        log = {(row["assistant"], row["what"]): row["visits"] for row in self.report("ai_visits", "growth", file=str(self.folder / "access.log"))["rows"]}
        self.assertEqual(log, {("ChatGPT", "visits"): 8, ("Perplexity", "visits"): 3, ("ChatGPT", "opened for a person"): 9, ("ChatGPT", "crawled for training"): 14})      # no style sheet, no 404

    def test_the_answers_are_the_same_when_the_rows_come_as_text(self):
        """BigQuery sends an empty cell for NULL and text for everything, which has broken reports that looked for None."""
        asked = [("update_recovery", "trends", "2026-05-01"), ("rising_topics", "trends"), ("where_it_changed", "trends"), ("query_type_searches", "mixed"), ("analytics_compare", "growth"), ("wrong_page", "growth"),
                 ("page_value", "growth"), ("ai_visits", "growth"), ("moved_pages", "moved", str(showcase.MOVED_ON)), ("moved_weeks", "moved", str(showcase.MOVED_ON)), ("content_gaps", "mixed"), ("page_list", "growth")]
        plain = [self.report(*one)["rows"] for one in asked]
        real = fetch.runner_for
        with mock.patch.object(fetch, "runner_for", lambda engine: as_text(real(engine))):
            for one, before in zip(asked, plain):
                with self.subTest(report=one[0]):
                    self.assertTrue(before); self.assertEqual(json.dumps(self.report(*one)["rows"]), json.dumps(before))


class Small(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = pathlib.Path(self.tmp.name)
        self.db = sqlite3.connect(self.folder / "s.db"); self.addCleanup(self.db.close)
        self.db.executescript(demo.schema())
        self.cfg = dict(demo.demo_config(self.folder / "s.db"), site_url=SITE, host="www.example.com", known_breaks=[])
        self.cfg["events"] = {"google": [{"start": "2026-06-01", "end": "2026-06-10", "type": "core"}], "site": []}

    def site(self, first, clicks):
        """One page with one search, and clicks(n) on day n."""
        for n, count in enumerate(clicks):
            day = str(dt.date.fromisoformat(first) + dt.timedelta(days=n))
            self.db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (day, SITE, HOME + "/a/", "red kayak", 0, 0, "gbr", "WEB", "MOBILE", 1000, count, 2000))
            self.db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (day, SITE, "red kayak", 0, "gbr", "WEB", "MOBILE", 1000, count, 2000))
        self.db.commit()

    def recovery(self, after):
        self.site("2026-03-01", [100] * 92 + after)
        end = str(dt.date(2026, 6, 1) + dt.timedelta(days=len(after) - 1))
        return self.fetch("update_recovery", "2026-05-20", end)["rows"][0]

    def fetch(self, name, start, end, **opts):
        return fetch.run_report(name, self.cfg, "sqlite", start, end, "previous", "WEB", [], opts)

    def test_the_states_of_a_recovery(self):
        for after, state, regained in (([98] * 60, "no clear fall", None), ([50] * 60, "still down", 0), ([50] * 20 + [70] * 40, "partly back", 40), ([50] * 20 + [97] * 40, "back", 94), ([50] * 20 + [97] * 20 + [60] * 20, "back, then down again", 20)):
            with self.subTest(state=state):
                for table in ("url", "site"):
                    self.db.execute(f"DELETE FROM searchdata_{table}_impression")
                row = self.recovery(after)
                self.assertEqual((row["state"], row["regained_pct"]), (state, regained))

    def test_a_fall_months_later_is_not_put_on_the_update(self):
        self.assertEqual(self.recovery([100] * 120 + [40] * 20)["state"], "no clear fall")

    def test_the_ai_figures_add_up_from_the_table(self):
        """40 pages in two groups. AI's share grows with n and CTR falls with it, so every figure can be worked out here."""
        self.db.executescript(AI_TABLE)
        sums = {}
        for n in range(40):
            group = "shop" if n % 2 else "guides"
            url, per_day = f"{HOME}/{group}/p{n:02}/", {"prev": (10, 2, 100), "now": (10 - n / 5, 2 + n, 100)}
            for back in range(56):
                day, period = dt.date(2026, 11, 28) - dt.timedelta(days=back), "now" if back < 28 else "prev"
                clicks, ai, shown = per_day[period]
                clicks = int(clicks * 5)
                self.db.execute("INSERT INTO ai_search_daily VALUES (?,?,'WEB','page',?,1,?,?,?)", (str(day), SITE, url, ai, clicks, shown * 5))
                self.db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (str(day), SITE, url, "red kayak", 0, 0, "gbr", "WEB", "MOBILE", 500, clicks, 500 * (3 if period == "now" else 2)))
                self.db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (str(day), SITE, f"red kayak {n}", 0, "gbr", "WEB", "MOBILE", 500, clicks, 1000))
                cell = sums.setdefault((group, period), [0, 0, 0, 0])
                for place, value in enumerate((1, clicks, ai, shown * 5)):
                    cell[place] += value
        self.db.execute("INSERT INTO ai_search_daily SELECT data_date, site_url, search_type, 'total', '', SUM(ai_clicks), SUM(ai_impressions), SUM(all_clicks), SUM(all_impressions) FROM ai_search_daily GROUP BY 1, 2, 3")
        self.db.commit()
        self.cfg["segments"] = {"order": ["guides", "shop"], "other": "other", "patterns": {"guides": "/guides/", "shop": "/shop/"}}
        fetch.refuse_options("ai_groups", {"grouping": "section"})                 # it has page groups, so it takes another set of them
        rows = {row["group"]: row for row in self.fetch("ai_groups", "2026-11-01", "2026-11-28")["rows"]}
        self.assertEqual(set(rows), {"guides", "shop"})
        for group, row in rows.items():
            now, prev = sums[group, "now"], sums[group, "prev"]
            self.assertEqual((row["pages_with_ai"], row["ai_impressions"], row["ai_clicks"]), (20, now[2], now[0]))
            for name, value in (("ai_impression_share_pct", 100 * now[2] / now[3]), ("ai_impression_share_prev_pct", 100 * prev[2] / prev[3]), ("ai_impression_share_change_points", 100 * (now[2] / now[3] - prev[2] / prev[3])), ("ai_ctr", now[0] / now[2]),
                                ("clicks_per_day_now", now[1] / 28), ("clicks_per_day_prev", prev[1] / 28), ("ctr_now", now[1] / now[3]), ("ctr_prev", prev[1] / prev[3])):
                self.assertAlmostEqual(row[name], value, delta=.011, msg=name)
        got = self.fetch("ai_and_clicks", "2026-11-01", "2026-11-28")
        most, middle, least = got["rows"]
        self.assertEqual([row["pages"] for row in (most, middle, least)], [14, 13, 13])
        top = range(26, 40)
        clicks = sum(int((10 - n / 5) * 5) for n in top)
        self.assertAlmostEqual(most["ai_share_now_pct"], 100 * sum(2 + n for n in top) / (14 * 500), delta=.01); self.assertAlmostEqual(most["ai_share_prev_pct"], .4, delta=.001)
        self.assertAlmostEqual(most["clicks_per_day_now"], clicks, delta=.01); self.assertAlmostEqual(most["clicks_per_day_prev"], 14 * 50, delta=.01)
        self.assertAlmostEqual(most["clicks_change_pct"], 100 * (clicks - 700) / 700, delta=.06); self.assertEqual(most["impressions_change_pct"], 0)
        self.assertAlmostEqual(most["ctr_now"], clicks / 7000, delta=.0001); self.assertEqual((most["ctr_prev"], most["position_prev"], most["position_now"]), (.1, 3, 4))
        self.assertAlmostEqual(most["ctr_change_pct"], 100 * (clicks / 700 - 1), delta=.06)
        self.db.execute("UPDATE ai_search_daily SET all_clicks = 50 WHERE dimension = 'page'"); self.db.commit()
        self.db.execute("UPDATE ai_search_daily SET all_clicks = 51 WHERE dimension = 'page' AND data_date > '2026-10-31' AND CAST(substr(value, -3, 2) AS INTEGER) % 7 = 3"); self.db.commit()
        self.assertIn("no link beyond chance", " ".join(self.fetch("ai_and_clicks", "2026-11-01", "2026-11-28")["notes"]))
        self.assertIn("CTR fell more on pages where AI share grew more", " ".join(got["notes"]))

    def test_the_ai_note_says_what_ctr_did(self):
        said = trends.together_said
        rose, fell, mixed, grew, not_all = (.02, .03, .05), (-.05, -.03, -.01), (-.02, .01, .04), (5, 3, 1), (4, 0, -2)
        for linked, ctr, share, want in ((-.8, fell, grew, "CTR fell more on pages where AI share grew more"), (-.8, rose, grew, "CTR improved less on pages where AI share grew more"),
                                         (-.8, mixed, grew, "the change in CTR was lower on pages where AI share grew more"), (.8, fell, grew, "CTR fell less on pages where AI share grew more"),
                                         (.8, rose, grew, "CTR improved more on pages where AI share grew more"), (.8, mixed, grew, "the change in CTR was higher on pages where AI share grew more"),
                                         (-.8, rose, not_all, "CTR improved less on pages where AI share rose more or fell less"), (-.8, (0, 0, -.1), grew, "the change in CTR was lower on pages where AI share grew more")):
            self.assertEqual(said(linked, ctr, share), want)

    def test_a_ctr_that_rose_everywhere_never_fell(self):
        self.db.executescript(AI_TABLE)
        for n in range(40):
            for period in range(56):
                day, ai = dt.date(2026, 10, 4) + dt.timedelta(days=period), n if period >= 28 else 1
                self.db.execute("INSERT INTO ai_search_daily VALUES (?,?,'WEB','page',?,0,?,?,500)", (str(day), SITE, f"{HOME}/p{n}/", ai, 100 - n if period >= 28 else 50))
                self.db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,'q',0,0,'gbr','WEB','MOBILE',500,1,1000)", (str(day), SITE, f"{HOME}/p{n}/"))
        self.db.execute("INSERT INTO ai_search_daily SELECT data_date, site_url, search_type, 'total', '', SUM(ai_clicks), SUM(ai_impressions), SUM(all_clicks), SUM(all_impressions) FROM ai_search_daily GROUP BY 1, 2, 3")
        self.db.commit()
        got = self.fetch("ai_and_clicks", "2026-11-01", "2026-11-28")
        self.assertTrue(all(row["ctr_now"] > row["ctr_prev"] for row in got["rows"])); self.assertIn("CTR improved less on pages where AI share", got["notes"][0])
        self.assertIn("(p<0.001)", got["notes"][0]); self.assertNotIn("p=0.000", got["notes"][0]); self.assertNotIn("fell more", got["notes"][0])

    def test_the_ranks_and_their_chance(self):
        self.assertEqual(trends.ranks([5, 1, 5, 9]), [1.5, 0, 1.5, 3])
        linked, chance = trends.together(list(range(20)), [-n for n in range(20)])
        self.assertAlmostEqual(linked, -1); self.assertLess(chance, .001)
        self.assertGreater(trends.together(list(range(20)), [n % 2 for n in range(20)])[1], .05); self.assertEqual(trends.together([1, 2], [3, 3]), (None, None))

    def test_in_discover_the_same_pages_are_compared(self):
        self.site("2026-10-04", [10] * 56)
        with sqlite3.connect(self.cfg["sqlite_db"]) as db:
            db.execute("UPDATE searchdata_url_impression SET search_type = 'DISCOVER', query = '', is_anonymized_query = 0")
        db.close()
        rows = {row["level"]: row for row in fetch.run_report("where_it_changed", self.cfg, "sqlite", "2026-11-01", "2026-11-28", "previous", "DISCOVER", [], {})["rows"]}
        self.assertGreater(rows["device"]["same_searches"], 0); self.assertEqual(rows["device"]["from_unnamed_searches"], 0)

    def test_a_file_that_cannot_be_used_says_why(self):
        self.site("2026-11-01", [10] * 28)
        for report, text, words in (("wrong_page", "query,page\nred kayak,/a/\nred kayak,/b/\n", "has two pages"), ("wrong_page", "query,page\n,\n", "has no searches with a page"), ("page_value", "url,name\n/a/,x\n", "needs a column called cost, revenue or conversions"),
                                    ("page_value", "url,revenue,margin\n/a/,10,140\n", "from 0 to 100"), ("page_value", "url,cost\n/zzz/,10\n", "none of the pages in the file"), ("analytics_compare", "landing page,sessions\n(not set),4\n", "has no landing pages"),
                                    ("analytics_compare", "landing page,sessions\n/zzz/,4\n", "none of the landing pages")):
            (self.folder / "f.csv").write_text(text)
            with self.subTest(text=text), self.assertRaises(SystemExit) as said:
                self.fetch(report, "2026-11-01", "2026-11-28", file=str(self.folder / "f.csv"))
            self.assertIn(words, str(said.exception))


    def put(self, day, url, query, shown, clicks, position, days=1):
        for n in range(days):
            at = str(dt.date.fromisoformat(day) + dt.timedelta(days=n))
            self.db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (at, SITE, url, query, 0, 0, "gbr", "WEB", "MOBILE", shown, clicks, (position - 1) * shown))
            self.db.execute("INSERT OR IGNORE INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (at, SITE, query, 0, "gbr", "WEB", "MOBILE", shown, clicks, (position - 1) * shown))
        self.db.commit()

    def test_what_moved_the_clicks_is_worked_out_search_by_search(self):
        def cause(*searches):
            for table in ("url", "site"):
                self.db.execute(f"DELETE FROM searchdata_{table}_impression")
            for name, before, after in searches:
                self.put("2026-10-04", HOME + "/a/", name, *before, days=28); self.put("2026-11-01", HOME + "/a/", name, *after, days=28)
            return next(row for row in self.fetch("where_it_changed", "2026-11-01", "2026-11-28")["rows"] if row["level"] == "device")["on_the_same_searches"]
        self.assertEqual(cause(("one", (1000, 300, 1), (800, 240, 1)), ("two", (1000, 0, 10), (2000, 0, 10))), "fewer impressions")             # no search changed position
        self.assertEqual(cause(("one", (1000, 300, 1), (1000, 150, 3)), ("two", (1000, 0, 10), (2000, 0, 10))), "a lower position")
        self.assertEqual(cause(("one", (1000, 300, 1), (1000, 150, 1)), ("two", (1000, 5, 40), (1000, 5, 60))), "a lower click rate at about the same position")

        self.assertEqual(cause(("one", (1000, 100, 3), (700, 70, 3)), ("two", (1, 1, 4), (1960, 0, 4))), "fewer impressions")                    # one click on one impression is no click rate
        self.assertEqual(cause(("one", (500, 50, 3), (2500, 125, 3)), ("two", (2500, 250, 3), (500, 25, 3))), "a lower click rate at about the same position")      # the impressions only moved
        self.assertEqual(cause(("one", (700, 70, 3), (1000, 100, 3)), ("two", (1960, 0, 4), (1, 1, 4))), "more impressions")

    def test_missing_days_do_not_make_or_hide_a_topic(self):
        """Up 3% every four weeks is no topic, and up 20% is one, with every day there and with days missing."""
        for rate, want in ((1.03, []), (1.2, ["red kayak"])):
            for gone in ((), (3, 5, 9, 12, 17, 20, 33, 40), (60, 61, 62, 63, 64)):
                for table in ("url", "site"):
                    self.db.execute(f"DELETE FROM searchdata_{table}_impression")
                for n in range(84):
                    if n not in gone:
                        day = str(dt.date(2026, 9, 6) + dt.timedelta(days=n))
                        for word in ("red kayak", "red kayak sale", "best red kayak"):
                            self.put(day, HOME + "/a/", word, round(1000 * rate ** (n // 28)), 5, 4)
                        self.put(day, HOME + "/b/", "green tent", 1000, 5, 4)
                got = self.fetch("rising_topics", "2026-11-01", "2026-11-28")
                with self.subTest(rate=rate, gone=len(gone)):
                    self.assertEqual([row["topic"] for row in got["rows"]], want); self.assertEqual(any(f"CHECK: {len(gone)} of the 84 days" in note for note in got["notes"]), bool(gone))
                    if want:
                        self.assertAlmostEqual(got["rows"][0]["change_pct"], 44, delta=.2); self.assertAlmostEqual(got["rows"][0]["impressions_first_4_weeks"], 84000, delta=5)

    def test_a_release_on_the_day_of_the_update_is_named(self):
        self.cfg["site_events"] = [{"date": "2026-06-01", "what": "new templates went live", "kind": "release"}]
        self.recovery([50] * 60)
        said = " ".join(self.fetch("update_recovery", "2026-05-20", "2026-07-30")["notes"])
        self.assertIn("also since then: release: new templates went live (2026-06-01)", said); self.assertNotIn("then: google", said)

    def test_recovery_in_discover_and_last_year_for_one_search(self):
        self.cfg["events"]["google"].append({"start": "2026-06-01", "end": "2026-06-10", "type": "discover"})
        self.site("2026-03-01", [100] * 92 + [50] * 60)
        self.db.execute("DELETE FROM searchdata_site_impression"); self.db.execute("UPDATE searchdata_url_impression SET search_type = 'DISCOVER'"); self.db.commit()
        rows = fetch.run_report("update_recovery", self.cfg, "sqlite", "2026-05-20", "2026-07-30", "previous", "DISCOVER", [], {})["rows"]
        self.assertEqual((rows[0]["segment"], rows[0]["state"]), ("(all)", "still down"))
        self.db.execute("DELETE FROM searchdata_url_impression")
        self.site("2026-03-01", [100] * 92 + [50] * 60)
        for n in range(200):                                            # last year, with a search that has no row at all on two days of the week from July on
            day = dt.date(2025, 3, 1) + dt.timedelta(days=n)
            self.put(str(day), HOME + "/b/", "green tent", 100, 5, 4)
            if day < dt.date(2025, 7, 1) or day.weekday() < 5:
                self.put(str(day), HOME + "/a/", "red kayak", 100, 10, 4)
        got = self.fetch("update_recovery", "2026-05-20", "2026-07-30", query="red kayak")["rows"][0]
        self.assertAlmostEqual(got["last_year_pct"], -28.6, delta=.1)

    def file(self, text, name="f.csv"):
        (self.folder / name).write_text(text)
        return str(self.folder / name)

    def refused(self, report, **opts):
        with self.assertRaises(SystemExit) as said:
            self.fetch(report, "2026-11-01", "2026-11-28", **opts)
        return str(said.exception)

    def test_a_filter_that_would_change_one_side_is_refused(self):
        self.site("2026-11-01", [10] * 28)
        files = {"analytics_compare": "landing page,sessions\n/a/,4\n", "page_value": "url,cost\n/a/,4\n", "ai_visits": "source,sessions\nchatgpt.com,4\n", "wrong_page": "query,page\nred kayak,/a/\n"}
        for report, text in files.items():
            for name, value in (("group", "shop"), ("device", "MOBILE"), ("country", "gbr"), ("page", HOME + "/a/"), ("query", "red kayak")):
                if report == "wrong_page" and name in ("device", "country"):
                    self.assertEqual(self.fetch(report, "2026-11-01", "2026-11-28", file=self.file(text), **{name: value})["rows"][0]["state"], "the right page")
                else:
                    self.cfg["segments"] = {"order": ["shop"], "other": "other", "patterns": {"shop": "/shop/"}}
                    self.assertIn(f"--{name} can't be used here", self.refused(report, file=self.file(text), **{name: value}))

    def test_the_dates_and_the_total_of_an_export(self):
        self.site("2026-11-01", [10] * 28)
        get = lambda text: self.fetch("ai_visits", "2026-11-01", "2026-11-28", file=self.file(text))
        self.assertIn("has no rows from 2026-11-01 to 2026-11-28", self.refused("ai_visits", file=self.file("date,source,sessions\n20261005,chatgpt.com,4\n")))
        for day in ('"Nov 2, 2026"', "11/02/2026", "20261340"):
            self.assertIn("isn't a date this can read", self.refused("ai_visits", file=self.file(f"date,source,sessions\n{day},chatgpt.com,4\n")))
        got = get("date,source,sessions\n2026-11-02,chatgpt.com,50\n20261103,google,50\n2026110410,google,0\n,Total,100\n")
        self.assertEqual((got["rows"][0]["visits"], got["rows"][0]["share_of_visits_pct"]), (50, 50.0)); self.assertIn("CHECK: 3 of the 28 days are in the file", got["notes"])
        self.assertTrue(any(note.startswith("CHECK: the file says 20260901") for note in get("# 20260901-20260928\nsource,sessions\nchatgpt.com,4\ngoogle,9\n")["notes"]))
        self.db.execute("DELETE FROM searchdata_site_impression WHERE data_date > '2026-11-03'"); self.db.commit()
        self.assertTrue(any("search data on 3 of the 28 days" in note for note in get("source,sessions\nchatgpt.com,4\ngoogle,9\n")["notes"]))
        total = self.fetch("analytics_compare", "2026-11-01", "2026-11-28", file=self.file("landing page,sessions\n/a/,229\nTotal,2229\n"))
        self.assertEqual(total["rows"][0]["sessions"], 229); self.assertNotIn("landing page yet", " ".join(total["notes"])); self.assertNotIn("had no landing page", " ".join(total["notes"]))

    def test_days_left_out_of_one_side_are_said(self):
        self.put("2026-11-01", HOME + "/a/", "a thing", 100, 10, 3, days=28)
        for report, text in (("analytics_compare", "Landing page,Sessions\n/a/,300\n"), ("page_value", "url,cost,revenue\n/a/,100,200\n"), ("ai_visits", "Source,Sessions\nchatgpt.com,5\ngoogle,50\n")):
            for left_out, want in (([], False), (["2026-11-05", "2026-11-06"], True)):
                notes = fetch.run_report(report, self.cfg, "sqlite", "2026-11-01", "2026-11-28", "previous", "WEB", left_out, {"file": self.file(text)})["notes"]
                self.assertEqual(any("2 days are left out of the search data and your file still has them" in note for note in notes), want, report)

    def test_money_that_can_be_read_two_ways_is_refused(self):
        self.put("2026-11-01", HOME + "/a/", "a thing", 100, 10, 3, days=28)
        value = lambda text: self.fetch("page_value", "2026-11-01", "2026-11-28", file=self.file(text))
        self.assertIn("1.234 can be 1234 or a bit over 1", self.refused("page_value", file=self.file("url;cost;revenue\n/a/;1.234;2.500\n/b/;800;1.750\n")))
        self.assertEqual([value(text)["rows"][0]["cost"] for text in ("url;cost;revenue\n/a/;1.234;2.500,50\n", "url,cost,revenue\n/a/,1.234,2.5\n", "url,cost,revenue\n/a/,\"1,234\",2500\n")], [1234, 1.23, 1234])
        self.assertEqual([row["roi_pct"] for row in value("url,cost,revenue,margin\n/a/,100,1000,0.4\nTotal,100,1000,1.3\n")["rows"][:1]], [300])
        self.assertIn("0.4 is read as 0.4%", " ".join(value("url,cost,revenue,margin\n/a/,100,1000,0.4\n/b/,100,1000,40\n")["notes"]))
        self.assertEqual([row["roi_pct"] for row in value("url,cost,revenue,margin\n/a/,1,1000,0.5%\n/b/,1,1000,0.9%\n")["rows"] if row["level"] == "page"], [800, 400])
        self.assertIn("0.4 is read as 0.4%", " ".join(value("url,cost,revenue,margin\n/a/,100,1000,0.4\n/b/,100,1000,40%\n")["notes"]))
        self.assertFalse([note for note in value("url,cost,revenue,margin\n/a/,100,1000,0.4%\n/b/,100,1000,40%\n")["notes"] if "read as" in note])
        self.assertIsNone(value("url,cost,revenue,margin\n/a/,100,1000,50\n/a/,100,1000,\n")["rows"][0]["return"])

    def test_two_columns_with_the_same_name_are_refused(self):
        """The last one won, so one export gave 100 sessions or 500 by the order of its columns."""
        self.put("2026-11-01", HOME + "/a/", "a thing", 100, 10, 3, days=28)
        for heads in ("Sessions, sessions ", "Sessions,Sessions", "Sessions,SESSIONS"):
            said = self.refused("analytics_compare", file=self.file(f"Landing page,{heads}\n/a/,100,500\n"))
            self.assertIn("columns 2 and 3 have the same heading 'sessions'", said)
        for report, text in (("page_value", "url,cost,Cost\n/a/,1,2\n"), ("ai_visits", "source,sessions,key_events,Key events\nchatgpt.com,4,1,2\n"), ("wrong_page", "query,page,page\nred kayak,/a/,/b/\n"), ("page_list", "url,URL\n/a/,/b/\n"),
                             ("orphan_pages", "Source,Destination,destination\n/a/,/b/,/c/\n"), ("moved_pages", "old,new,New\n/a/,/b/,/c/\n")):
            self.assertIn("have the same heading", self.refused(report, file=self.file(text)), report)
        got = self.fetch("analytics_compare", "2026-11-01", "2026-11-28", file=self.file("Landing page,Sessions,,\n/a/,100,,\n"))
        self.assertEqual(got["rows"][0]["sessions"], 100)                    # a spreadsheet leaves empty columns behind

    def test_revenue_per_click_is_for_the_pages_that_have_both(self):
        self.put("2026-11-01", HOME + "/a/", "a thing", 100, 10, 3, days=10); self.put("2026-11-01", HOME + "/c/", "c thing", 100, 10, 3, days=10)
        got = self.fetch("page_value", "2026-11-01", "2026-11-10", file=self.file("url,cost,revenue\n/a/,10,100\n/b/,10,900\n/c/,10,\n"))
        whole, a, b, c = got["rows"][0], *(next(row for row in got["rows"] if row["page"] == page) for page in ("/a/", "/b/", "/c/"))
        self.assertEqual((whole["revenue"], whole["revenue_per_click"], whole["pages_in_rate"], whole["revenue_not_in_search"]), (1000, 1, 1, 900))
        self.assertEqual([(row["revenue_per_click"], row["revenue_not_in_search"]) for row in (a, b, c)], [(1, None), (None, 900), (None, None)])
        self.assertTrue(any("900" in note and "no clicks to go with" in note for note in got["notes"]))

    def test_a_count_of_sales_is_not_money_and_not_below_zero(self):
        self.put("2026-11-01", HOME + "/a/", "a thing", 100, 10, 3, days=28)
        for report, text in (("page_value", "url,cost,conversions\n/a/,10,{}\n"), ("ai_visits", "source,sessions,key events\nchatgpt.com,10,{}\n")):
            column = "conversions" if report == "page_value" else "key_events"
            self.assertIn("that's money and not a count", self.refused(report, file=self.file(text.format("£4"))))
            self.assertIn("is below zero", self.refused(report, file=self.file(text.format("-3"))))
            for written, want in (("2.5", 2.5), ("0", 0), ("", None)):              # Google Analytics shares a key event between visits
                self.assertEqual(self.fetch(report, "2026-11-01", "2026-11-28", file=self.file(text.format(written)))["rows"][0][column], want)

    def test_the_top_page_is_a_page(self):
        self.site("2026-11-01", [10] * 28)
        got = self.fetch("ai_visits", "2026-11-01", "2026-11-28", file=self.file("source,sessions,landing page\nchatgpt.com,10,/a/\nchatgpt.com,60,\nchatgpt.com,40,(not set)\ngoogle,90,/\n"))
        row = got["rows"][0]
        self.assertEqual([row[name] for name in ("visits", "pages", "top_page", "top_page_visits", "visits_without_page")], [110, 1, "/a/", 10, 100])
        self.assertNotIn("real number is higher", " ".join(got["notes"][:4])); self.assertTrue(any("may be missing" in note for note in got["notes"]))
        row = self.fetch("ai_visits", "2026-11-01", "2026-11-28", file=self.file("source,sessions\nchatgpt.com,10\n"))["rows"][0]
        self.assertEqual((row["pages"], row["top_page"], row["top_page_visits"]), (None, "", None))

    def test_a_row_without_a_date_is_not_counted(self):
        got = self.fetch("ai_visits", "2026-11-01", "2026-11-28", file=self.file("Source,Date,Sessions\nchatgpt.com,20261105,5\nchatgpt.com,,500\n"))
        self.assertEqual(got["rows"][0]["visits"], 5); self.assertIn("1 row has no date and is left out", got["notes"])

    def test_rows_of_a_file_that_are_left_out_are_said(self):
        """BUG-1364: an amount in a row without an address went missing without a word."""
        self.put("2026-10-04", HOME + "/a/", "a thing", 100, 10, 3, days=56)
        def notes(report, text):
            return " ".join(self.fetch(report, "2026-11-01", "2026-11-28", file=self.file(text))["notes"])
        for report, good, bad, said in (
                ("page_value", "url,cost,revenue\n/a/,10,100\n,110,1100,Grand total\nTotal,110,1100\n", "(not set),100,1000\n", "1 row has an amount and no address that can be read, so it isn't in any figure here: '(not set)' with cost 100 and revenue 1000"),
                ("ai_visits", "source,sessions\nchatgpt.com,10\n,10,Grand total\n", ",7\n", "CHECK: 1 row has no source and is left out"),
                ("wrong_page", "query,page\na thing,/a/\n", "b thing,a page\n", "CHECK: 1 row of your file has no search or no page that can be read, and is left out: 'b thing'"),
                ("moved_pages", "old,new\n/old/,/a/\n", "/older/,home\n", "CHECK: 1 row of your file has no old or no new address that can be read and is left out: '/older/ to home'"),
                ("analytics_compare", "landing page,sessions\n/a/,10\n,10,Grand total\n", ",7\n", "and 7 of them had no landing page")):
            self.assertNotIn(said[-40:], notes(report, good), report); self.assertIn(said, notes(report, good + bad), report)
        self.assertNotIn("had no landing page", notes("analytics_compare", "landing page,sessions\n,30\n/a/,10\n/b/,20\n"))          # the sum of the others, so it's the total without its name

    def test_dates_with_one_digit(self):
        day = lambda text: str(outside.day_in(text, "a file"))
        for text in ("2026-6-8", "2026-06-08", "20260608", "2026060809", "2026/6/08", "2026.6.8 10:00", "2026-06-08T10:00:00.123456+01:00"):
            self.assertEqual(day(text), "2026-06-08", text)
        for text in ("8/6/2026", "2026-13-01", "2026-6", "202668", "2026-06-08 - 2026-06-14", "2026-06-08 20260614", "2026-06/08", "2026-06-081"):
            with self.assertRaisesRegex(ValueError, "isn't a date", msg=text):
                day(text)

    def test_a_visit_in_a_log_starts_outside_the_site(self):
        self.site("2026-11-01", [10] * 28)
        line = lambda path, came="-", how="GET", day="02/Nov/2026", agent="Mozilla/5.0": f'1.2.3.4 - - [{day}:10:00:00 +0000] "{how} {path} HTTP/1.1" 200 10 "{came}" "{agent}"\n'
        log = "something else first\n" + line("/a/", "https://chatgpt.com/") + "".join(line(f"/p{n}/", "https://www.example.com/a/") for n in range(9)) + line("/a/", "https://chatgpt.com/", "HEAD") + line("/b/", "https://www.google.com/") + line("/a/", day="99/Nov/2026") + line("/a/", day="02/Foo/2026")
        got = self.fetch("ai_visits", "2026-11-01", "2026-11-28", file=self.file(log, "a.log"))
        self.assertEqual((got["rows"][0]["visits"], got["rows"][0]["share_of_visits_pct"]), (1, 50.0)); self.assertTrue(any(note.startswith("3 lines weren't") for note in got["notes"]))

    def test_margins_and_costs_that_are_not_there(self):
        self.site("2026-11-01", [10] * 28)
        value = lambda text: self.fetch("page_value", "2026-11-01", "2026-11-28", file=self.file(text))
        got = value("url,revenue,cost,margin\n/a/,1000,100,\n/b/,1000,100,40\n")
        rows = {row["page"]: row for row in got["rows"] if row["level"] == "page"}
        self.assertEqual((rows["/a/"]["return"], rows["/b/"]["return"]), (None, 300)); self.assertIn("1 of the 2 pages have no margin", " ".join(got["notes"]))
        for margin, want in (("1", -90), ("0.4", 300), ("40", 300), ("0,4", 300)):
            quoted = f'url;revenue;cost;margin\n/a/;1000;100;{margin}\n'
            self.assertEqual(value(quoted)["rows"][0]["return"], want, margin)


class Parts(unittest.TestCase):
    def test_numbers_with_a_point_for_thousands(self):
        self.assertEqual([outside.number("1.234", "f", "x", **how) for how in ({}, {"whole": True}, {"comma": True})], [1.234, 1234, 1234])
        self.assertEqual([outside.number(text, "f", "x") for text in ("0,125", "0.125")], [.125, .125]); self.assertEqual(outside.number("1,234", "f", "x", comma=True), 1.234)
        self.assertTrue(outside.with_commas([{"a": "1.234,50"}], ["a"])); self.assertFalse(outside.with_commas([{"a": "1,234.50"}, {"a": "1,234"}], ["a", None]))

    def test_numbers_however_they_are_written(self):
        for text, want in (("1,234.50", 1234.5), ("1.234,50", 1234.5), ("£12", 12), ("12,5", 12.5), ("1,234", 1234), ("-3", -3), ("", None), ("n/a", None), ("(120.00)", -120), ("(£1,234.50)", -1234.5), ("1e3", 1000), ("1.5E+2", 150), ("−7", -7), ("-£3", -3), ("£-3", -3),
                           ("12.50 €", 12.5), ("US$1,200", 1200), ("kr. 40", 40), ("GBP 5", 5), ("0", 0), (".5", .5), ("1.234.567", 1234567), ("1'234", 1234), ("-", None)):
            self.assertEqual(outside.number(text, "f", "x"), want, text)
        self.assertEqual(outside.number("40%", "f", "x", percent=True), 40)
        for text, want in (("$ (120.00)", -120), ("$(120.00)", -120), ("$ -", None), ("--", None), ("#N/A", None), ("NaN", None), ("12,50 Euro", 12.5), ("100 euros", 100), ("₱500", 500), ("$US 5", 5), ("(12 EUR)", -12), ("Rs. 500", 500), ("R$ 1.234,50", 1234.5), ("$.50", .5), ("£.99", .99), ("-$.50", -.5), ("($.50)", -.5), ("$ .5", .5), ("EUR .5", .5), (".5 €", .5), ("Rs.500", 500), ("kr.40", 40), ("40 kr.", 40), ("R 5", 5), ("RM5", 5), ("Rp 5.000,00", 5000), ("SFr. 5", 5), ("5 руб.", 5), ("5 zl", 5), ("EUR. 500", 500), ("Euro. 500", 500), ("EUR. 5.50", 5.5), ("USD. 1,200", 1200), ("Rs. .50", .5), ("Rs .50", .5), ("1 234,50", 1234.5), ("RM.50", .5), ("$ .500", .5)):
            self.assertEqual(outside.number(text, "f", "x"), want, text)
        for text in ("unknown", "12 of 40", "1,23,4", "1.2.3", "(12", "12)", "(-12)", "--3", "40%", "3 to 4", "2026-11-02", "1e999x", "12abcd", "12k", "1.5M", "€12k", "3 bn", "2 Mio", "12 hr", "5 pct", "120 CR", "$12$x", "£ $5"):
            with self.assertRaisesRegex(ValueError, "isn't a number for sessions", msg=text):
                outside.number(text, "f", "sessions")

    def test_money_is_not_a_count(self):
        """BUG-1325: a column that shifted can put the revenue under Sessions."""
        both = (dt.date(2026, 11, 2), dt.date(2026, 11, 29))
        raw = [dict(url=f"https://www.example.com/{name}", impressions=400, clicks=40) for name in "abc"]
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "f.csv"
            def got(cell):
                path.write_text(f'Landing page,Sessions\n/a,"{cell}"\n', encoding="utf-8")
                return outside.derive_analytics(raw, {"host": "www.example.com", "_file": str(path)}, both, both, [], {})[0]
            for cell in ("\u00a312", "5 USD", "12 \u20ac", "GBP 12", "$0", "R12", "kr 5", "1,234 USD"):
                with self.assertRaisesRegex(ValueError, "money and not a count", msg=cell):
                    got(cell)
            for cell, sessions in (("12", 12), ("1,234", 1234), ("1 234", 1234), ("0", 0)):
                rows = got(cell)
                self.assertEqual([(row["state"], row["clicks"], row["sessions"]) for row in rows[:2]], [("every page", 120, sessions), ("pages in both", 40, sessions)], cell)
                self.assertEqual([row["sessions_per_100_clicks"] for row in rows[:2]], [None, round(sessions / 40 * 100, 1)])
        self.assertEqual(outside.number("\u00a312.50", "f", "revenue"), 12.5)

    def test_a_page_that_is_not_in_the_export_is_not_a_page_without_sessions(self):
        """BUG-1312: three pages with 40 clicks each, and what the file says about them."""
        both = (dt.date(2026, 11, 2), dt.date(2026, 11, 29))
        raw = [dict(url=f"https://www.example.com/{name}", impressions=400, clicks=40) for name in "abc"]
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "f.csv"
            def got(*cells):
                path.write_text("Landing page,Sessions\n" + "".join(f"/{name},{cell}\n" for name, cell in zip("abc", cells) if cell is not None), encoding="utf-8")
                rows, notes = outside.derive_analytics(raw, {"host": "www.example.com", "_file": str(path)}, both, both, [], {})
                return {row["page"][-1:]: (row["state"], row["sessions"], row["sessions_per_100_clicks"]) for row in rows if row["level"] == "page"}, " ".join(notes)
            pages, notes = got("40", "40", None)
            self.assertEqual(pages["c"], ("not in your file", None, None))
            self.assertIn("1 page has clicks (40 in all) and no row in your file", notes); self.assertNotIn("tag is on", notes)
            pages, notes = got("40", "40", "0")
            self.assertEqual(pages["c"], ("clicks but no sessions", 0, 0)); self.assertIn("tag is on", notes); self.assertNotIn("no row in your file", notes)
            raw.append(dict(url="https://www.example.com/d", impressions=50, clicks=0))                # impressions only, and the file doesn't have it
            pages, notes = got("40", "20", None)
            self.assertEqual(pages["d"], ("too few to tell", None, None)); self.assertIn("1 page has clicks (40 in all)", notes)
            self.assertEqual(outside.derive_analytics(raw, {"host": "www.example.com", "_file": str(path)}, both, both, [], {})[0][1], {"level": "all", "page": "", "state": "pages in both", "clicks": 80, "sessions": 60, "sessions_per_100_clicks": 75})     # without the 40 clicks of c
            raw.pop()
            pages, notes = got("0", "0", "80")
            self.assertEqual(pages["c"], ("nothing to compare with", 80, 200)); self.assertIn("usual is 0 sessions, because at least half of your 3 pages", notes); self.assertNotIn("20 clicks or more, so nothing", notes)
            for cell, sessions in (("1 234", 1234), ("1\u00a0234\u00a0567", 1234567), ("1'234", 1234), ("0", 0), ("40.0", 40)):
                self.assertEqual(got(cell, "40", "40")[0]["a"][1], sessions, cell)
            for cell in ("-20", "1.5", "12 34", "1 2345", "1234 567", "1.5 234", "(20)"):
                with self.assertRaisesRegex(ValueError, "whole number from 0|isn't a number for sessions", msg=cell) as error:
                    got(cell, "40", "40")
                self.assertIn(cell, str(error.exception)); self.assertIn("/a", str(error.exception))

    def test_a_total_without_a_name_is_not_a_visit_without_a_page(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "f.csv"
            for rows, unknown in ((("/a,100", "/b,50", ",7", ",157"), 7), (("/a,100", "/b,50", ",150"), 0), (("/a,100", "/b,50", ",7"), 7), (("/a,100", "(not set),5", ",105"), 5)):
                path.write_text("Landing page,Sessions\n" + "\n".join(rows) + "\n")
                self.assertEqual(outside.analytics({"host": "www.example.com", "_file": str(path)})[3], unknown, rows)
            path.write_text("Landing page,Sessions\n/a,100\n# my note\n/b,50\n# ----------\n# Free form, 1\n# ----------\nDate,Sessions\n2026-06-01,999\n")
            self.assertEqual({page: visits for page, visits in outside.analytics({"host": "www.example.com", "_file": str(path)})[2].values()}, {"/a": 100, "/b": 50})

    def test_what_a_file_does_not_say_stays_unknown(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "f.csv"
            both = (dt.date(2026, 11, 2), dt.date(2026, 11, 29))
            cfg = {"site_url": "sc-domain:example.com", "host": "example.com", "_file": str(path), "segments": {"order": [], "patterns": {}}}
            raw = [dict(url="https://example.com/" + name, query="boots", impressions=100, position_sum=200, clicks=40) for name in ("a", "z")]
            write = lambda text: path.write_text(text, encoding="utf-8")
            write("Session source,Sessions\nchatgpt.com,10\ngoogle,20\n")
            self.assertIsNone(outside.derive_visits([{"clicks": 100}], cfg, both, both, [], {})[0][0]["key_events"])
            for cell in ("unknown", ""):
                write(f"Landing page,Sessions\n/a,50\n/z,{cell}\n")
                with self.assertRaisesRegex(ValueError, "sessions"):
                    outside.derive_analytics(raw, cfg, both, both, [], {})
            write("Landing page,Users\n/a,50\n/z,0\n")
            self.assertIn("has 'users' and not sessions", " ".join(outside.derive_analytics(raw, cfg, both, both, [], {})[1]))
            write("query,page\nboots,/a\n")
            rows, notes = outside.derive_targets(raw, cfg, both, both, [], {})
            self.assertEqual((rows[0]["state"], rows[0]["page_shown"]), ("level with another page", "https://example.com/a | https://example.com/z")); self.assertTrue(notes[0].startswith("0 of"))
            write("url,cost,revenue,margin\n/a,100,500,0.5\n")
            rows, notes = outside.derive_worth(raw, cfg, both, both, [], {})
            self.assertEqual((rows[0]["roi_pct"], rows[0]["margin_pct"]), (150, 50)); self.assertIn("read as fractions and 0.5 is 50%", " ".join(notes))
            for cells in ("£100,500\n/z,€5,6", "100 EUR,200 GBP", "£100,200 EUR", "US$100,A$200", "1 USD,2\n/z,3 EUR,4"):
                write(f"url,cost,revenue\n/a,{cells}\n")
                with self.assertRaisesRegex(ValueError, "two currencies", msg=cells):
                    outside.derive_worth(raw, cfg, both, both, [], {})
            write("url,cost,revenue\n/a,(120.00),500\n/z,1,2\n")
            with self.assertRaisesRegex(ValueError, "a cost is below zero"):
                outside.derive_worth(raw, cfg, both, both, [], {})
            write("url,cost,revenue\n/a,120,(20.00)\n/z,1,2\n")
            self.assertEqual(next(row for row in outside.derive_worth(raw, cfg, both, both, [], {})[0] if row["page"].endswith("/a"))["return"], -140)
            for cell, want in (("$5 CAD", "CAD"), ("50 CAD", "CAD"), ("C$5", "CAD"), ("$5", "USD"), ("¥5 CNY", "CNY"), ("5", None), ("Fr. 5", "CHF"), ("$5 EUR", "EUR and USD")):
                self.assertEqual(outside.currency(cell), want, cell)
            write("url,cost,revenue\n/a,£100,200 GBP\n/z,1,2\n")
            self.assertEqual(outside.derive_worth(raw, cfg, both, both, [], {})[0][0]["cost"], 101)
            # what Google Analytics writes under a table: a total, a line of text, another table
            under = ",80\nGrand total,80\n(not set),\n# end of file\n# -----\nNth day,Sessions\n0,5\n"
            write("Landing page,Sessions\n/a,50\n/z,30\n" + under)
            self.assertEqual({key: one[1] for key, one in next(one for one in outside.analytics(cfg) if isinstance(one, dict)).items()}, {"example.com/a": 50, "example.com/z": 30})
            for heading in ("Landing page,28-day active users", "Nth day,30 days", "Nth week,Sessions", "Nth day,/home,/shop", "Country,GA4 sessions", "Country,Revenue 2026", "Event,Week 1", "Event,Top 10 events", "Country,7 day", "Country,Q4", "Country,2026,2025"):           # a heading can have a number in it
                write("Landing page,Sessions\n/a,50\n/z,30\n" + under.replace("Nth day,Sessions\n0,5", heading + "\nUK,4,5"))
                _path, _count, found, unnamed, *_rest = outside.analytics(cfg)
                self.assertEqual(({key: one[1] for key, one in found.items()}, unnamed), ({"example.com/a": 50, "example.com/z": 30}, 0), heading)
            write("Landing page,Sessions\n/a,50\n/z,30\n# Start date: 20261101\nCountry,2025\nUK,5\n")
            self.assertEqual({key: one[1] for key, one in next(one for one in outside.analytics(cfg) if isinstance(one, dict)).items()}, {"example.com/a": 50, "example.com/z": 30})
            write("Landing page,Sessions\n/a,50\n/z,30\n# Start date: 20261101\nCountry,,Users\nUK,4,5\n")
            self.assertEqual(outside.analytics(cfg)[3], 0)
            write("Landing page,Sessions,Note\n/a,50,\n# my note\n(other),,text\n/z,30,\n")
            self.assertEqual({key: one[1] for key, one in outside.analytics(cfg)[2].items()}, {"example.com/a": 50, "example.com/z": 30})
            for read, text in ((lambda: outside.analytics(cfg), "Landing page,Sessions\n/a,50\n/z,1,234\n"), (lambda: outside.derive_worth(raw, cfg, both, both, [], {}), "url,cost,revenue\n/a,10,100\n/z,1,1,234.50\n"),
                               (lambda: outside.derive_visits([{"clicks": 100}], cfg, both, both, [], {}), "Session source,Sessions\ngoogle,50\nchatgpt.com,1,234\n"), (lambda: outside.derive_worth(raw, cfg, both, both, [], {}), "url,cost,currency\n/a,10,EUR\n/z,1,234,EUR\n")):
                write(text)
                with self.assertRaisesRegex(ValueError, "row 3 has more cells than there are headings"):
                    read()
            write("name,url,cost,revenue\nA,/a,10,100\n# my note\nTent,https://example.com/c,,\nZ,/z,1,50\n")
            self.assertEqual(sum(row["revenue"] or 0 for row in outside.derive_worth(raw, cfg, both, both, [], {})[0] if row["level"] == "page"), 150)
            write("Landing page,Sessions\n/a,50\n# my note\n/z,30\n")
            self.assertEqual({key: one[1] for key, one in next(one for one in outside.analytics(cfg) if isinstance(one, dict)).items()}, {"example.com/a": 50, "example.com/z": 30})
            write("Landing page,Sessions\n/a,50\n# my note\n(other),12x\n")
            with self.assertRaisesRegex(ValueError, "'12x' isn't a number"):
                outside.analytics(cfg)
            write(",,\n,,\n")
            with self.assertRaisesRegex(ValueError, "is empty"):
                outside.analytics(cfg)
            write("Session source,Sessions\nchatgpt.com,10\ngoogle,20\n" + under.replace(",80\n", "", 1))
            self.assertEqual(outside.derive_visits([{"clicks": 100}], cfg, both, both, [], {})[0][0]["share_of_visits_pct"], 33.33)
            write("Session source,Sessions\nchatgpt.com,5\ngoogle,\nbing,10\n")
            with self.assertRaisesRegex(ValueError, "sessions is empty for 'google'"):
                outside.derive_visits([{"clicks": 100}], cfg, both, both, [], {})

    def test_which_assistant_a_source_is(self):
        for source, want in (("chatgpt.com / referral", "ChatGPT"), ("https://chatgpt.com/c/1", "ChatGPT"), ("www.perplexity.ai", "Perplexity"), ("google / organic", None), ("notchatgpt.com", None), ("https://example.com/chatgpt.com", None), ("", None)):
            self.assertEqual(outside.assistant(source), want, source)

    def test_a_link_between_two_lists(self):
        linked, chance = trends.together(list(range(40)), [-n for n in range(40)])
        self.assertAlmostEqual(linked, -1); self.assertLess(chance, .01)
        self.assertEqual(trends.together([1] * 40, list(range(40))), (None, None))


if __name__ == "__main__":
    unittest.main()
