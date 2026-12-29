"""Numbers that disagree: each of the six patterns on a small site with a known cause, and the parts counted again without the toolkit's SQL."""
import contextlib
import datetime as dt
import io
import json
import pathlib
import random
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "site")]
import showcase  # noqa: E402
from toolkit import demo, explain, fetch, run  # noqa: E402

FIRST, CHANGE = dt.date(2026, 10, 5), dt.date(2026, 11, 2)
START, END = "2026-11-02", "2026-11-29"
BEFORE, AFTER = 0, 1


def build(path, searches, daily=lambda n: 1.0):
    """searches: [(query, device, country, before, after)], where before and after are (impressions, clicks, position) a day or None."""
    path = str(path)
    pathlib.Path(path).unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript(demo.schema())
    for n in range(56):
        if not daily(n):                                   # a day with no data
            continue
        day, side = FIRST + dt.timedelta(days=n), AFTER if n >= 28 else BEFORE
        for query, device, country, *sides in searches:
            if sides[side] is None:
                continue
            shown, clicks, position = sides[side]
            shown, clicks = round(shown * daily(n)), round(clicks * daily(n))
            hidden = int(query == "")
            total = None if position is None else (position - 1) * shown
            db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), demo.SITE, f"https://example.com/{query}", query, hidden, 0, country, "WEB", device, shown, clicks, total))
            db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)", (day.isoformat(), demo.SITE, query, hidden, country, "WEB", device, shown, clicks, total))
    db.commit()
    db.close()
    return demo.demo_config(path)


def ripple(n):
    """Every other week is a bit busier, so both periods have the same total."""
    return 1 + .1 * (n // 7 % 2)


def phone(query, before, after):
    return (query, "MOBILE", "gbr", before, after)


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.folder = pathlib.Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def ask(self, searches, daily=ripple, **settings):
        cfg = dict(build(self.folder / "t.db", searches, daily), **settings)
        return self.ask_config(cfg)

    def ask_config(self, cfg, start=START, end=END, *more):
        (self.folder / "c.json").write_text(json.dumps(cfg)); out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run.main(["ask", "explain_metrics", "--start", start, "--end", end, "--config", str(self.folder / "c.json"), "--out", str(self.folder / "runs"), "--json", *more])
        said = json.loads(out.getvalue().strip().splitlines()[-1])
        said["patterns"] = [entry["figures"]["pattern"] for entry in said["data"] if entry["name"] == "pattern"]
        said["explained"] = {entry["figures"]["explanation"]: {(one["number"], one["side"]) for one in entry["figures"]["evidence"]} for entry in said["data"] if entry["name"] == "explanation"}
        said["names"] = [entry["name"] for entry in said["data"]]
        said["text"] = " ".join(text for text, _source in said["findings"])
        return said


class SixPatterns(Case):
    """Each site has one cause. Its explanation has to come first and the rival one has to have evidence against it."""

    def test_impressions_up_and_clicks_down(self):
        said = self.ask([phone("a", (1000, 100, 3), (1000, 60, 3)), phone("b", None, (800, 4, 18))])
        self.assertIn("impressions_up_clicks_down", said["patterns"])
        self.assertEqual(next(iter(said["explained"])), "same_place")
        self.assertIn(("clicks", "for"), said["explained"]["same_place"])
        self.assertEqual({("impressions", "for"), ("clicks", "against")} - said["explained"]["different"], set())

    def test_position_improves_because_low_searches_went_and_clicks_fall(self):
        said = self.ask([phone("a", (1000, 100, 3), (1000, 100, 3)), phone("b", (900, 50, 9), None), phone("c", (500, 25, 5), (500, 20, 5))])
        self.assertIn("position_better_clicks_down", said["patterns"])
        self.assertEqual(next(iter(said["explained"])), "different")
        self.assertEqual(said["explained"]["different"], {("clicks", "for"), ("position", "for"), ("ctr", "for"), ("impressions", "for")} & said["explained"]["different"])
        self.assertIn(("position", "for"), said["explained"]["different"])
        self.assertEqual(said["explained"]["moved"], {("clicks", "against"), ("position", "against"), ("ctr", "against")})

    def test_position_worsens_with_new_searches_and_clicks_rise(self):
        said = self.ask([phone("a", (1000, 100, 3), (1000, 100, 3)), phone("b", None, (900, 40, 12))])
        self.assertEqual(said["patterns"], ["position_worse_clicks_up"])
        self.assertEqual(said["explained"].pop("different"), {("clicks", "for"), ("position", "for")})
        self.assertEqual(set(said["explained"]), {"shown", "mix", "moved", "same_place"})          # each rival is there and ruled out
        self.assertFalse([sides for sides in said["explained"].values() if any(side == "for" for _number, side in sides)])
        self.assertIn("Doesn't explain it: places changed: 0 searches moved up and 0 down by 0.5 or more, and 1 by less than that or not at all. Against: 0.0 clicks a day", said["text"])

    def test_ctr_improves_because_poor_impressions_went(self):
        said = self.ask([phone("a", (1000, 100, 3), (1000, 99, 3)), phone("b", (2000, 20, 9), None)])
        self.assertIn("ctr_up_clicks_down", said["patterns"])
        self.assertEqual(next(iter(said["explained"])), "different")
        self.assertIn(("ctr", "for"), said["explained"]["different"])
        self.assertIn(("ctr", "against"), said["explained"]["same_place"])

    def test_position_holds_and_clicks_fall_through_impressions_or_click_rate(self):
        fewer = self.ask([phone("a", (1000, 100, 3), (500, 50, 3)), phone("b", (1000, 40, 6), (500, 20, 6))])
        self.assertEqual((fewer["patterns"], next(iter(fewer["explained"]))), (["position_level_clicks_down"], "shown"))
        self.assertEqual({name for name, sides in fewer["explained"].items() if ("clicks", "for") in sides}, {"shown"})
        self.assertEqual(set(fewer["explained"]), {"shown", "different", "mix", "moved", "same_place"})
        self.assertIn("Google Trends", fewer["text"])
        rate = self.ask([phone("a", (1000, 100, 3), (1000, 60, 3)), phone("b", (1000, 40, 6), (1000, 24, 6))])
        self.assertEqual((rate["patterns"], next(iter(rate["explained"]))), (["position_level_clicks_down"], "same_place"))

    def test_phone_falls_and_desktop_does_not(self):
        said = self.ask([phone("a", (1000, 100, 3), (1000, 60, 5)), ("a", "DESKTOP", "gbr", (800, 80, 3), (800, 80, 3)), phone("only phone", (500, 50, 2), (500, 50, 2)), phone("", (90, 9, 4), (90, 9, 4)), ("", "DESKTOP", "gbr", (90, 9, 4), (90, 9, 4))])
        self.assertIn("device_pattern", said["names"])
        figures = {entry["name"]: entry["figures"] for entry in said["data"]}
        self.assertEqual((figures["device_pattern"]["fell"], figures["device_pattern"]["other"]), ("phone", "desktop"))
        pair = {row["value"]: row for row in figures["same_on_devices"]["rows"]}
        self.assertEqual(figures["same_on_devices"]["pairs"], 1)                       # the search that only phones had isn't in it
        self.assertEqual((pair["MOBILE"]["position_prev"], pair["MOBILE"]["position_now"], pair["DESKTOP"]["position_now"]), (3.0, 5.0, 3.0))
        self.assertEqual({part["part"]: part["side"] for part in figures["device_parts"]["parts"]}, {"moved": "for", "different": "against", "shown": "against", "mix": "against", "same_place": "against", "not_named": "against"})
        self.assertIn("Clicks fell on phone, while the change on desktop was within normal variation.", said["summary"])

    def test_two_devices_that_both_fall_are_not_a_split(self):
        said = self.ask([phone("a", (1000, 100, 3), (1000, 60, 3)), ("a", "DESKTOP", "gbr", (100, 10, 3), (100, 6, 3))])
        self.assertNotIn("device_pattern", said["names"])


class DeviceSplit(unittest.TestCase):
    """The split needs more than one device passing a test and the other one not."""
    def rows(self, phone_after, noise):
        rng, out = random.Random(3), []
        for n in range(56):
            now = n >= 28
            for device, level, spread in (("MOBILE", 1000 * (phone_after if now else 1), .01), ("DESKTOP", 100 * (.9 if now else 1), noise)):
                out.append({"day": (FIRST + dt.timedelta(days=n)).isoformat(), "period": "now" if now else "prev", "device": device, "clicks": level * rng.uniform(1 - spread, 1 + spread), "impressions": 1, "position_sum": None})
        return out

    def test_the_same_fall_on_a_noisy_device_is_not_a_split(self):
        rows = self.rows(.9, .6)
        series = lambda device, period: ([row["clicks"] for row in rows if (row["device"], row["period"]) == (device, period)], [row["day"] for row in rows if (row["device"], row["period"]) == (device, period)])
        (now, now_days), (before, before_days) = series("DESKTOP", "now"), series("DESKTOP", "prev")
        self.assertGreater(explain.S.permutation_test(now, before, now_days, before_days)["p"], .05)          # so it's the split that stops it
        self.assertIsNone(explain.device_split(rows, .05))
        found = explain.device_split(self.rows(.5, .6), .05)
        self.assertEqual((found["fell"], found["other"], found["rose"]), ("MOBILE", "DESKTOP", False))          # desktop fell by a tenth, which could be chance

    def test_two_devices_are_two_tests(self):
        for p, found in ((.03, False), (.02, True)):              # twice .03 is over .05
            with self.subTest(p=p), mock.patch.object(explain.S, "permutation_test", side_effect=[{"p": p, "diff": -500}, {"p": .9, "diff": -1}]):
                self.assertEqual(explain.device_split(self.rows(.5, .6), .05) is not None, found)


class WhenNotToExplain(Case):
    def test_numbers_that_agree_or_did_not_change(self):
        both_fall = self.ask([phone("a", (1000, 100, 3), (1000, 60, 6))])
        self.assertEqual((both_fall["patterns"], both_fall["names"][-1]), ([], "no_conflict"))
        self.assertIn("traffic_change", both_fall["text"])
        noise = random.Random(4)
        level = self.ask([phone("a", (1000, 100, 3), (1000, 100, 3)), phone("b", None, (900, 1, 15))], daily=lambda n: noise.uniform(.8, 1.2))
        self.assertEqual((level["patterns"], level["names"][-1]), ([], "no_conflict"))
        self.assertIn("nothing for the other numbers to disagree with", level["text"])

    def test_too_few_days(self):
        cfg = build(self.folder / "t.db", [phone("a", (1000, 100, 3), (1000, 60, 3))])
        self.assertEqual(self.ask_config(cfg, "2026-11-02", "2026-11-06")["names"], ["no_test"])

    def test_a_week_is_too_short_for_a_strict_level(self):
        cfg = dict(build(self.folder / "t.db", [phone("a", (1000, 100, 3), (1000, 60, 3))]), stats={"alpha": .001})
        said = self.ask_config(cfg, "2026-11-02", "2026-11-08")
        self.assertTrue(said["data"][-1]["figures"]["too_few_days"])
        self.assertIn("too few days to tell", said["text"])

    def test_a_break_in_the_data_and_odd_days_come_before_the_explanations(self):
        said = self.ask([phone("a", (1000, 100, 3), (1000, 60, 3)), phone("b", None, (800, 4, 18))], daily=lambda n: 6 if n == 20 else ripple(n),
                        known_breaks=[{"date": "2026-11-02", "what": "impressions counted another way"}, {"date": "2024-01-01", "end": "2024-02-01", "what": "long ago"}])
        order = said["names"]
        self.assertEqual(order.count("data_break"), 1)
        self.assertLess(max(order.index("data_break"), order.index("odd_days")), order.index("pattern") if "pattern" in order else len(order))
        self.assertIn("2026-10-25", said["text"])
        self.assertTrue(any("known break" in line for line in said["summary"]))

    def test_a_small_part_is_not_evidence_for(self):
        fits, against = explain.weigh({"clicks": -1.0, "impressions": 50.0}, {"clicks": -20.0, "impressions": 100.0}, ("clicks", "impressions"))
        self.assertEqual(([one[0] for one in fits], [one[0] for one in against]), (["impressions"], ["clicks"]))
        self.assertEqual([one[0] for one in explain.weigh({"clicks": -2.0}, {"clicks": -20.0}, ("clicks",))[0]], ["clicks"])

    def test_the_position_only_counts_when_search_console_would_show_it(self):
        way = lambda change, p: explain.direction(change, p, .05, explain.SEEN, explain.SAME_PLACE)
        self.assertEqual([way(.04, .0001), way(.2, .0001), way(-.2, .0001), way(.3, .2)], ["level", "up", "down", "level"])
        self.assertEqual((way(2.3, .06), explain.direction(-300, .06, .05)), ("unclear", "level"))          # it may have moved a lot

    def test_different_weekdays_are_not_explained_away(self):
        """Five quiet weekends against four. Clicks rise 3% on every weekday and the average falls."""
        weekend = lambda n: (FIRST + dt.timedelta(days=n)).weekday() > 4
        path = self.folder / "t.db"
        rng = random.Random(1)
        cfg = build(path, [phone("a", (1000, 100, 3), (1000, 100, 3))], lambda n: (.3 if weekend(n) else 1) * rng.uniform(.99, 1.01))
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            for table in ("url", "site"):
                db.execute(f"DELETE FROM searchdata_{table}_impression WHERE data_date < '2026-10-16'")
                db.execute(f"UPDATE searchdata_{table}_impression SET clicks = clicks * 1.03 WHERE data_date >= '2026-11-07'")
        said = self.ask_config(cfg, "2026-11-07", "2026-11-28")
        self.assertEqual(said["names"], ["weekday_mix"])
        figures = said["data"][0]["figures"]
        self.assertLess(figures["clicks_per_day_now"], figures["clicks_per_day_prev"])          # the average fell
        self.assertEqual(figures["clicks"], "up")
        self.assertEqual(len(said["summary"]), 1)
        self.assertIn("On the same weekdays clicks rose.", said["summary"][0])
        self.assertIn("--start 2026-11-08 --end 2026-11-28", said["text"])
        self.assertNotIn("Clicks fell", said["text"])
        whole = self.ask_config(cfg, "2026-11-08", "2026-11-28")
        self.assertNotIn("weekday_mix", whole["names"])

    def test_one_day_left_out_is_not_too_uneven(self):
        cfg = build(self.folder / "t.db", [phone("a", (1000, 100, 3), (1000, 60, 3)), phone("b", None, (800, 4, 18))], ripple)
        said = self.ask_config(cfg, START, END, "--exclude", "2026-11-04")
        self.assertIn("impressions_up_clicks_down", said["patterns"])

    def test_the_numbers_a_known_break_affects_are_not_evidence(self):
        searches = [phone("a", (1000, 100, 3), (1000, 50, 3)), phone("b", None, (900, 4, 18)), ("a", "DESKTOP", "gbr", (900, 90, 3), (900, 90, 3))]
        broken = lambda affects: [{"date": "2026-11-02", "what": "Counted another way.", "affects": affects}]
        said = self.ask(searches, known_breaks=broken(["impressions", "ctr", "position"]))
        self.assertEqual((said["patterns"], said["explained"]), ([], {}))
        self.assertEqual([name for name in said["names"] if name != "odd_days"], ["data_break", "clicks_test", "other_numbers", "device_pattern"])          # clicks can still be compared
        self.assertNotIn("..", said["text"])
        self.assertIn("so what it affects isn't used here.", " ".join(said["summary"]))
        alone = self.ask(searches[:2], known_breaks=broken(["impressions", "ctr", "position"]))
        self.assertIn("can't be compared across the known break", alone["text"])
        self.assertNotIn("data_break", self.ask(searches, known_breaks=broken([]))["names"])
        some = self.ask(searches[:2], known_breaks=broken(["position"]))          # a pattern that doesn't need the position still holds
        self.assertEqual((some["patterns"], some["explained"]), (["impressions_up_clicks_down"], {}))
        self.assertTrue(any("because position can't be compared" in line for line in some["limits"]), some["limits"])
        level = self.ask([phone("a", (1000, 100, 3), (1000, 60, 3))], known_breaks=broken(["impressions", "ctr"]))
        self.assertEqual(level["patterns"], ["position_level_clicks_down"])
        clicks = self.ask(searches, known_breaks=broken(["clicks"]))
        self.assertEqual(clicks["names"], ["data_break", "clicks_not_comparable"])
        self.assertNotIn("fell", " ".join([clicks["text"], *clicks["summary"]]))

    def test_an_older_config_gets_what_a_break_affects(self):
        from toolkit.events import affects
        shipped = json.loads((ROOT / "toolkit" / "config.example.json").read_text(encoding="utf-8"))["known_breaks"]
        older = [{name: value for name, value in entry.items() if name != "affects"} for entry in shipped]
        self.assertEqual([affects(entry) for entry in older], [entry["affects"] for entry in shipped])
        self.assertIsNone(affects({"date": "2026-01-01", "what": "mine"}))

    def test_the_weekday_advice_works_when_you_follow_it(self):
        weekend = lambda n: (FIRST + dt.timedelta(days=n)).weekday() > 4
        cfg = build(self.folder / "t.db", [phone("a", (1000, 100, 3), (1000, 95, 3))], lambda n: (.3 if weekend(n) else 1) * (1 + .002 * (n % 7)))
        first = self.ask_config(cfg, START, END, "--exclude", "2026-11-04")
        self.assertEqual(first["names"], ["weekday_mix"])
        self.assertIn("`--exclude 2026-10-07,2026-11-04`", first["text"])
        second = self.ask_config(cfg, START, END, "--exclude", "2026-10-07,2026-11-04")
        self.assertEqual(second["patterns"], ["position_level_clicks_down"])

    def test_two_odd_days_in_two_weeks_are_told(self):
        cfg = build(self.folder / "t.db", [phone("a", (1000, 100, 3), (1000, 60, 3))], lambda n: 9 if n in (24, 31) else 1 + .01 * (n % 5))
        said = self.ask_config(cfg, "2026-11-02", "2026-11-08")
        self.assertIn("Odd days in these dates: 2026-10-29, 2026-11-05.", said["text"])

    def test_missing_days_are_told(self):
        said = self.ask([phone("a", (1000, 100, 3), (1000, 60, 3))], daily=lambda n: 0 if 7 <= n < 14 else ripple(n))
        self.assertTrue(any("has data on 21 of 28 days" in line for line in said["limits"]), said["limits"])

    def test_the_days_already_left_out_stay_out(self):
        cfg = build(self.folder / "t.db", [phone("a", (1000, 100, 3), (1000, 60, 3))], lambda n: 6 if n in (20, 30) else ripple(n))
        said = self.ask_config(cfg, START, END, "--exclude", "2026-10-25")
        self.assertIn("`--exclude 2026-10-25,2026-11-04`", said["text"])

    def test_quiet_weekends_are_not_odd_days(self):
        said = self.ask([phone("a", (1000, 100, 3), (1000, 60, 3))], daily=lambda n: .1 if n % 7 > 4 else 1 + .01 * (n % 5))
        self.assertNotIn("odd_days", said["names"])

    def test_a_number_that_did_not_change_is_not_evidence(self):
        noise = random.Random(8)
        said = self.ask([phone("a", (1000, 100, 3), (1000, 60, 3))], daily=lambda n: noise.uniform(.9, 1.1))
        self.assertEqual({number for sides in said["explained"].values() for number, _side in sides}, {"clicks"})


class PartsAddUp(Case):
    """Random searches that come, go, move and hide. Everything is counted again here from the rows, search by search."""
    def rows(self, seed):
        rng, searches, seen = random.Random(seed), [], set()
        for n in range(60):
            key = (f"q{rng.randrange(25)}" if rng.random() > .1 else "", rng.choice(("MOBILE", "DESKTOP", "TABLET")), rng.choice(("gbr", "irl", "usa")))
            if key in seen:
                continue
            seen.add(key)
            side = lambda: None if rng.random() < .3 else (rng.randint(1, 900), rng.randint(0, 60), round(rng.uniform(1, 30), 1))
            searches.append((*key, side(), side()))
        cfg = build(self.folder / "t.db", searches, lambda n: n not in (3, 4, 11))          # 25 days against 28
        return searches, fetch.run_report("query_cohorts", cfg, "sqlite", START, END)

    def test_every_split_adds_up_to_the_change(self):
        for seed in range(8):
            _searches, result = self.rows(seed)
            site = [row for row in result["rows"] if row["level"] == "site"]
            whole, groups = site[0], site[1:]
            for parts, column, tolerance in ((("clicks_change_per_day",), "clicks_change_per_day", .06), (("from_impressions", "from_device_country", "from_click_rate"), "clicks_change_per_day", .06), (("impressions_change_per_day",), "impressions_change_per_day", .4)):
                with self.subTest(seed=seed, column=column, parts=parts):
                    self.assertAlmostEqual(sum(row[part] for row in groups for part in parts), whole[column], delta=tolerance)
            for column, before, now, scale in (("ctr_points", "ctr_prev", "ctr_now", 100), ("position", "position_prev", "position_now", 1)):
                with self.subTest(seed=seed, column=column):
                    self.assertAlmostEqual(sum(row[f"{column}_{part}"] for row in groups for part in ("own", "from_device_country", "from_mix")), scale * (whole[now] - whole[before]), delta=.03)
            splits = explain.splits(result["rows"])
            five = list(splits.values())
            self.assertEqual(set(splits), {"different", "shown", "mix", "moved", "same_place", "not_named"})
            for number, change in (("clicks", whole["clicks_change_per_day"]), ("impressions", whole["impressions_change_per_day"]), ("ctr", 100 * (whole["ctr_now"] - whole["ctr_prev"])), ("position", whole["position_now"] - whole["position_prev"])):
                with self.subTest(seed=seed, five=number):
                    self.assertAlmostEqual(sum(part.get(number, 0) for part in five), change, delta=.4 if number == "impressions" else .06)
            for level in ("device", "country"):
                cut = [row for row in result["rows"] if row["level"] == level and row["state"] == "all"]
                self.assertAlmostEqual(sum(row["ctr_points_own"] + row["ctr_points_from_mix"] for row in cut), 100 * (whole["ctr_now"] - whole["ctr_prev"]), delta=.03)

    def test_a_search_that_nothing_happened_to_has_no_part(self):
        cfg = build(self.folder / "t.db", [phone("a", (1000, 100, 3), (1000, 100, 3)), phone("b", None, (900, 40, 12)), phone("c", (300, 3, 20), None), phone("never shown", (0, 0, 1), (0, 0, 1))])
        rows = {row["state"]: row for row in fetch.run_report("query_cohorts", cfg, "sqlite", START, END)["rows"] if row["level"] == "site"}
        self.assertEqual([rows["both, same place"][f"{name}_{part}"] for name in ("ctr_points", "position") for part in ("own", "from_device_country", "from_mix")], [0] * 6)
        self.assertEqual({state: row["items"] for state, row in rows.items()}, {"all": 3, "both, same place": 1, "new": 1, "lost": 1})

    def test_a_few_leftover_impressions_say_nothing_about_a_click_rate(self):
        for left in (None, (1, 0, 3)):
            with self.subTest(left=left):
                said = self.ask([("a", "DESKTOP", "gbr", (1000, 100, 3), left), ("a", "MOBILE", "ind", None, (1000, 10, 3))], daily=lambda n: 1)
                part = {entry["figures"]["explanation"]: entry["figures"]["evidence"][0] for entry in said["data"] if entry["name"] == "explanation"}
                self.assertAlmostEqual(part["mix"]["part"], -90, delta=.3)
                self.assertEqual(part["same_place"]["side"], "against")
        rows = build(self.folder / "t.db", [phone("a", (1000, 100, 3), (1, 0, 3))])          # and the same for a search that nearly went
        site = {row["state"]: row for row in fetch.run_report("query_cohorts", rows, "sqlite", START, END)["rows"] if row["level"] == "site"}
        self.assertLess(abs(site["both, same place"]["from_click_rate"]), .3)

    def test_a_search_with_nothing_to_compare_has_no_place(self):
        cfg = build(self.folder / "t.db", [("a", "DESKTOP", "gbr", (100, 9, 20), (0, 0, 1)), ("a", "MOBILE", "ind", (0, 0, 1), (100, 9, 3))])          # a row can have no impressions
        rows = fetch.run_report("query_cohorts", cfg, "sqlite", START, END)["rows"]
        self.assertEqual({row["state"] for row in rows if row["level"] == "site"}, {"all", "both"})
        self.assertIn("1 can't be compared", explain.about("moved", rows, "searches")[0])

    def test_a_small_move_still_counts_toward_the_position(self):
        cfg = build(self.folder / "t.db", [phone("a", (1000, 100, 3), (1000, 100, 3.4)), phone("b", (1000, 100, 9), (1000, 100, 7))])
        parts = explain.splits(fetch.run_report("query_cohorts", cfg, "sqlite", START, END)["rows"])
        self.assertAlmostEqual(parts["moved"]["position"], (.4 - 2) / 2, delta=.002)

    def test_a_shift_between_countries_or_devices_is_not_a_click_rate(self):
        for places in (("MOBILE", "gbr"), ("MOBILE", "ind")), (("DESKTOP", "gbr"), ("MOBILE", "gbr")):
            with self.subTest(places=places):
                said = self.ask([("a", *places[0], (1500, 300, 3), (300, 60, 3)), ("a", *places[1], (500, 10, 3), (1700, 34, 3))])
                self.assertEqual((said["patterns"], next(iter(said["explained"]))), (["position_level_clicks_down"], "mix"))
                self.assertEqual({name: sides for name, sides in said["explained"].items() if ("clicks", "for") in sides}, {"mix": {("clicks", "for")}})
                self.assertIn("other devices or in other countries", " ".join(said["summary"]))
                self.assertIn("Doesn't explain it: the click rate changed at the same place: ", said["text"])
                self.assertNotIn("CTR 1", said["text"].split("at the same place: ")[1].split(" Against")[0])
                self.assertNotIn("title", said["text"])                # the advice for a click rate that fell

    def test_each_group_is_what_a_count_by_hand_gives(self):
        checked = 0
        for seed in range(8):
            searches, result = self.rows(seed)
            total, cells = {}, {}
            for query, _device, _country, *sides in searches:
                if sides == [None, None]:
                    continue
                cell = total.setdefault(query, [[0, 0, 0.0], [0, 0, 0.0]])
                for side in (BEFORE, AFTER):
                    if sides[side]:
                        cells.setdefault(query, {}).setdefault((_device, _country), [None, None])[side] = sides[side]
                        shown, clicks, position = sides[side]
                        for index, value in enumerate((shown, clicks, (position - 1) * shown)):
                            cell[side][index] += value
            shown = [sum(cell[side][0] for cell in total.values()) for side in (BEFORE, AFTER)]
            expected = {}
            for query, (old, new) in total.items():
                same = [(before, after) for before, after in cells[query].values() if before and after]          # on the same device in the same country
                share = lambda before, after: 2 * before[0] * after[0] / (before[0] + after[0])
                own = lambda change: sum(share(before, after) * change(before, after) for before, after in same)
                own_rate, own_place = own(lambda before, after: after[1] / after[0] - before[1] / before[0]), own(lambda before, after: after[2] - before[2])
                moved = own_place / sum(share(before, after) for before, after in same) if same else None
                state = "not named" if not query else "new" if not old[0] else "lost" if not new[0] else "both" if moved is None else "both, higher" if moved <= -.5 else "both, lower" if moved >= .5 else "both, same place"
                group = expected.setdefault(state, {"items": 0, "clicks": 0.0, "from_impressions": 0.0, "from_click_rate": 0.0, "from_device_country": 0.0, "ctr_own": 0.0, "position_own": 0.0})
                group["items"] += 1
                group["clicks"] += new[1] - old[1]
                if old[0] and new[0]:
                    impressions = (new[0] - old[0]) * (old[1] + new[1]) / (old[0] + new[0])          # at the click rate of both together
                    group["from_impressions"] += impressions
                    group["from_click_rate"] += own_rate
                    group["from_device_country"] += new[1] - old[1] - impressions - own_rate
                    group["ctr_own"] += 100 * own_rate / (sum(shown) / 2)
                    group["position_own"] += own_place / (sum(shown) / 2)
                else:
                    group["from_impressions"] += new[1] - old[1]
            got = {row["state"]: row for row in result["rows"] if row["level"] == "site" and row["state"] != "all"}
            self.assertEqual(set(got), set(expected))
            for state, group in expected.items():
                with self.subTest(seed=seed, state=state):
                    row = got[state]
                    self.assertEqual(row["items"], group["items"])
                    # build() lifts nothing here, so a day is exactly the figures above
                    self.assertAlmostEqual(row["clicks_change_per_day"], group["clicks"], delta=.011)
                    for column in ("from_impressions", "from_device_country", "from_click_rate"):
                        self.assertAlmostEqual(row[column], group[column], delta=.021)
                    self.assertAlmostEqual(row["ctr_points_own"], group["ctr_own"], delta=.0011)
                    self.assertAlmostEqual(row["position_own"], group["position_own"], delta=.0011)
                    checked += 1
        self.assertGreater(checked, 35)


class ExampleSite(Case):
    def test_the_built_in_answer_is_found_and_the_figures_are_in_the_sentences(self):
        showcase.make_mixed(self.folder)
        said = self.ask_config(json.loads((self.folder / "mixed.json").read_text()))
        self.assertEqual(said["patterns"], ["impressions_up_clicks_down"])
        self.assertEqual(next(iter(said["explained"])), "same_place")
        self.assertEqual(said["explained"]["different"], {("impressions", "for"), ("ctr", "for"), ("clicks", "against")})
        self.assertEqual(set(said["explained"]), {"same_place", "different", "shown", "mix", "moved"})
        self.assertEqual(next(entry["figures"]["new"] for entry in said["data"] if entry["figures"].get("explanation") == "different"), 36)
        self.assertIn("Clicks fell on phone and rose on desktop.", said["summary"])
        parts = {one["part"]: one["clicks_change_per_day"] for one in next(entry["figures"]["parts"] for entry in said["data"] if entry["name"] == "device_parts")}
        phone_change = next(entry["figures"]["phone_now"] - entry["figures"]["phone_prev"] for entry in said["data"] if entry["name"] == "device_pattern")
        self.assertAlmostEqual(sum(parts.values()), phone_change, delta=.1)          # the phone's own parts, not the desktop's
        for (text, _source), entry in zip(said["findings"], said["data"]):
            for one in entry["figures"].get("evidence", []):
                self.assertIn(explain.amount(one["part"], one["number"]), text)
                self.assertIn(explain.amount(one["change"], one["number"]), text)


class Discover(Case):
    def test_discover_follows_pages_and_never_mentions_a_position(self):
        path = self.folder / "t.db"
        cfg = build(path, [phone("a", (1000, 100, None), (1000, 60, None)), phone("b", None, (800, 4, None))], ripple)
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE searchdata_url_impression SET search_type = 'DISCOVER', query = ''")
            db.execute("DELETE FROM searchdata_site_impression")          # the API copy has none in this table
        said = self.ask_config(cfg, START, END, "--search-type", "DISCOVER")
        self.assertIn("impressions_up_clicks_down", said["patterns"])
        self.assertEqual(next(iter(said["explained"])), "same_place")
        self.assertNotIn("position", said["text"].lower())
        self.assertNotIn("searches", " ".join([said["text"], *said["summary"]]))
        self.assertNotIn("place", " ".join([said["text"], *said["summary"], *said["limits"]]).lower())
        whole = {one["number"]: one["change"] for entry in said["data"] if entry["name"] == "explanation" for one in entry["figures"]["evidence"]}
        for number, change in whole.items():
            self.assertAlmostEqual(sum(one["part"] for entry in said["data"] if entry["name"] == "explanation" for one in entry["figures"]["evidence"] if one["number"] == number), change, delta=.4)


if __name__ == "__main__":
    unittest.main()
