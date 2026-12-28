"""The figures saved with each finding are the ones in its sentence, and playbooks only say what the data can show."""
import contextlib
import io
import json
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "site")]
import showcase  # noqa: E402
from toolkit import run  # noqa: E402
from toolkit.findings import known_p, percent  # noqa: E402

NOT_IN_THE_SENTENCE = {"alpha", "smallest_p", "p", "ctr_change", "from_position_mix", "from_same_position", "from_anonymised", "adjusted_p", "clicks_change_pct_interval", "robust_z",
                       "site_clicks_per_day", "page_clicks_per_day"}
NOVEMBER = ("--start", "2026-11-03", "--end", "2026-11-30")


class Shop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.folder = pathlib.Path(cls.tmp.name)
        cls.config = showcase.main(cls.folder)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def go(self, *command, config=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run.main([*command, "--config", str(config or self.config), "--out", str(self.folder / "runs")])
        return out.getvalue()

    def ask(self, playbook, *more, dates=NOVEMBER):
        said = json.loads(self.go("ask", playbook, *dates, *more, "--json").strip().splitlines()[-1])
        return said, {entry["name"]: entry["figures"] for entry in said["data"]}

    def place(self, value, text):
        """Where a figure is in the sentence, rounded in any of the ways the sentences round. -1 when it isn't there."""
        numbers = [(match.start(), match[0].replace(",", "")) for match in re.finditer(r"[-+]?\d[\d,]*(?:\.\d+)?", text)]
        for at, number in numbers:
            decimals = len(number.partition(".")[2])
            if abs(abs(float(number)) - abs(value)) <= .5 * 10 ** -decimals + 1e-9 and (number[0] != "-" or value <= 0) and (number[0] != "+" or value >= 0):
                return at
        return -1

    def test_every_saved_figure_is_in_its_sentence_and_before_comes_first(self):
        checked = 0
        for playbook, more in (("diagnose", ()), ("diagnose", ("--compare", "yoy")), ("traffic_change", ()), ("update_impact", ()), ("yoy_health", ()), ("visibility", ())):
            said, _names = self.ask(playbook, *more)
            for (text, _source), entry in zip(said["findings"], said["data"]):
                for group in self.groups(entry["figures"]):
                    for name, value in group.items():
                        if isinstance(value, (int, float)) and not isinstance(value, bool) and name not in NOT_IN_THE_SENTENCE:
                            with self.subTest(playbook=playbook, finding=entry["name"], figure=name):
                                self.assertGreaterEqual(self.place(value, text), 0, f"{value} in {text}"); checked += 1
                    for name in group:
                        if name.endswith("_prev") and group[name] != group.get(name[:-5] + "_now") and None not in (group[name], group.get(name[:-5] + "_now")):
                            with self.subTest(playbook=playbook, finding=entry["name"], order=name):
                                self.assertLess(self.place(group[name], text), self.place(group[name[:-5] + "_now"], text), text)
        self.assertGreater(checked, 60)

    def groups(self, figures):
        """The figures of a finding, and those of a list with one row. In longer lists the same number can come twice."""
        flat = {name: value for name, value in figures.items() if not isinstance(value, (list, dict))}
        return [flat] + [value[0] for value in figures.values() if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict)]

    def test_the_two_routes_are_the_right_way_round(self):
        for playbook in ("diagnose", "traffic_change"):
            said, names = self.ask(playbook)
            text = next(text for (text, _s), entry in zip(said["findings"], said["data"]) if entry["name"] == "routes")
            self.assertRegex(text, re.escape(f"{names['routes']['from_impressions']:+.2f}") + r" (comes )?from impressions")

    def test_only_updates_in_one_of_the_two_periods_are_listed(self):
        for compare, first, last in (("yoy", "2025-11-04", "2025-12-01"), ("previous", "2026-10-06", "2026-11-02")):
            _said, names = self.ask("traffic_change", "--compare", compare)
            found = names["google_updates"]["updates"]
            self.assertTrue(found)
            for update in found:
                self.assertTrue(any(update["start"] <= b and (update["end"] or "9999") >= a for a, b in ((first, last), ("2026-11-03", "2026-11-30"))), (compare, update))

    def test_a_period_without_data_is_not_called_zero_pages(self):
        said, names = self.ask("visibility", dates=("--start", "2025-09-20", "--end", "2025-10-10"))
        self.assertNotIn("reach_yoy", names)
        self.assertIn("there is no data", " ".join(text for text, _s in said["findings"]))
        self.assertIn("1 comparison couldn't be made", " ".join(said["summary"]))

    def test_no_update_in_the_dates_says_so(self):
        said, _names = self.ask("update_impact", dates=("--start", "2026-07-01", "--end", "2026-07-28"))
        self.assertEqual(said["summary"], ["No Google update in the config overlaps these dates."])

    def test_an_empty_setting_is_the_same_as_none(self):
        cfg = json.loads(pathlib.Path(self.config).read_text())
        path = self.folder / "empty.json"
        path.write_text(json.dumps(dict(cfg, exclude_days=None, default_search_type=None)))
        self.assertEqual(self.go("run", "overview", *NOVEMBER, "--json", config=path).split('"saved"')[0], self.go("run", "overview", *NOVEMBER, "--json").split('"saved"')[0])


class Words(unittest.TestCase):
    def test_there_is_no_percentage_from_zero(self):
        self.assertEqual((percent(None), percent(-3.5), percent(0.0)), ("no percentage, because it was zero before", "-3.5%", "0.0%"))

    def test_a_p_value_that_cannot_be_worked_out_is_none(self):
        self.assertEqual((known_p(float("nan")), known_p(None), known_p(.04)), (None, None, .04))


if __name__ == "__main__":
    unittest.main()
