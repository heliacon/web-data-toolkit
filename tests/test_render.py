"""The HTML report: every chart type renders from real run folders on the synthetic history, with the labels that
carry its meaning without colour (signed values, off-scale markers, captions)."""
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from test_playbooks import make_history  # noqa: E402
from test_toolkit import CFG  # noqa: E402
from toolkit.files import read_csv  # noqa: E402


class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        make_history(str(t / "h.db")); cfg = str(t / "config.json")
        pathlib.Path(cfg).write_text(json.dumps(dict(CFG, sqlite_db=str(t / "h.db"))))
        go = lambda *a: subprocess.run([sys.executable, "-m", "toolkit.run", *a, "--config", cfg, "--json"], cwd=ROOT,
                                       capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
        folder = json.loads(go("ask", "diagnose", "--start", "2026-11-10", "--end", "2026-11-30", "--out", str(t / "runs")))["saved"]
        for r in ("update_drivers", "page_lifecycle", "countries"):
            go("run", r, "--start", "2026-10-01", "--end", "2026-11-30", "--out", folder)
        out = subprocess.run([sys.executable, "-m", "toolkit.run", "render", folder], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.folder = pathlib.Path(folder)
        cls.page = pathlib.Path(out.stdout.strip().splitlines()[-1]).read_text()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_chart_type_is_drawn(self):
        for label in ("Waterfall of clicks per day by segment", "Clicks per day: current period and comparison period by day",
                      "Every day of each period on one clicks axis",
                      "Change in percentage points of CTR by part",
                      "Daily clicks, depth1", "change before against change inside", "class=tiles"):
            self.assertIn(label, self.page)

    def test_falls_are_signed_with_a_real_minus(self):
        self.assertIn(">−20.3<", self.page)                        # depth1 -20.29 clicks/day in the waterfall
        self.assertIn(">−10.273<", self.page)                       # CTR at the same position, in percentage points

    def test_an_outlier_day_is_marked_off_the_scale_not_squashing_the_others(self):
        self.assertIn("▸ 315", self.page)                          # the 2026-10-20 spike (300 + 15)

    def test_tables_scroll_by_keyboard_inside_a_main_landmark(self):
        # BUG-1226: accesslint found scroll regions keyboard users could not reach and no main landmark
        from toolkit.render import table
        html = table([{"a": 1, "b": 2}], label="Table: x")
        self.assertIn("tabindex=0", html); self.assertIn("role=region", html); self.assertIn("aria-label='Table: x'", html)
        self.assertIn("<main>", self.page); self.assertIn("</main>", self.page)
        self.assertIn(":focus-visible", self.page)

    def test_charts_and_long_words_fit_a_phone_width(self):
        # BUG-1230: fixed-width charts and unwrapped URLs made the page scroll sideways at 420px
        self.assertIn("svg{max-width:100%;height:auto;}", re.sub(r"\s", "", self.page))
        self.assertIn("overflow-wrap: anywhere", self.page)

    def test_sections_are_titled_by_their_question(self):
        self.assertIn("Which page segments drove the change?<span class=rid>contribution</span>", self.page)
        self.assertIn("Is the change bigger than the day-to-day spread?<span class=rid>daily_both</span>", self.page)
        self.assertNotIn("<h2>contribution</h2>", self.page)

    def test_a_report_with_one_period_is_not_called_the_comparison(self):
        from toolkit.render import _period_note
        one = {"windows": [{"current": ["2026-11-02", "2026-11-29"], "comparison": ["2026-11-02", "2026-11-29"]}], "label": ""}
        self.assertEqual(_period_note(one, ("2026-11-02", "2026-11-29"), ("2026-11-02", "2026-11-29")), "")

    def test_one_report_has_its_question_as_the_title(self):
        """BUG-1254: the title was the folder's name, and the headings of numbers were on the left."""
        from toolkit import render
        with tempfile.TemporaryDirectory() as folder:
            run = pathlib.Path(folder) / "20261227-1_forecast"
            for place in (run, pathlib.Path(folder) / "two" / "1_forecast", pathlib.Path(folder) / "two" / "2_topics"):
                place.mkdir(parents=True)
                (place / "manifest.json").write_text(json.dumps({"report": place.name.split("_")[1], "label": "", "notes": []}))
                (place / "result.csv").write_text("from,clicks\n2026-11-30,120\n")
            one = pathlib.Path(render.render(str(run))).read_text()
            self.assertIn("<h1>How many clicks should we expect next?</h1>", one)
            self.assertNotIn("<h2>", one)
            self.assertIn("<th>from</th><th class=n>clicks</th>", one)
            self.assertIn("<th>query</th>", render.table([{"query": "headtorch"}, {"query": "2025"}]))
            two = pathlib.Path(render.render(str(run.parent / "two"))).read_text()
            self.assertIn("<h1>two</h1>", two)
            self.assertEqual(two.count("<h2>"), 2)

    def test_phone_sizes_come_after_the_normal_ones(self):
        """The later of two equal CSS rules wins, so a phone size above the normal size does nothing."""
        source = re.sub(r"\s", "", (ROOT / "toolkit/web/dashboard.css").read_text())
        self.assertLess(source.index(".tile.v{font-size:clamp("), source.index(".tile.v{font-size:28px"))

    def test_another_period_says_so_in_its_title(self):
        from toolkit.render import _period_note
        last_year = {"windows": [{"current": ["2025-11-11", "2025-12-01"]}], "label": ""}
        self.assertEqual(_period_note(last_year, ("2026-11-10", "2026-11-30")), "Last year, for comparison (2025-11-11 to 2025-12-01): ")
        self.assertEqual(_period_note({"windows": [{"current": ["2026-11-10", "2026-11-30"]}], "label": "x; excluded days 2026-11-12"},
                                      ("2026-11-10", "2026-11-30")), "without the outlier days: ")
        self.assertEqual(_period_note({"windows": [{"current": ["2026-11-10", "2026-11-30"]}], "label": ""}, ("2026-11-10", "2026-11-30")), "")
        self.assertEqual(_period_note({"windows": [{"current": ["2026-10-20", "2026-11-09"]}], "label": ""}, ("2026-11-10", "2026-11-30"),
                                      ("2026-10-20", "2026-11-09")), "The comparison period (2026-10-20 to 2026-11-09): ")

    def test_chart_data_beside_each_chart(self):
        daily = next(path for path in self.folder.iterdir() if path.name.endswith("_daily_both"))
        rows = read_csv(daily / "chart.csv")
        self.assertEqual({row["period"] for row in rows}, {"current", "comparison"})
        self.assertEqual(rows[0]["day_number"], "1")
        spec = json.loads((daily / "chart.vl.json").read_text())
        self.assertEqual(spec["data"]["url"], "chart.csv")
        self.assertEqual(spec["encoding"]["x"]["field"], "day_number")
        contribution = next(path for path in self.folder.iterdir() if path.name.endswith("_contribution"))
        changes = read_csv(contribution / "chart.csv")
        self.assertEqual(sorted(row["name"] for row in changes), ["depth1", "depth2"])
        self.assertIn("Chart data:", self.page)

    def test_movers_get_a_dot_for_before_and_for_now(self):
        from toolkit.charts import before_after
        rows = [dict(level="page", key=f"https://example.com/p{n}", clicks_per_day_prev=10, clicks_per_day_now=10 + change,
                     clicks_change_per_day=change) for n, change in enumerate((5, -4, 3, -2))]
        svg = before_after(rows)
        self.assertIn("Clicks per day before and now for the top pages", svg)
        self.assertEqual((svg.count("class=rose"), svg.count("class=fell")), (2, 2))
        self.assertIn(">/p0<", svg)                                 # paths, not full URLs
        self.assertLess(svg.index(">+5.0<"), svg.index(">−4.0<")); self.assertLess(svg.index(">−4.0<"), svg.index(">−2.0<"))
        self.assertEqual(before_after(rows[:2]), "")               # two rows: the table says it better

    def test_the_gap_between_two_lines_splits_where_they_cross(self):
        # by hand: now 0, 10 and before 10, 0 cross half way at 5, so each side is a triangle that ends at (0.5, 5)
        import re
        from toolkit.charts import gap
        same = lambda value: value
        paths = dict(re.findall(r"<path class=(\w+) d='([^']*)'", gap([0, 10], [10, 0], same, same)))
        self.assertEqual(paths["worse"], "M0.0,0.0 L0.5,5.0 L0.5,5.0 L0.0,10.0 Z")
        self.assertEqual(paths["better"], "M0.5,5.0 L1.0,10.0 L1.0,0.0 L0.5,5.0 Z")
        flipped = dict(re.findall(r"<path class=(\w+) d='([^']*)'", gap([0, 10], [10, 0], same, same, lower_better=True)))
        self.assertEqual((flipped["worse"], flipped["better"]), (paths["better"], paths["worse"]))
        self.assertEqual(gap([5, 5], [5, 5], same, same), "")
        self.assertEqual(gap([1, None, 1], [2, 2, 2], same, same), "")          # one day each side of a missing day is not an area

    def test_reach_months_and_seasons_have_charts(self):
        from toolkit.charts import chart_for
        svg, _ = chart_for("reach", [dict(segment=s, pages_prev=p, pages_now=n, queries_prev=5, queries_now=5) for s, p, n in (("guides", 8, 6), ("shop", 4, 4))])
        self.assertIn("8 → 6", svg); self.assertEqual(svg.count("fill='var(--down)'"), 1)
        svg, _ = chart_for("yoy_monthly", [dict(window=f"2026-0{m}", clicks_per_day_prev=100, clicks_per_day_now=n) for m, n in ((1, 110), (2, 100), (3, 75))])
        for label in ("+10%", "+0%", "−25%", "Jan 26", ">Feb<"):
            self.assertIn(label, svg)
        week = lambda name, year, n, index, days=7, month=9: dict(window=name, week=n, week_start=f"{year}-{month:02}-{n * 7:02}", days=days, index_to_first_full_week=index)
        rows = [week("this year", 2026, n, 100 - n) for n in (1, 2, 3)] + [week("this year", 2026, 4, 5, days=2)]
        rows += [week("year -1", 2025, n, 100) for n in (1, 2, 3)] + [week("year -2", 2024, n, 100, month=11) for n in (1, 2, 3)]
        svg, _ = chart_for("seasonality", rows)
        self.assertEqual(svg.count("<polyline"), 2)                 # year -2 starts in November, so its weeks are other weeks
        self.assertNotIn(": 5'", svg)                               # a week with two days of data is left out
        self.assertEqual(chart_for("seasonality", rows[:4])[0], "")

    def test_a_stylesheet_has_to_ask_for_the_chart_colours(self):
        from toolkit.colours import fill
        with self.assertRaisesRegex(ValueError, "no /\\*chart colours dark"):
            fill(":root { /*chart colours light*/ }")

    def test_a_page_is_one_file(self):
        """The style and the scripts are inside the page, so it opens from a folder or an email with nothing beside it."""
        from toolkit import dashboard, render
        for page in (dashboard, render):
            self.assertIn("querySelectorAll(\"[data-tip]\")", page.JS)
            self.assertNotRegex(page.CSS + page.JS, r"@import|url\(|import |</")

    def test_every_chart_colour_comes_from_one_place(self):
        import pathlib, re
        from toolkit import colours, dashboard, render
        root = pathlib.Path(__file__).resolve().parent.parent
        self.assertEqual(set(colours.LIGHT), set(colours.DARK))
        for css in (dashboard.CSS, render.CSS):
            self.assertIn(colours.css(colours.LIGHT), css); self.assertIn(colours.css(colours.DARK), css)
        used = set(re.findall(r"var\(--([\w]+)\)", "".join(p.read_text() for p in [*(root / "toolkit").glob("*.py"), root / "site/figures.py"])))
        self.assertIn("neutral", used)               # the drawing code is in what was read
        self.assertEqual(used - set(colours.LIGHT) - {"ink", "ink2", "surface", "panel", "page", "bg", "border", "ring"}, set())
        skill = (root / "skills/search-charts/SKILL.md").read_text()
        for colour in ("#141413", "#ffd21f", "#f0efec", "#8f8d86"):
            self.assertIn(colour, skill)

    def test_yellow_marks_have_an_outline_and_enough_contrast(self):
        from toolkit.colours import LIGHT, DARK
        def light(c):
            parts = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            r, g, b = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in parts)
            return .2126 * r + .7152 * g + .0722 * b
        ratio = lambda a, b: (max(light(a), light(b)) + .05) / (min(light(a), light(b)) + .05)
        for colours, page in ((LIGHT, "#ffffff"), (DARK, "#1f1f1e")):
            for name in ("up", "edge", "neutral", "prev", "now"):
                self.assertGreaterEqual(ratio(colours[name], page), 3, name)

    def test_a_missing_day_does_not_shift_the_comparison(self):
        # BUG-1236: days are paired by date, so a missing comparison day leaves a gap instead of shifting the rest
        from toolkit.charts import daily
        from toolkit.render import chart_data
        import datetime as dt
        day = lambda base, n: (dt.date.fromisoformat(base) + dt.timedelta(days=n)).isoformat()
        rows = [dict(period="now", day=day("2026-11-03", n), clicks=10 + n, impressions=100, position_sum=0) for n in range(28)]
        rows += [dict(period="prev", day=day("2026-10-06", n), clicks=50 + n, impressions=100, position_sum=0) for n in range(28) if n != 2]
        window = {"current": ["2026-11-03", "2026-11-30"], "comparison": ["2026-10-06", "2026-11-02"]}
        page = daily(rows, (), window)
        self.assertIn("2026-11-06   13\\n2026-10-09   53", page)          # day 4 of each period, both by date
        with tempfile.TemporaryDirectory() as t:
            chart_data(t, "daily_both", rows, window)
            data = read_csv(pathlib.Path(t) / "chart.csv")
        third = [row for row in data if row["day_number"] == "3"]
        self.assertEqual({row["date"]: row["clicks"] for row in third}, {"2026-10-08": "", "2026-11-05": "12.0"})

    def test_the_headline_window_does_not_depend_on_hash_order(self):
        # BUG-1236: a tie between two windows picks the latest, whatever the process's hash seed
        import os
        with tempfile.TemporaryDirectory() as t:
            for n, window in enumerate((["2026-11-03", "2026-11-30"], ["2026-11-03", "2026-11-30"], ["2025-11-04", "2025-12-01"], ["2025-11-04", "2025-12-01"])):
                run = pathlib.Path(t) / f"r{n}_reach"
                run.mkdir()
                (run / "manifest.json").write_text(json.dumps({"report": "reach", "label": "reach", "windows": [{"current": window}]}))
            titles = set()
            for seed in ("1", "2", "3", "4"):
                subprocess.run([sys.executable, "-m", "toolkit.run", "render", t], cwd=ROOT, check=True, capture_output=True,
                               env={**os.environ, "PYTHONHASHSEED": seed})
                titles.add((pathlib.Path(t) / "report.html").read_text().count("Last year, for comparison (2025-11-04 to 2025-12-01)"))
            self.assertEqual(titles, {2})

    def test_two_rows_get_a_table_not_a_chart(self):
        self.assertNotIn("Change in clicks/day by device", self.page)   # the fixture has two devices
        self.assertIn("DESKTOP", self.page)

    def test_key_columns_do_not_wrap(self):
        self.assertIn("td:first-child{white-space:nowrap;}", re.sub(r"\s", "", self.page))

    def test_no_external_requests(self):
        self.assertNotRegex(self.page, r"(src|href)=['\"]?https?://")


class Dashboard(unittest.TestCase):
    def test_the_dashboard_shows_the_latest_data_or_a_chosen_period(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
            cfg = str(t / "demo" / "config.json")
            run = lambda *a: subprocess.run([sys.executable, "-m", "toolkit.run", "dashboard", *a, "--config", cfg, "--out", str(t / "runs")],
                                            cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
            latest = pathlib.Path(run()).read_text()
            self.assertIn("2026-11-03 to 2026-11-30", latest)            # the demo ends 2026-11-30: the latest 28 days
            page = pathlib.Path(run("--start", "2026-11-10", "--end", "2026-11-30")).read_text()
            for title in ("Clicks per day", "Impressions per day", "CTR", "Average position", "What drove the change",
                          "What moved CTR", "Top queries", "Pages that gained and lost most", "Queries that gained and lost most", "Top pages"):
                self.assertIn(title, page)
            self.assertIn("google core update: 2026-11-10 to 2026-11-24", page)   # an update band and its marker
            self.assertIn("class=outlier", page)                               # the 315-click day sits outside the scale
            self.assertIn("beyond normal variation", page)                     # the clicks change is tested
            self.assertNotRegex(page, r"(src|href)=['\"]?https?://")


class DashboardServer(unittest.TestCase):
    def test_serve_answers_only_this_machine_and_refreshes_only_from_its_own_page(self):
        import http.client, re
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
            server = subprocess.Popen([sys.executable, "-m", "toolkit.run", "dashboard", "--serve", "--port", "0",
                                       "--config", str(t / "demo" / "config.json"), "--out", str(t / "runs")],
                                      cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            try:
                port = int(re.search(r"http://127\.0\.0\.1:(\d+)/", server.stdout.readline()).group(1))

                def request(method, path, headers=None, body=None):
                    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
                    connection.request(method, path, body=body, headers=headers or {})
                    response = connection.getresponse()
                    return response.status, dict(response.getheaders()), response.read().decode()
                status, headers, page = request("GET", "/")
                self.assertEqual(status, 200)
                self.assertIn("2026-11-03 to 2026-11-30", page)                  # the latest 28 days of the demo
                self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
                self.assertIn("action='/refresh'", page)
                own = {"Origin": f"http://127.0.0.1:{port}", "Sec-Fetch-Site": "same-origin"}
                self.assertEqual(request("POST", "/refresh", own)[0], 410)            # not from a page of this session
                session = re.search(r"name=session value=(\w+)", page).group(1)
                self.assertEqual(request("POST", "/refresh", own, f"from=0&session={session}")[0], 303)
                for _ in range(3):
                    request("GET", "/")
                self.assertIn("frame-ancestors", request("HEAD", "/")[1].get("Content-Security-Policy", ""))   # 501 with headers
                self.assertEqual(len(list((t / "runs" / "dashboard_live").glob("*/*"))), 1)   # earlier builds removed
                # DNS rebinding: a request addressed to another name is refused, and so is another site's refresh.
                self.assertEqual(request("GET", "/", {"Host": f"evil.example:{port}"})[0], 421)
                self.assertEqual(request("POST", "/refresh", {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})[0], 403)
                self.assertEqual(request("POST", "/refresh", {"Sec-Fetch-Site": "cross-site"})[0], 403)
                self.assertEqual(request("GET", "/?refresh=1")[0], 200)
                self.assertEqual(request("GET", "/anything")[0], 404)
            finally:
                server.terminate()
                server.wait(timeout=30)
                server.stdout.close()

    def test_a_failed_build_is_shown_on_the_page(self):
        import threading, urllib.request
        from toolkit.serve import serve
        started = threading.Event()
        holder = {}

        def ready(server):
            holder["server"] = server
            started.set()

        def broken(view, token):
            raise RuntimeError("database is locked")
        thread = threading.Thread(target=serve, args=(broken,), kwargs=dict(port=0, max_age_minutes=0, ready=ready), daemon=True)
        thread.start()
        started.wait(10)
        try:
            page = urllib.request.urlopen(f"http://127.0.0.1:{holder['server'].server_address[1]}/", timeout=30).read().decode()
            self.assertIn("The latest rebuild failed: database is locked", page)
        finally:
            holder["server"].shutdown()


class DashboardEdges(unittest.TestCase):
    def test_one_day_and_half_given_dates(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
            base = [sys.executable, "-m", "toolkit.run", "dashboard", "--config", str(t / "demo" / "config.json"), "--out", str(t / "runs")]
            one_day = subprocess.run(base + ["--start", "2026-11-30", "--end", "2026-11-30"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(one_day.returncode, 0, one_day.stderr)
            half = subprocess.run(base + ["--start", "2026-11-03"], cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(half.returncode, 0)
            self.assertIn("both --start and --end", half.stderr)

    def test_losses_are_kept_when_the_site_grows(self):
        from toolkit import reports
        raw = [dict(level="page", key=f"/up{n}", period=period, clicks=(100 if period == "now" else 0) * 7, impressions=1000,
                    position_sum=0) for n in range(30) for period in ("now", "prev")]
        raw += [dict(level="page", key=f"/down{n}", period=period, clicks=(0 if period == "now" else 50) * 7, impressions=1000,
                     position_sum=0) for n in range(5) for period in ("now", "prev")]
        ndays = {reports.URL: {"now": 7, "prev": 7}}
        import datetime as dt
        week = lambda day: (dt.date(2026, 11, day), dt.date(2026, 11, day + 6))
        rows, _ = reports.derive_movers(raw, {}, week(8), week(1), [], ndays)
        movers = [row for row in rows if row["level"] == "page"]
        self.assertEqual(sum(row["clicks_change_per_day"] < 0 for row in movers), 5)
        self.assertEqual(sum(row["clicks_change_per_day"] > 0 for row in movers), 25)


class FindingsTitles(unittest.TestCase):
    def test_titles_give_the_comparison_dates(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
            out = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "traffic_change", "--start", "2026-11-03", "--end", "2026-11-30",
                                  "--config", str(t / "demo" / "config.json"), "--out", str(t / "runs")],
                                 cwd=ROOT, capture_output=True, text=True, check=True).stdout
            self.assertIn("against the previous period 2026-10-06..2026-11-02", out)


class ChartLabels(unittest.TestCase):
    def test_a_page_group_that_lost_clicks_is_not_called_growing(self):
        from toolkit.charts import chart_for
        svg, _ = chart_for("page_lifecycle", [{"segment": "guides", "state": "growing", "clicks_change_per_day": "-93.21"},
                                              {"segment": "shop", "state": "new", "clicks_change_per_day": "4"},
                                              {"segment": "help", "state": "flat", "clicks_change_per_day": "1"}])
        self.assertIn("guides / more impressions", svg); self.assertIn("shop / new", svg); self.assertNotIn("growing", svg)

    def test_the_last_week_label_fits_the_chart(self):
        import re
        from toolkit.charts import trend
        svg = trend([{"week_start": f"2026-11-{d:02}", "clicks_per_day": "10"} for d in (2, 9, 16, 23)])
        last = max(float(x) for x in re.findall(r"<text x=([\d.]+) y=\S+ text-anchor=middle>", svg))
        self.assertLessEqual(last + 20, 900)                         # a 5-character label at 13px is under 40 wide


class SevenDayLines(unittest.TestCase):
    """By hand: six days of 10 clicks on 100 impressions at position 4, then one day of 300 clicks on 600 at position 1."""
    ROWS = [{"period": period, "day": f"2026-{month}-0{day}", "clicks": 300 if burst else 10, "impressions": 600 if burst else 100,
             "position_sum": 0 if burst else 300}
            for period, month in (("now", "11"), ("prev", "10")) for day in range(1, 8) for burst in [day == 7 and period == "prev"]]

    def chart(self):
        from toolkit.measures import daily_series
        return daily_series(self.ROWS, None)

    def test_a_ratio_is_averaged_from_its_sums(self):
        # BUG-1243: the line drew the mean of the daily figures
        average = self.chart()[0]["prev"]["average"]
        self.assertAlmostEqual(average["ctr"][-1], 30.0)             # 360 / 1,200. The mean of the daily CTRs is 15.7
        self.assertAlmostEqual(average["position"][-1], 2.5)         # 1,800 / 1,200 + 1. The mean of the days is 3.57
        self.assertAlmostEqual(average["clicks"][-1], 360 / 7)

    def test_the_scale_holds_every_average(self):
        import re
        from toolkit.charts import time_chart
        chart, days = self.chart()
        for key, value in (("clicks", 360 / 7), ("ctr", 30.0)):
            svg = time_chart(key, key, days["now"], days["prev"], chart, [])
            top = max(float(t.replace(",", "")) for t in re.findall(r"text-anchor=end>([\d.,]+)%?<", svg))
            self.assertGreaterEqual(top, value, key)

    def test_a_tiny_p_value_is_a_bound(self):
        from toolkit.stats import p_text
        self.assertEqual((p_text(0.0004), p_text(0.001), p_text(0.05)), ("p<0.001", "p=0.001", "p=0.050"))
