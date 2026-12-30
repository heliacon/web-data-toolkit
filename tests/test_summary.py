"""The short summary above the findings: plain sentences from the figures and nothing the findings don't hold."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from toolkit.summary import summary  # noqa: E402

found = lambda name, **figures: {"name": name, "figures": figures}
moved = lambda **by: [{"segment": name, "clicks_change_per_day": change, "adjusted_p": .001} for name, change in by.items()]
HEADLINE = found("headline", clicks_per_day_prev=1236.14, clicks_per_day_now=1030.36, clicks_change_pct=-16.6)


class Sentences(unittest.TestCase):
    def test_what_changed_and_by_how_much(self):
        self.assertEqual(summary([HEADLINE]), ["Clicks fell from 1,236 to 1,030 a day (-16.6%)."])
        self.assertEqual(summary([found("headline", clicks_per_day_prev=0, clicks_per_day_now=4.25, clicks_change_pct=None)]), ["Clicks rose from 0 to 4.2 a day."])
        self.assertEqual(summary([found("headline", clicks_per_day_prev=5.0, clicks_per_day_now=5.0, clicks_change_pct=0.0)]), ["Clicks stayed at 5.0 a day."])

    def test_the_verdict_belongs_to_the_change_before_it(self):
        tested = lambda **more: found("clicks_test", **{**dict(clicks_per_day_prev=20.0, clicks_per_day_now=19.0, alpha=.05, smallest_p=.001, beyond_normal_variation=False), **more})
        stopped = lambda **more: found("stopped", **{**dict(too_few_days=False, hidden_by_outlier_days=False), **more})
        odd = found("outlier_days", days=[{"day": "2026-10-20"}], clicks_per_day_prev=24.9, clicks_per_day_now=28.9, beyond_normal_variation=True)
        self.assertEqual(summary([tested(), stopped()]), ["Clicks fell from 20.0 to 19.0 a day.", "That can't be told apart from normal day-to-day variation.", "So there's no clear change to explain yet."])
        self.assertEqual(summary([tested(), odd, stopped(hidden_by_outlier_days=True)])[1:],
                         ["That can't be told apart from normal day-to-day variation.", "Without the odd day (20 October 2026) it's 24.9 to 28.9 a day, which is more than normal variation.",
                          "So there's a change that only shows without the odd days. Find out what caused them first."])
        same = found("outlier_days", days=[{"day": "2026-10-20"}], clicks_per_day_prev=15.0, clicks_per_day_now=15.0, beyond_normal_variation=False)
        self.assertEqual(summary([same]), ["Without the odd day (20 October 2026) it's 15.0 to 15.0 a day, which can't be told apart from normal variation."])
        self.assertEqual(summary([tested(smallest_p=.2), stopped(too_few_days=True)])[1:], ["There are too few days to tell whether that's a real change."])
        self.assertIn("more than normal", summary([tested(beyond_normal_variation=True)])[1])

    def test_a_small_change_is_not_called_no_change(self):
        head = lambda before, now, pct: summary([found("headline", clicks_per_day_prev=before, clicks_per_day_now=now, clicks_change_pct=pct)])[0]
        self.assertEqual(head(.14, .07, -50.0), "Clicks fell from 0.14 to 0.07 a day (-50.0%).")
        self.assertEqual(head(10000, 10000.6, 0.0), "Clicks rose from 10,000 to 10,001 a day.")
        self.assertEqual(head(10000, 10000.2, 0.0), "Clicks rose from 10,000.0 to 10,000.2 a day.")
        self.assertEqual(head(999.96, 1000.0, 0.0), "Clicks rose from 999.96 to 1,000.00 a day.")

    def test_only_a_group_with_a_real_change_is_named(self):
        rows = [{"segment": "guides", "clicks_change_per_day": -48.4, "adjusted_p": .14}, {"segment": "shop", "clicks_change_per_day": -33.04, "adjusted_p": .0004}]
        self.assertEqual(summary([found("segments", rows=rows)]), ["The biggest change that's more than normal variation is in shop (-33.0 a day)."])

    def test_tables_that_disagree_are_said_first(self):
        said = summary([HEADLINE, found("cross_check", ok=False, gap_pct=33.3, site_clicks_per_day=9.0, page_clicks_per_day=12.0),
                        found("routes", clicks_change_per_day=2.0, from_impressions=0.0, from_click_rate=2.0)])
        self.assertIn("The page table has 12.0 clicks a day where the site table has 9.0", said[1])
        self.assertIn("went the other way", said[2])
        self.assertEqual(len(summary([HEADLINE, found("cross_check", ok=True, gap_pct=0.0)])), 1)

    def test_the_largest_group_and_one_that_went_the_other_way(self):
        self.assertEqual(summary([found("by_segment", rows=moved(guides=-252.57, shop=48.25, home=-1.5))]),
                         ["The biggest change is in guides (-252.6 a day), while shop went the other way (+48.2 a day)."])
        self.assertEqual(summary([found("segments", rows=moved(guides=-9.0, shop=-3.0, home=1.0))]), ["The biggest change is in guides (-9.0 a day)."])
        self.assertEqual(summary([found("by_segment", rows=moved(guides=0.0))]), [])
        self.assertEqual(summary([found("segments", rows=moved(a=-1.0)), found("no_single_segment")]), ["No single page group stands out, so the test can't say where the change is."])

    def test_odd_days_routes_and_updates(self):
        self.assertEqual(summary([found("routes", clicks_change_per_day=-205.8, from_impressions=-30.58, from_click_rate=-175.21)]),
                         ["Click rate accounts for -175.2 clicks a day and impressions for -30.6."])
        self.assertEqual(summary([found("without_outlier_days", clicks_change_pct=-14.9, days=["2026-10-21"])]), ["Without the odd day (21 October 2026) the change is -14.9%."])
        self.assertEqual(summary([found("without_outlier_days", clicks_change_pct=None, clicks_per_day_prev=0.0, clicks_per_day_now=3.0, days=["2026-10-20"])]),
                         ["Without the odd day (20 October 2026) it's 0 to 3.0 a day."])
        self.assertEqual(summary([found("google_updates", updates=[{}])]), ["1 Google update overlaps these dates. That's timing and doesn't show a cause."])
        self.assertEqual(summary([found("reach_yoy", pages_prev=4, pages_now=3, change_pct=-25.0)]), ["Pages with impressions against the same weekdays last year: 4 before and 3 now (-25.0%)."])
        self.assertIn("three complete years", summary([found("too_few_years", complete_years=2)])[0])
        self.assertEqual(summary([found("without_outlier_days", clicks_change_pct=-14.9, days=["2026-10-21", "2026-10-22", "2026-10-23", "2026-10-24"])]),
                         ["Without the 4 odd days the change is -14.9%."])
        self.assertEqual(summary([found("google_updates", updates=[{}, {}])]), ["2 Google updates overlap these dates. That's timing and doesn't show a cause."])
        self.assertEqual(summary([found("step", day="2026-11-10", p=.001, alpha=.05, events=["google core update"])]),
                         ["The clearest step is on 10 November 2026, within 3 days of: google core update. That's timing and doesn't show a cause."])

    def test_each_update_says_what_it_was_measured_against(self):
        window = lambda name, change, first="2026-10-27", last="2026-11-09": found("update_window", update=name, clicks_change_per_day=change, comparison=[first, last])
        self.assertEqual(summary([window("core update A", -6.0)]), ["core update A: -6.0 clicks a day against 2026-10-27 to 2026-11-09."])
        said = summary([window("spam update B [the days before overlap core 2026-11-10]", 0.0, "2026-03-22", "2026-03-23"), window("core C [overlaps spam: the two cannot be separated]", 1.0)])
        alone = summary([window("core C [overlaps spam: the two cannot be separated]", 1.0)])
        self.assertEqual(alone[1:], ["It overlaps another update, so what each one did can't be told apart."])
        self.assertEqual(said[0], "spam update B: 0.0 clicks a day against 2026-03-22 to 2026-03-23.")
        self.assertEqual([part in " ".join(said[2:]) for part in ("can't be told apart", "isn't a clean one", "weekdays don't match")], [True] * 3)
        many = summary([window(f"update {n}", float(n)) for n in range(1, 8)])
        self.assertEqual((many[0].split(":")[0], len(many), many[-1]), ("update 3", 6, "2 more updates with a smaller change are in the findings."))

    def test_what_could_not_be_measured_is_counted_once(self):
        failed = lambda what, why="no days before it": found("not_measured", what=what, why=why)
        self.assertEqual(summary([failed("core C"), failed("core C")]), ["1 comparison couldn't be made. The findings say why."])
        none = "no Google update in the config overlaps this range"
        self.assertEqual(summary([failed("update_windows", none), failed("update_drivers", none)]), ["No Google update in the config overlaps these dates."])

    def test_a_step_that_could_be_chance_is_left_out(self):
        tested = found("clicks_test", clicks_per_day_prev=20.0, clicks_per_day_now=9.0, beyond_normal_variation=True, alpha=.05)
        for p, said in ((.2, 2), (None, 2), (.01, 3)):
            self.assertEqual(len(summary([tested, found("step", day="2026-11-10", p=p, events=[])])), said, p)

    def test_one_month_says_no_more_than_the_headline(self):
        month = lambda change: {"month": "x", "clicks_change_pct": change}
        self.assertEqual(summary([found("by_month", months=[month(-3.0)])]), [])
        self.assertEqual(summary([found("by_month", months=[month(-3.0), month(2.0), month(None)])]), ["Clicks were down on last year in 1 of 2 months."])

    def test_the_small_print_of_each_sentence(self):
        window = lambda name, change, first="2026-10-27", last="2026-11-09": found("update_window", update=name, clicks_change_per_day=change, comparison=[first, last])
        self.assertEqual(len(summary([window("A", 1.0, "2026-10-27", "2026-11-02")])), 1)            # seven days hold every weekday
        self.assertIn("weekdays don't match", summary([window("A", 1.0, "2026-10-28", "2026-11-02")])[1])
        falls = summary([window(f"update {n}", float(n)) for n in range(1, 6)] + [window("the fall", -90.0)])
        self.assertIn("the fall: -90.0 clicks a day", " ".join(falls))
        self.assertEqual(summary([found("routes", clicks_change_per_day=-9.0, from_impressions=-8.0, from_click_rate=-1.0)]), ["Impressions account for -8.0 clicks a day and click rate for -1.0."])
        self.assertEqual(summary([found("by_month", months=[{"clicks_change_pct": pct} for pct in (0.0, -1.0, 2.0)])]), ["Clicks were down on last year in 1 of 3 months."])
        self.assertIn("can't be compared", summary([found("cross_check", ok=False, gap_pct=None, site_clicks_per_day=None, page_clicks_per_day=3.0)])[0])
        tested = found("clicks_test", clicks_per_day_prev=10.0, clicks_per_day_now=9.0, beyond_normal_variation=True, alpha=.05)
        self.assertIn("went the other way", summary([tested, found("routes", clicks_change_per_day=2.0, from_impressions=0.0, from_click_rate=2.0)])[2])
        both = found("page_to_work_on", page="A", extra_clicks_a_month=9, found=[{"what": "fading"}, {"what": "competing"}])
        self.assertEqual(summary([both]), ["A: could be about 9 more clicks a month. It has been losing clicks for months. It takes turns with another of your pages."])

    def test_an_older_findings_file_still_works(self):
        self.assertEqual(summary([found("cross_check"), found("stopped", too_few_days=False)]), ["So there's no clear change to explain yet."])
        self.assertEqual(summary([found("without_outlier_days", clicks_change_pct=-3.0, days=["2026-10-20"])]), ["Without the odd day (20 October 2026) the change is -3.0%."])

    def test_a_change_too_small_to_write_is_no_change(self):
        self.assertEqual(summary([found("headline", clicks_per_day_prev=0, clicks_per_day_now=.00001, clicks_change_pct=None)]), ["Clicks stayed at 0.0 a day."])

    def test_too_little_data_is_said(self):
        self.assertEqual(summary([found("no_test")]), ["There isn't enough data in these dates to test the change."])

    def test_unknown_or_empty_findings_say_nothing(self):
        self.assertEqual(summary([]), [])
        self.assertEqual(summary([found("something_new", x=1), found("by_month", months=[]), found("by_segment", rows=[])]), [])


class Everywhere(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.folder = pathlib.Path(cls.tmp.name)
        go = lambda *command: subprocess.run([sys.executable, "-m", *command], cwd=ROOT, check=True, capture_output=True, text=True).stdout
        cls.go = staticmethod(go)
        go("toolkit.demo", str(cls.folder))
        cls.args = ("--start", "2026-11-03", "--end", "2026-11-30", "--config", str(cls.folder / "config.json"), "--out", str(cls.folder / "runs"))
        cls.said = json.loads(go("toolkit.run", "ask", "diagnose", *cls.args, "--json").strip().splitlines()[-1])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_playbook_starts_with_a_summary(self):
        for playbook in ("traffic_change", "update_impact", "yoy_health", "visibility", "diagnose"):
            with self.subTest(playbook=playbook):
                text = self.go("toolkit.run", "ask", playbook, *self.args)
                self.assertLess(text.index("## In short"), text.index("## Findings"))
                short = text[text.index("## In short"):text.index("## Findings")]
                self.assertTrue(1 <= short.count("\n- ") <= 8, short)
                self.assertNotIn("None", short)

    def test_the_report_the_dashboard_the_pack_and_the_json_show_the_same_one(self):
        folder = self.said["saved"]
        self.assertEqual(self.said["summary"][0], "Clicks fell from 25.7 to 10.5 a day.")
        self.assertEqual(json.loads((pathlib.Path(folder) / "findings.json").read_text())["summary"], self.said["summary"])
        from toolkit.charts import esc
        for action in ("render", "dashboard", "pack"):
            path = self.go("toolkit.run", action, folder, "--config", str(self.folder / "config.json")).strip().splitlines()[-1]
            text = pathlib.Path(path).read_text()
            for sentence in self.said["summary"]:
                self.assertIn(sentence if action == "pack" else esc(sentence), text, action)


if __name__ == "__main__":
    unittest.main()
