"""The tools on the website that read a Search Console export in the browser. Their sums run here in Node and are compared with the toolkit's own."""
import base64
import datetime as dt
import io
import json
import math
import pathlib
import random
import re
import shutil
import subprocess
import unittest
import zipfile

from toolkit import insights, stats

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
NODE = shutil.which("node")
RUN = """
const M = require(process.argv[1]);
let text = ""; process.stdin.on("data", (part) => { text += part; }).on("end", async () => {
  const given = JSON.parse(text), read = (file) => M.readTable(M.parseCsv(file));
  try { console.log(JSON.stringify({ out: await new Function("M", "given", "read", `return (async () => (${process.argv[2]}))()`)(M, given, read) })); }
  catch (error) { console.log(JSON.stringify({ error: error.message })); }
});"""


def ask(code, given=None):
    done = subprocess.run([NODE, "-e", RUN, str(SITE / "measure.js"), code], input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


def days(count, value, start="2024-01-01"):
    first = dt.date.fromisoformat(start)
    return "date,clicks,impressions,position\n" + "".join(f"{first + dt.timedelta(n)},{value(n)},1000,3\n" for n in range(count))


@unittest.skipUnless(NODE, "Node isn't installed")
class Sums(unittest.TestCase):
    def out(self, code, given=None):
        got = ask(code, given)
        self.assertNotIn("error", got)
        return got["out"]

    def refused(self, words, code, given=None):
        self.assertIn(words, ask(code, given).get("error", "it wasn't refused"))

    # ---- files

    def test_numbers_as_different_countries_write_them(self):
        texts = ["1,234", "1.234,5", "12.5%", "12,5%", "1 234", "0.1", "-", "", "abc", "1,234,567"]
        self.assertEqual(self.out("given.map(M.number)", texts), [1234, 1234.5, .125, .125, 1234, .1, None, None, None, 1234567])

    def test_quotes_semicolons_and_line_breaks_in_a_file(self):
        self.assertEqual(self.out("M.parseCsv(given)", '\ufeffa;b\r\n"x;""y""\nz";2\r\n\r\n'), [["a", "b"], ['x;"y"\nz', "2"]])

    def test_an_export_in_another_language(self):
        got = self.out("read(given)", "Häufigste Suchanfragen;Klicks;Impressionen;CTR;Position\nzelt;10;1.000;1%;3,2\n")
        self.assertEqual((got["parts"], got["rows"]), (["query"], [{"query": "zelt", "clicks": 10, "impressions": 1000, "position": 3.2}]))

    def test_an_export_that_compares_two_periods(self):
        head = "Top queries," + ",".join(f"{when} 28 days {name}" for name in ("Clicks", "Impressions", "CTR", "Position") for when in ("Last", "Previous"))
        row = self.out("read(given).rows[0]", head + "\ntent,1,2,30,40,3%,5%,5,6\n")
        self.assertEqual((row["clicks"], row["impressions"], row["position"]), (1, 30, 5))
        self.assertEqual(row["before"], {"clicks": 2, "impressions": 40, "position": 6})

    def test_other_files_are_refused(self):
        self.refused("isn't a Search Console export", "read(given)", "name,price\nchair,3\n")
        self.refused("no rows", "read(given)", "Top queries,Clicks,Impressions,CTR,Position\n")

    def test_rows_that_cannot_be_right_are_left_out_and_counted(self):
        got = self.out("read(given)", "query,clicks,impressions\na,5,10\nb,11,10\nc,-,10\n")
        self.assertEqual((len(got["rows"]), got["skipped"]), (1, 2))

    def test_a_file_that_stops_at_a_round_number_is_cut_off(self):
        for count, cut in ((1000, True), (999, False), (1500, False), (3, False)):
            self.assertEqual(self.out("read(given).cut", "query,clicks,impressions\n" + "".join(f"q{n},1,2\n" for n in range(count))), cut, count)
        self.assertIsNone(self.out("read(given).rows[0].position", "query,clicks,impressions,position\na,0,0,0\n"))

    def test_the_zip_from_search_console(self):
        for packing in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED):
            packed = io.BytesIO()
            with zipfile.ZipFile(packed, "w", packing) as made:
                made.writestr("Queries.csv", "Top queries,Clicks\ncafé,1\n"); made.writestr("notes.txt", "x")
            code = "M.unzip(Uint8Array.from(Buffer.from(given, 'base64')).buffer)"
            self.assertEqual(self.out(code, base64.b64encode(packed.getvalue()).decode()), {"Queries.csv": "Top queries,Clicks\ncafé,1\n"})
        self.refused("can't be read", "M.unzip(new ArrayBuffer(40))")

    def test_a_download_cannot_run_as_a_formula(self):
        self.assertIn("\"'=1+1\"", self.out("M.toCsv(['a'], [['=1+1']])"))
        self.assertIn('"-3"', self.out("M.toCsv(['a'], [[-3]])"))

    # ---- the same answers as the toolkit

    def rows(self, seed, count=300, most=5000, spread=(.1, .7, 1, 1, 1.3)):
        rng, out = random.Random(seed), []
        for n in range(count):
            position, impressions = round(rng.uniform(1, 24), 2), rng.randrange(5, most)
            clicks = min(impressions, round(impressions * .35 / position ** 1.1 * rng.choice(spread)))
            out.append({"query": f"q{n}", "url": f"https://www.example.com/{n}", "clicks": clicks, "impressions": impressions, "position": position, "position_sum": (position - 1) * impressions})
        return out

    def test_the_curve_and_the_lists_match_the_toolkit(self):
        listed = 0
        # Many alike, very different, small and few searches, because each has its own rule for what stands out.
        for seed, how in enumerate(({}, {}, {"spread": (.8, 1, 1, 1, .72)}, {"spread": (.2, .5, 1, 2, 3)}, {"most": 300}, {"most": 60, "count": 900}, {"count": 14, "spread": (.3, 1, 1)}, {"count": 12, "spread": (.6, 1)}, {"spread": (.95, 1, 1.05)}, {"most": 900, "spread": (.55, .9, 1)})):
            rows = self.rows(seed, **how)
            raw = [row for row in rows if row["impressions"] >= insights.LEAST_QUERY_IMPRESSIONS]
            got = self.out("({curve: M.curve(given), low: M.lowRate(given)})", rows)
            curve = insights.derive_ctr_curve(raw, {}, None, None, None, {})[0]
            self.assertEqual([(row["position"], row["searches"], row["clicks"], round(row["ctr"], 4), round(row["curve"], 4)) for row in got["curve"]],
                             [(row["position"], row["queries"], row["clicks"], row["ctr"], row["curve_ctr"]) for row in curve])
            gap = [row for row in insights.derive_ctr_gap(raw, {}, None, None, None, {}, top=1000)[0] if row["level"] == "query"]
            listed += len(gap)
            mine, theirs = {row["query"]: row["extra"] for row in got["low"]}, {row["key"]: row["missing_clicks"] for row in gap}
            self.assertEqual(set(mine), set(theirs))
            for query in mine:
                self.assertAlmostEqual(mine[query], theirs[query], delta=.051)
            try:
                near = insights.derive_near_page_one(raw, {}, None, None, None, {}, top=1000)[0]
            except ValueError:
                self.refused("can't be told", "M.striking(given)", rows)
                continue
            mine, theirs = {row["query"]: row["extra"] for row in self.out("M.striking(given)", rows)["rows"]}, {row["query"]: row["extra_clicks"] for row in near}
            self.assertTrue(all(extra > 0 for extra in mine.values()))
            self.assertEqual({query for query in mine if mine[query] >= .05}, {query for query in theirs if theirs[query] >= .05})
            for query in set(mine) & set(theirs):
                self.assertAlmostEqual(mine[query], theirs[query], delta=.051)
        self.assertGreater(listed, 30)

    def test_the_test_of_days_matches_the_toolkit(self):
        rng, first = random.Random(3), dt.date(2026, 9, 7)
        for lift, length in ((0, 28), (6, 28), (25, 28), (8, 21)):
            series = [(str(first + dt.timedelta(n)), 100 + 20 * (n % 7 > 4) + rng.gauss(0, 10) + (lift if n >= length else 0)) for n in range(2 * length)]
            before, now = series[:length], series[length:]
            got = self.out("M.significance(given[0], given[1])", [[{"date": d, "clicks": v} for d, v in part] for part in (now, before)])
            mine = stats.permutation_test([v for _d, v in now], [v for _d, v in before], [d for d, _v in now], [d for d, _v in before], n=5000)
            self.assertAlmostEqual(got["change"], mine["diff"], places=6)
            self.assertAlmostEqual(got["p"], mine["p"], delta=4 * math.sqrt(2 * max(mine["p"] * (1 - mine["p"]), 1e-4) / 5000))

    # ---- known answers

    def test_a_search_with_no_clicks_is_unusual_only_when_clicks_were_due(self):
        rows = [{"query": f"q{n}", "clicks": 50, "impressions": 1000, "position": 4} for n in range(5)]
        rows += [{"query": "due", "clicks": 0, "impressions": 200, "position": 4}, {"query": "small", "clicks": 0, "impressions": 20, "position": 4}, {"query": "far", "clicks": 0, "impressions": 900, "position": 60}]
        got = {row["query"]: (row["expected"], row["odd"]) for row in self.out("M.noClicks(given)", rows)}
        self.assertAlmostEqual(got["due"][0], 10, delta=.1); self.assertTrue(got["due"][1]); self.assertFalse(got["small"][1]); self.assertEqual(got["far"], (None, False))
        self.assertEqual([row["query"] for row in self.out("M.shortlist(given)", rows)], ["due"])

    def test_brand_searches_are_left_out_of_the_comparison(self):
        rows = [{"query": "acme", "clicks": 900, "impressions": 1000, "position": 1}, {"query": "tent", "clicks": 100, "impressions": 1000, "position": 1}]
        self.assertEqual(self.out("M.curve(given, M.toRegex('acme'))", rows)[0]["ctr"], .1)
        got = self.out("M.brandShare(given, M.toRegex('acme'))", rows)
        self.assertEqual((got["brand"]["clicks"], got["other"]["clicks"]), (900, 100))

    def test_two_files_are_paired(self):
        now, before = [[{"query": q, "clicks": c, "impressions": 100, "position": 3} for q, c in part] for part in ((("a", 5), ("b", 9)), (("a", 8), ("c", 4)))]
        got = self.out("M.moved(M.pair(given[0], given[1], 'query'))", [now, before])
        self.assertEqual([(row["query"], row["change"]) for row in got["lost"]], [("c", -4), ("a", -3)])
        self.assertEqual([row["query"] for row in got["gained"]], ["b"])
        self.assertEqual(sum(one["change"] for one in got["states"]), got["now"]["clicks"] - got["before"]["clicks"])

    def test_a_regex_for_search_console(self):
        text = self.out("M.writeRegex(given, true)", ["tent", "c++", "Tent"])
        self.assertEqual(text, r"(^|\W)(tent|c\+\+)(\W|$)")
        self.assertTrue(re.search(text, "big tent")); self.assertFalse(re.search(text, "content")); self.assertTrue(self.out("M.toRegex('acme').test('ACME shop')"))
        self.refused("4,096", "M.writeRegex(given, true)", [f"word{n}" for n in range(900)])
        for text in ("(?=a)b", "(?<!a)b", r"(a)\1"):
            self.refused("can't use lookarounds", "M.toRegex(given)", text)
        self.refused("mistake", "M.toRegex(given)", "(a")

    def test_the_groups_add_up(self):
        got = self.out("M.group(given)", [{"query": q, "clicks": 2, "impressions": 10} for q in ("red tent", "blue tent", "tent for two", "rope")])
        self.assertEqual([(one["group"], one["searches"], one["clicks"]) for one in got], [("tent", 3, 6), ("(no shared word)", 1, 2)])

    def test_a_scenario(self):
        got = self.out("M.scenario({impressions: 10000, clicks: 150, low: 0.02, high: 0.04})")
        self.assertEqual((round(got["low"], 6), round(got["high"], 6)), (50, 250))
        self.refused("can't be more than impressions", "M.scenario({impressions: 10, clicks: 15, low: 0, high: 1})")

    def test_the_parts_of_a_drop_add_up(self):
        got = self.out("M.drop(read(given))", days(56, lambda n: 100 if n < 28 else 60 + n % 3))
        self.assertEqual(got["clicks"][0], 100); self.assertEqual(got["fromImpressions"], 0)
        self.assertAlmostEqual(got["fromImpressions"] + got["fromRate"], got["clicks"][1] - got["clicks"][0])
        self.assertEqual(got["verdict"], "more than normal day-to-day variation")
        shown = "date,clicks,impressions\n" + "".join(f"{dt.date(2026, 1, 5) + dt.timedelta(n)},{40 if n < 28 else 15},{1000 if n < 28 else 500}\n" for n in range(56))
        got = self.out("M.drop(read(given))", shown)                               # 500 fewer at 4% is 20 of the 25, and the rate lost the rest
        self.assertEqual((round(got["fromImpressions"], 6), round(got["fromRate"], 6), got["days"], got["start"], got["from"]), (-20, -5, [28, 28], "2026-02-02", "2026-01-05"))
        few = self.out("M.significance(given[0], given[1])", [[{"date": "2026-01-12", "clicks": 90}, {"date": "2026-01-13", "clicks": 90}], [{"date": "2026-01-05", "clicks": 1}, {"date": "2026-01-06", "clicks": 1}]])
        self.assertEqual(few["verdict"], "too few days to tell")
        self.refused("7 days or more", "M.drop(read(given), 3)", days(20, lambda n: 5))
        both = "{ periods: 2, parts: ['date'], rows: given.map(([date, now, was]) => ({ date, clicks: now, impressions: 1000, position: 2, before: { clicks: was, impressions: 1000, position: 2 } })) }"
        for count in (28, 30, 31):                               # a day of one period is never counted in the other
            got = self.out(f"M.drop({both})", [[str(dt.date(2026, 11, 1) + dt.timedelta(n)), 100, 50] for n in range(count)])
            self.assertEqual((got["clicks"], got["days"]), ([50, 100], [28, 28]), count)
        self.assertEqual(self.out("[M.drop(read(given)).length, M.drop(read(given)).days]", days(30, lambda n: 5)), [14, [14, 14]])       # what fits, in whole weeks
        self.refused("7 days or more", "M.drop(read(given))", days(13, lambda n: 5))
        self.refused("file with dates", "M.drop(read(given))", "query,clicks,impressions\na,1,2\n")

    def test_competing_pages_need_both_on_a_row(self):
        text = "query,page,clicks,impressions,position\na,https://e.com/1#x,1,60,2\na,https://e.com/1,1,20,2\na,https://e.com/2,1,40,5\na,https://e.com/3,0,5,9\nb,https://e.com/1,1,900,2\nc,https://e.com/1,1,40,2\nc,https://e.com/2,1,40,2\n"
        got = self.out("M.competing(read(given))", text)
        self.assertEqual([(one["query"], [page["page"] for page in one["pages"]]) for one in got], [("a", ["https://e.com/1", "https://e.com/2"])])
        self.refused("separate files", "M.competing(read(given))", "query,clicks,impressions\na,1,2\n")

    def test_decay(self):
        first = dt.date(2025, 1, 1)
        table = lambda count, pages: "page,date,clicks,impressions\n" + "".join(f"https://e.com/{name},{first + dt.timedelta(n)},{value(n)},100\n" for name, value in pages.items() for n in range(count))
        winter = lambda n: 12 if n % 364 < 180 else 1
        got = self.out("M.decay(read(given))", table(560, {"falls": lambda n: 10 if n < 300 else 3, "steady": lambda n: 5, "spike": lambda n: 90 if n == 100 else 3}))
        self.assertEqual([row["page"] for row in got["rows"]], ["https://e.com/falls"])
        self.assertAlmostEqual(got["rows"][0]["change"], -.7)
        # Down by a quarter, too few clicks to say, and a fall that chance could make.
        self.assertEqual(self.out("M.decay(read(given))", table(560, {"quarter": lambda n: 40 if n < 300 else 30, "tiny": lambda n: int(n < 300 and n % 4 == 0), "chance": lambda n: int(n % 2 == 0) if n < 300 else int(n % 3 == 0)}))["rows"], [])
        season = self.out("M.decay(read(given))", table(728, {"winter": winter}))["rows"]
        self.assertTrue(all(row["seasonal"] for row in season)); self.assertTrue(season)
        self.refused("24 weeks", "M.decay(read(given))", table(100, {"a": lambda n: 5}))
        self.refused("separate files", "M.decay(read(given))", days(60, lambda n: 5))

    def test_seasons_need_two_full_years(self):
        wave = lambda n: round(100 + n / 20 + 60 * math.sin(n / 365.25 * 2 * math.pi))
        got = self.out("M.seasons(read(given))", days(731, wave))
        self.assertAlmostEqual(sum(row["levels"][0] for row in got["rows"]) / 12, 1); self.assertTrue(got["seasonal"]); self.assertEqual(got["years"], ["2024-01 to 2024-12", "2025-01 to 2025-12"])
        rng = random.Random(5)
        level = [rng.randrange(50, 150) for _ in range(24)]
        self.assertFalse(self.out("M.seasons(read(given))", days(731, lambda n: level[min(23, n // 30)]))["seasonal"])
        self.refused("two full years", "M.seasons(read(given))", days(480, wave))
        # A step or a line isn't a season, and a season on top of growth is one.
        for name, value in (("step on day 366", lambda n: 100 if n < 366 else 200), ("step on day 355", lambda n: 100 if n < 355 else 200), ("a line", lambda n: round(200 + n)), ("a slow line", lambda n: round(100 + .3 * n))):
            self.assertFalse(self.out("M.seasons(read(given))", days(731, value))["seasonal"], name)
        self.assertTrue(self.out("M.seasons(read(given))", days(731, lambda n: round(wave(n) * (1 if n < 366 else 2))))["seasonal"])

    def test_a_migration_with_two_old_pages_to_one_new_one(self):
        before, after = ("page,clicks,impressions\n" + rows for rows in ("https://e.com/a,280,900\nhttps://e.com/b,140,900\nhttps://e.com/lost,28,90\n", "https://e.com/new,105,900\nhttps://e.com/a,14,90\n"))
        got = self.out("M.migration(read(given[0]), read(given[1]), given[2], [28, 14])", [before, after, [["https://e.com/a", "https://e.com/new"], ["https://e.com/b", "https://e.com/new"]]])
        row = got["rows"][0]
        self.assertEqual((row["was"], row["now"], row["left"], row["kept"]), (15, 7.5, 1, .5))
        self.assertEqual([one["page"] for one in got["missing"]], ["https://e.com/lost"])
        kept = self.out("M.migration(read(given[0]), read(given[1]), [['https://e.com/a','https://e.com/b'],['https://e.com/b','https://e.com/b']], [28, 14])", [before, "page,clicks,impressions\nhttps://e.com/b,140,900\n"])["rows"][0]
        self.assertEqual((kept["was"], kept["now"], kept["left"]), (15, 10, 0))      # merged into a page that stays, so nothing is left behind
        written = self.out("M.migration(read(given[0]), read(given[1]), [['https://e.com/é','https://e.com/b']], [28, 28])", ["page,clicks,impressions\nhttps://e.com/%C3%A9,280,900\n", "page,clicks,impressions\nhttps://e.com/b,140,900\n"])["rows"][0]
        self.assertEqual((written["was"], written["now"]), (10, 5))
        self.refused("the same apart from http", "M.migration(read(given[0]), read(given[1]), [['http://e.com/a','https://e.com/a/']], [28, 28])", [before, after])
        self.refused("goes to two addresses", "M.migration(read(given[0]), read(given[1]), [['a','b'],['a','c']], [28, 28])", [before, after])


class Private(unittest.TestCase):
    def test_nothing_in_the_tools_can_send_or_keep_a_file(self):
        for name in ("measure.js", "tools.js"):
            code = re.sub(r"(?m)//.*$", "", (SITE / name).read_text(encoding="utf-8"))
            self.assertNotRegex(code, r"\bfetch\b|XMLHttpRequest|sendBeacon|WebSocket|EventSource|RTCPeer|localStorage|sessionStorage|indexedDB|cookie|\blocation\b|window\.open|new Image|\bimport\b|innerHTML|\beval\b|serviceWorker|postMessage", name)

    def test_the_pages_with_a_tool_and_the_tools_agree(self):
        used = [name for path in (SITE / "tools").glob("*.md") for name in re.findall(r'data-tool="(\w+)"', path.read_text(encoding="utf-8"))]
        made = re.findall(r"(?m)^  (\w+)\(root\) \{", (SITE / "tools.js").read_text(encoding="utf-8"))
        self.assertEqual(sorted(used), sorted(made)); self.assertEqual(len(made), 13)


if __name__ == "__main__":
    unittest.main()
