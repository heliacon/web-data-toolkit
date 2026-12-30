"""The statistics module against cases with known answers."""
import datetime as dt
import pathlib
import random
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from toolkit import stats as S  # noqa: E402


def days(start, n):
    s = dt.date.fromisoformat(start)
    return [(s + dt.timedelta(days=i)).isoformat() for i in range(n)]


class Stats(unittest.TestCase):
    def test_no_difference_is_not_significant(self):
        rng = random.Random(1); a = [rng.gauss(100, 10) for _ in range(28)]; b = [rng.gauss(100, 10) for _ in range(28)]
        self.assertGreater(S.permutation_test(a, b)["p"], 0.05)

    def test_a_clear_drop_is_significant_and_the_interval_holds_it(self):
        rng = random.Random(2); a = [rng.gauss(70, 5) for _ in range(28)]; b = [rng.gauss(100, 5) for _ in range(28)]
        self.assertLess(S.permutation_test(a, b)["p"], 0.001)
        lo, hi = S.bootstrap_diff(a, b)["diff_ci"]
        self.assertTrue(lo < -30 + 6 and hi > -30 - 6 and hi < 0)

    def test_weekday_matching_removes_a_weekday_mix_artefact(self):
        # weekends 50, weekdays 150. Period a has one extra weekend day's worth of mix (starts on a Saturday) -> a raw
        # test sees a difference; within weekdays every value is identical, so the matched test sees none.
        da, db = days("2026-11-07", 9), days("2026-10-26", 9)    # a: Sat.., b: Mon..
        f = lambda d: 50.0 if dt.date.fromisoformat(d).weekday() >= 5 else 150.0
        a, b = [f(d) for d in da], [f(d) for d in db]
        self.assertNotEqual(S._mean(a), S._mean(b))
        self.assertEqual(S.permutation_test(a, b, da, db)["p"], 1.0)

    def test_ctr_interval_by_day(self):
        # 28 days at 10% CTR vs 28 at 5%, 1000 impressions a day, small noise: the interval excludes 0
        rng = random.Random(3)
        ia = [1000] * 28; ca = [100 + rng.randint(-5, 5) for _ in ia]; ib = [1000] * 28; cb = [50 + rng.randint(-5, 5) for _ in ib]
        r = S.ratio_test(ca, ia, cb, ib)
        self.assertTrue(r["ci"][0] > 0.04 and r["ci"][1] < 0.06 and r["p"] < 0.01)

    def test_two_proportion_matches_a_hand_calculation(self):
        r = S.two_proportion(60, 1000, 40, 1000)        # p=0.05, se=sqrt(.05*.95*.002)=0.009747; z=2.052
        self.assertAlmostEqual(r["z"], 2.0518, places=3); self.assertAlmostEqual(r["p"], 0.0402, places=3)

    def test_change_point_finds_the_step_day(self):
        d = days("2026-10-01", 60); v = [15.0 if i < 40 else 9.0 for i in range(60)]
        cp = S.change_point(v, d)
        self.assertEqual(cp["day"], d[40]); self.assertLess(cp["p"], 0.01)

    def test_one_spike_does_not_move_the_change_point(self):
        # BUG-1210: 300 on day 0 among 15s, step 15 -> 9 on day 21. A mean-based split chose day 7 ("57.9 -> 11.4").
        d = days("2026-10-20", 42); v = [300.0] + [15.0] * 20 + [9.0] * 21
        cp = S.change_point(v, d)
        self.assertEqual(cp["day"], "2026-11-10"); self.assertLess(cp["p"], 0.01)
        self.assertEqual((cp["before"], cp["after"]), (15.0, 9.0))     # medians: the spike does not set the level

    def test_no_step_no_change_point(self):
        rng = random.Random(4); d = days("2026-10-01", 60); v = [rng.gauss(100, 10) for _ in range(60)]
        self.assertGreater(S.change_point(v, d)["p"], 0.05)

    def test_one_spike_does_not_hide_a_drop_in_the_rank_test(self):
        # 8 baseline weeks at 10/day with one 310 spike; 7 recent days at 4: every recent day is the lowest of its weekday
        bd = days("2026-09-15", 56); b = [10.0] * 56; b[35] = 310.0
        rd = days("2026-11-10", 7); r = [4.0] * 7
        self.assertGreater(S.permutation_test(r, b, rd, bd, n=2000)["p"], 0.05)   # the mean test is fooled by the spike
        self.assertLess(S.stratified_rank_test(r, b, rd, bd, n=4000)["p"], 0.01)  # the rank test is not

    def test_holm_matches_a_known_example(self):
        self.assertEqual([round(x, 4) for x in S.holm([0.01, 0.04, 0.03])], [0.03, 0.06, 0.06])

    def test_same_input_same_answer(self):
        a, b = [1.0, 2, 3, 4, 5, 6, 7], [2.0, 3, 4, 5, 6, 7, 8]
        self.assertEqual(S.permutation_test(a, b)["p"], S.permutation_test(a, b)["p"])


class WeekdayMix(unittest.TestCase):
    """BUG-1214: 10 days from a Monday against the 10 days before (from a Friday) hold different weekday mixes.
    Weekdays 100 clicks, weekends 40. The raw means differ by +15.8% with no change at all."""
    def setUp(self):
        self.now, self.prev = days("2026-11-09", 10), days("2026-10-30", 10)
        self.val = lambda d, f=1.0: (100 if __import__("datetime").date.fromisoformat(d).weekday() < 5 else 40) * f

    def test_no_change_reads_as_no_change(self):
        a = [self.val(d) for d in self.now]; b = [self.val(d) for d in self.prev]
        ci = S.bootstrap_diff(a, b, self.now, self.prev, n=2000); t = S.permutation_test(a, b, self.now, self.prev, n=2000)
        self.assertAlmostEqual(ci["pct"], 0.0, places=6); self.assertAlmostEqual(t["diff"], 0.0, places=6)
        self.assertGreater(t["p"], 0.5)

    def test_a_real_20_percent_drop_is_found(self):
        a = [self.val(d, 0.8) for d in self.now]; b = [self.val(d) for d in self.prev]
        ci = S.bootstrap_diff(a, b, self.now, self.prev, n=2000); t = S.permutation_test(a, b, self.now, self.prev, n=4000)
        self.assertAlmostEqual(ci["pct"], -20.0, places=6); self.assertLess(t["p"], 0.05)


class RatioWithEmptyDays(unittest.TestCase):
    def test_a_resample_with_no_impressions_is_left_out_not_scored_zero(self):
        # BUG-1219: days with 0 impressions; a resample of only such days used to count as CTR 0
        d = days("2026-11-02", 7); ca, ia = [0, 0, 0, 0, 0, 0, 10], [0, 0, 0, 0, 0, 0, 100]
        cb, ib = [10] * 7, [100] * 7
        r = S.ratio_test(ca, ia, cb, ib, n=500)
        self.assertGreater(r["dropped"], 0); self.assertAlmostEqual(r["ci"][0], 0.0, places=9)   # every kept resample: CTR 0.1 vs 0.1
        with self.assertRaises(ValueError): S.ratio_test([0] * 7, [0] * 7, cb, ib, n=50)


class RatioTest(unittest.TestCase):
    """BUG-1256: the old p-value came from a bootstrap. It depended on the direction of the change and gave a false alarm
    every time for one week against one week."""
    def setUp(self):
        self.now, self.before = days("2026-11-02", 28), days("2026-10-05", 28)

    def test_swapping_the_periods_gives_the_same_answer(self):
        rng = random.Random(5); impressions = [100] * 28
        one, none = [1] + [0] * 27, [0] * 28
        some, more = [rng.randint(2, 9) for _ in range(28)], [rng.randint(3, 11) for _ in range(28)]
        for a, b in ((one, none), (some, more)):
            there = S.ratio_test(a, impressions, b, impressions, self.now, self.before, n=2000)
            back = S.ratio_test(b, impressions, a, impressions, self.now, self.before, n=2000)
            self.assertAlmostEqual(there["diff"], -back["diff"]); self.assertAlmostEqual(there["p"], back["p"], delta=0.03)
        self.assertEqual(S.ratio_test(one, impressions, none, impressions, self.now, self.before, n=500)["p"], 1.0)
        self.assertEqual(S.ratio_test(none, impressions, one, impressions, self.now, self.before, n=500)["p"], 1.0)

    def test_the_same_ratio_every_day_is_no_change(self):
        impressions = [100 + i for i in range(28)]; clicks = [i / 10 for i in impressions]
        r = S.ratio_test(clicks, impressions, clicks[::-1], impressions[::-1], self.now, self.before, n=500)
        self.assertEqual(r["p"], 1.0)
        self.assertEqual(S.ratio_test([0] * 28, impressions, [0] * 28, impressions, self.now, self.before, n=500)["p"], 1.0)

    def test_false_alarms_stay_near_5_percent(self):
        for length in (7, 14, 28):
            rng, alarms = random.Random(length), 0
            now, before = days("2026-11-02", length), days("2026-08-03", length)
            for _ in range(100):
                clicks = lambda: [round(rng.gauss(30, 5.5)) for _ in range(length)]
                alarms += S.ratio_test(clicks(), [1000] * length, clicks(), [1000] * length, now, before, n=150)["p"] < 0.05
            self.assertLessEqual(alarms, 12, length)             # 5 expected. The old test gave 100, 15 and 10

    def test_one_week_against_one_week_has_an_interval_with_a_width(self):
        now, before, rng = days("2026-11-09", 7), days("2026-11-02", 7), random.Random(8)
        a, b = [rng.randint(5, 15) for _ in range(7)], [rng.randint(5, 15) for _ in range(7)]
        low, high = S.ratio_test(a, [100] * 7, b, [100] * 7, now, before, n=1000)["ci"]
        self.assertLess(low, high)
        low, high = S.bootstrap_diff(a, b, now, before, n=1000)["diff_ci"]
        self.assertLess(low, high)

    def test_a_clear_change_is_found_in_one_week(self):
        now, before = days("2026-11-09", 7), days("2026-11-02", 7)
        r = S.ratio_test([20, 21, 19, 22, 20, 18, 21], [100] * 7, [10, 11, 9, 10, 12, 10, 9], [100] * 7, now, before, n=2000)
        self.assertLess(r["p"], 0.05); self.assertGreater(r["ci"][0], 0.05)

    def test_a_different_weekday_mix_is_not_a_change(self):
        now, before = days("2026-11-09", 10), days("2026-10-30", 10)      # weekends convert at half the rate
        clicks = lambda dates: [5 if dt.date.fromisoformat(d).weekday() >= 5 else 10 for d in dates]
        self.assertGreater(S.ratio_test(clicks(now), [100] * 10, clicks(before), [100] * 10, now, before, n=1000)["p"], 0.5)

    def test_the_interval_agrees_with_the_p_value_when_the_weekdays_differ(self):
        now, before = days("2026-11-09", 17), days("2026-10-23", 17)      # the same 17 days long, other weekdays twice
        rng = random.Random(9)
        clicks = lambda dates: [(50 if dt.date.fromisoformat(d).weekday() >= 5 else 100) + rng.randint(-3, 3) for d in dates]
        r = S.ratio_test(clicks(now), [1000] * 17, clicks(before), [1000] * 17, now, before, n=2000)
        self.assertGreater(abs(r["mix"]), 0.002); self.assertLess(abs(r["diff"]), 0.002)
        self.assertTrue(r["ci"][0] <= 0 <= r["ci"][1]); self.assertGreater(r["p"], 0.05)

    def test_whole_weeks_have_no_weekday_mix_whatever_their_number(self):
        r = S.ratio_test([5, 6] * 14, [100] * 28, [6, 5] * 7, [100] * 14, days("2026-11-02", 28), days("2026-10-19", 14), n=200)
        self.assertEqual(r["mix"], 0.0)

    def test_less_than_a_full_week_has_no_interval(self):
        now, before = days("2026-11-09", 5), days("2026-11-02", 5)
        self.assertEqual(S.bootstrap_diff([4, 5, 6, 5, 4], [7, 8, 7, 9, 8], now, before, n=50)["pct_ci"], (None, None))

    def test_too_few_days_say_so(self):
        week, week_before = days("2026-11-09", 7), days("2026-11-02", 7)
        self.assertAlmostEqual(S.smallest_p(week, week_before), 2 / 2 ** 7)
        self.assertAlmostEqual(S.smallest_p(week[:3], week_before[:3]), 2 / 2 ** 3)
        self.assertEqual(S.smallest_p(week[:2], week_before[5:]), 1.0)         # no weekday in common
        self.assertIn("too few days to tell", S.describe(0.25, 0.05, 0.25))
        self.assertEqual(S.bootstrap_diff([5, 6], [7, 8], week[:2], week_before[:2], n=50)["pct_ci"], (None, None))
        self.assertEqual(S.percent_change({"pct": -4.0, "pct_ci": (None, None)}), "-4.0%, too few days for an interval")
        self.assertIn("no percentage", S.percent_change({"pct": None, "pct_ci": (None, None)}))

    def test_an_interval_without_width_says_that_it_is_no_proof(self):
        flat = S.bootstrap_diff([80] * 7, [100] * 7, days("2026-11-08", 7), days("2026-11-01", 7))
        self.assertIn("-20.0% to -20.0% (it has no width", S.percent_change(flat))
        same = S.bootstrap_diff([70 + n for n in range(7)], [80 + n for n in range(7)], days("2026-11-08", 7), days("2026-11-01", 7))     # 10 fewer every day
        self.assertIn("no width", S.percent_change(same))
        week = [100, 90, 95, 101, 99, 120, 80]                  # 10% fewer every day, which has a width in clicks and none in percent
        self.assertIn("no width", S.percent_change(S.bootstrap_diff([.9 * n for n in week], week, days("2026-11-08", 7), days("2026-11-01", 7))))
        usual = S.bootstrap_diff([70, 80, 75, 66, 90, 71, 69], [100, 90, 95, 101, 99, 120, 80], days("2026-11-08", 7), days("2026-11-01", 7))
        self.assertNotIn("no width", S.percent_change(usual)); self.assertEqual(S.no_width((None, None)), "")


class DashboardAndPlaybookAgree(unittest.TestCase):
    def test_both_use_one_calculation_and_the_configured_level(self):
        from toolkit import measures
        now, before, rng = days("2026-11-02", 28), days("2026-10-05", 28), random.Random(6)
        rows = lambda dates, drop: [{"day": d, "clicks": rng.randint(8, 14), "impressions": 200, "position_sum": 200 * (4 + drop + rng.random())} for d in dates]
        by_period = {"now": rows(now, 1), "prev": rows(before, 0)}
        columns = lambda name: ([r["day"] for r in by_period[name]], *([r[k] for r in by_period[name]] for k in ("clicks", "impressions", "position_sum")))
        tests = S.headline_tests(columns("now"), columns("prev"))
        dates = {name: columns(name)[0] for name in by_period}
        for alpha in (0.05, 0.9):
            words = measures.verdicts_of(measures.series_of(by_period), dates, alpha)
            self.assertEqual(words, {key: "beyond normal variation" if test["p"] < alpha else "no clear change" for key, test in tests.items()})
        self.assertEqual(words["position"], "beyond normal variation")
        # every weekday is up and the period has more weekend days: the plain average fell, so the tile can't back it with the test
        dates_of = lambda first, count: [(dt.date(2026, 8, 1) + dt.timedelta(first + n)).isoformat() for n in range(count)]
        level = lambda day, lift: (200 if dt.date.fromisoformat(day).weekday() > 4 else 1000) * lift + int(day[-2:]) % 3
        spans = {"now": dates_of(0, 30), "prev": dates_of(-30, 30)}
        made = {name: [{"day": day, "clicks": level(day, 1.02 if name == "now" else 1), "impressions": 10000, "position_sum": 1} for day in span] for name, span in spans.items()}
        self.assertEqual(measures.verdicts_of(measures.series_of(made), spans, 0.05)["clicks"], "the weekdays differ")
        # five Saturdays and Sundays before and four after: a small gain on every weekday looks larger than it is
        spans = {"now": dates_of(30, 30), "prev": dates_of(0, 30)}
        made = {name: [{"day": day, "clicks": level(day, 1.02 if name == "now" else 1), "impressions": 10000, "position_sum": 1} for day in span] for name, span in spans.items()}
        series = measures.series_of(made)
        plain, tests = measures.headline(series, "now", "clicks") - measures.headline(series, "prev", "clicks"), measures.tests_of(series, spans)[0]
        self.assertGreater(plain, 2 * tests["clicks"]["diff"]); self.assertGreater(tests["clicks"]["diff"], 0)
        self.assertEqual(measures.verdicts_of(series, spans, 0.05)["clicks"], "partly the weekdays")
        few = {name: period[:3] for name, period in by_period.items()}
        self.assertEqual(set(measures.verdicts_of(measures.series_of(few), {n: d[:3] for n, d in dates.items()}, 0.05).values()), {"too few days to tell"})


if __name__ == "__main__":
    unittest.main()
