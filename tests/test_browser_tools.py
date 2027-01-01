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
import sys
import unittest
import zipfile

from toolkit import insights, stats

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from toolkit import lists  # noqa: E402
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


# Just enough of a page to run tools.js itself: elements with children, text, attributes and listeners.
PAGE = """
class Node_ {
  constructor(tag) { this.tag = tag; this.kids = []; this.set = {}; this.on = {}; this.value = ""; this.files = []; this.style = {}; this.dataset = {}; }
  setAttribute(name, value) { this.set[name] = String(value); if (name === "value") this.value = String(value); if (name === "checked") this.checked = true; }
  addEventListener(name, use) { (this.on[name] ??= []).push(use); }
  append(...some) { this.kids.push(...some); }
  replaceChildren(...some) { this.kids = some; }
  get firstChild() { return this.kids[0] ?? null; }
  get textContent() { return this.kids.map((one) => (one instanceof Node_ ? one.textContent : String(one))).join(" "); }
  set textContent(text) { this.kids = text === "" ? [] : [String(text)]; }
  all(test) { return this.kids.filter((one) => one instanceof Node_).flatMap((one) => [...(test(one) ? [one] : []), ...one.all(test)]); }
  querySelector(name) { return this.all((one) => one.set.class === name.slice(1))[0] ?? null; }
  async fire(name) { for (const use of this.on[name] || []) await use({}); }
}
const fs = require("fs"), root = new Node_("div"), days = (n, from) => new Date(Date.UTC(2024, 0, 1) + (from + n) * 864e5).toISOString().slice(0, 10);
globalThis.window = { innerWidth: 1000, ...JSON.parse(process.argv[5] || "{}") };
globalThis.document = { body: new Node_("body"), createElement: (tag) => new Node_(tag), createElementNS: (_space, tag) => new Node_(tag), querySelectorAll: () => [root] };
const [measure, tools, tool, steps] = [process.argv[1], process.argv[2], process.argv[3], JSON.parse(process.argv[4])];
root.dataset.tool = tool;
new Function("Measure", fs.readFileSync(tools, "utf8"))(require(measure));
(async () => {
  const out = [], sources = root.all((one) => one.set.class === "tool-source"), boxes = root.all((one) => ["input", "textarea"].includes(one.tag) && one.set.type !== "file" && !sources.some((some) => some.all((two) => two === one).length));
  for (const step of steps) {
    if (step.type) { boxes[step.type[0]].value = step.type[1]; await boxes[step.type[0]].fire("input"); await boxes[step.type[0]].fire("change"); }
    if (step.paste) { const from = sources[step.from || 0]; from.all((one) => one.tag === "textarea")[0].value = step.paste; await from.all((one) => one.tag === "button" && one.textContent === "Use these rows")[0].fire("click"); }
    if (step.example) for (const button of root.all((one) => one.tag === "button" && one.textContent === "Try it with an example")) await button.fire("click");
    if (step.files) { const picker = sources[step.from || 0].all((one) => one.set.type === "file")[0]; picker.files = Object.entries(step.files).map(([name, text]) => ({ name, size: text.length, text: async () => text })); await picker.fire("change"); }
    if (step.click) { const found = root.all((one) => one.tag === "button" && one.textContent === step.click); if (!found.length) throw new Error("no button " + step.click); await found[step.nth || 0].fire("click"); }
    if (step.draft) { const text = sources[step.from || 0].all((one) => one.tag === "textarea")[0]; text.value = step.draft; await text.fire("input"); }
    if (step.open !== undefined) sources[step.from || 0].all((one) => one.tag === "details")[0].open = step.open;
    if (step.half) { boxes[step.half[0]].value = step.half[1]; await boxes[step.half[0]].fire("input"); }
    let saved = null;
    const csv = {};
    if (step.csv) { let text = ""; globalThis.Blob = class { constructor(parts) { text = parts.join(""); } }; URL.createObjectURL = () => ""; URL.revokeObjectURL = () => {}; Node_.prototype.click = function () { csv[this.set.download] = text; }; for (const button of root.all((one) => one.tag === "button" && one.textContent.startsWith("Download"))) await button.fire("click"); }
    if (step.save) { URL.createObjectURL = () => ""; URL.revokeObjectURL = () => {}; Node_.prototype.click = function () { saved = this.set.download; }; await root.all((one) => one.tag === "button" && one.textContent.startsWith("Download"))[0].fire("click"); }
    if (step.hear) await new Promise((done) => setTimeout(done, 400));
    const seen = (one) => (one.hidden ? "" : one.kids.map((kid) => (kid instanceof Node_ ? seen(kid) : String(kid))).join(" "));
    out.push({ saved, csv, paths: root.all((one) => one.tag === "path").map((one) => one.set.d), all: seen(root), busy: root.querySelector(".tool-out").set["aria-busy"] === "true", open: sources.map((one) => Boolean(one.all((two) => two.tag === "details")[0].open)), drafts: sources.map((one) => one.all((two) => two.tag === "textarea")[0].value), boxes: boxes.map((one) => one.value), says: sources.map((one) => one.all((two) => two.set.class === "tool-say")[0].textContent), live: document.body.kids[0].textContent, shows: root.querySelector(".tool-out").textContent });
  }
  process.stdout.write(JSON.stringify(out), () => process.exit(0));      // a box that waits before it works would keep Node open, and a long answer needs time to get out
})();"""


@unittest.skipUnless(NODE, "Node isn't installed")
class Page(unittest.TestCase):
    def use(self, tool, *steps, window=None):
        done = subprocess.run([NODE, "-e", PAGE, str(SITE / "measure.js"), str(SITE / "tools.js"), tool, json.dumps(steps), json.dumps(window or {})], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return json.loads(done.stdout)

    QUERIES = "query,clicks,impressions,position\n" + "".join(f"tent {n},{40 - n},{400 + n},{1 + n % 9}\n" for n in range(30))
    PAGES = "page,clicks,impressions,position\nhttps://www.example.com/a/,30,600,4\nhttps://www.example.com/b/,5,400,9\n"
    # what each tool reads, and what has to be filled in first
    TOOLS = {"analyser": (QUERIES, []), "curve": (QUERIES, []), "brand": (QUERIES, [{"type": [0, "tent 1"]}]), "group": (QUERIES, []), "significance": (days(60, lambda n: 5 + n % 3), []),
             "drop": (days(60, lambda n: 5 + n % 3), []), "updates": (days(60, lambda n: 5), []), "seasons": (days(800, lambda n: 5 + n % 40), []),
             "competing": ("query,page,clicks,impressions\ntent,https://www.example.com/a/,30,600\ntent,https://www.example.com/b/,5,400\n", []),
             "decay": ("page,date,clicks,impressions\n" + "".join(f"https://www.example.com/a/,{dt.date(2024, 1, 1) + dt.timedelta(n)},5,100\n" for n in range(420)), []),
             "migration": (PAGES, [{"paste": PAGES, "from": 1}, {"type": [2, "https://www.example.com/a/,https://www.example.com/b/"]}])}

    def test_a_file_that_is_refused_takes_the_answer_before_it_away(self):
        names = set(re.findall(r'data-tool="(\w+)"', "".join(path.read_text(encoding="utf-8") for path in (SITE / "tools").glob("*.md"))))
        self.assertEqual(names - set(self.TOOLS), {"scenario", "regex"})                       # the two that read no file
        for tool, (good, first) in self.TOOLS.items():
            with self.subTest(tool):
                right, broken, typed, empty, back = self.use(tool, *first, {"paste": good}, {"paste": "Date,Clicks\n2026-11-01,1\n"}, {"type": [0, "9"]} if tool not in ("group", "updates", "seasons", "competing", "decay") else {}, {"files": {"notes.txt": ""}}, {"paste": good})[len(first):]
                self.assertTrue(right["shows"] and right["says"][0].startswith("Read the pasted rows"))
                self.assertIn("needs columns for clicks and impressions", broken["says"][0]); self.assertNotIn("Read ", broken["says"][0])
                self.assertEqual((broken["shows"], typed["shows"], empty["shows"]), ("", "", ""))
                self.assertIn("no rows", empty["says"][0])
                self.assertTrue(back["shows"])
                # a file that can be read, but isn't the kind this tool needs
                kind = self.use(tool, *first, {"paste": good}, {"paste": "country,clicks,impressions\nFrance,777,8888\n"})[-1]["shows"]
                self.assertRegex(kind, "None of these files has|This needs a file")
                self.assertNotIn("Download as CSV", kind)

    def test_searches_with_no_clicks_are_not_called_nothing(self):
        """BUG-1326: the shortlist said that nothing stands out, above a table with two searches that had no clicks."""
        rows = "Top queries,Clicks,Impressions,Position\nalpha,0,30,6\nbeta,0,140,10\ngamma,2,60,2\n"
        plain, brand, none = self.use("analyser", {"paste": rows}, {"type": [0, "beta"]}, {"paste": "Top queries,Clicks,Impressions,Position\ngamma,2,60,2\n"})
        self.assertRegex(plain["shows"], r"No search met the shortlist criteria\.\s+View 2 searches with impressions and no clicks")
        self.assertRegex(plain["shows"], r"clicks to expect\s+flag\s+beta\s+140\s+10\.0\s+insufficient data\s+can't tell\s+alpha\s+30\s+6\.0\s+0\.0\s+not unusual")
        self.assertNotIn("match your brand", plain["shows"])
        self.assertRegex(brand["shows"], r"View 1 search with impressions"); self.assertIn("1 search with no clicks matches your brand and isn't in this list", brand["shows"])
        self.assertNotIn("View", none["shows"]); self.assertIn("There are none in this file", none["shows"])

    def test_the_earlier_file_can_be_refused_too(self):
        both, alone = self.use("analyser", {"paste": self.QUERIES}, {"paste": self.QUERIES, "from": 1}, {"paste": "a,b\n1,2\n", "from": 1})[1:]
        self.assertIn("The two periods", both["shows"]); self.assertNotIn("The two periods", alone["shows"]); self.assertIn("Your shortlist", alone["shows"])

    def test_an_earlier_file_of_the_wrong_kind_keeps_the_main_answer(self):
        got = self.use("analyser", {"paste": self.QUERIES}, {"paste": self.PAGES, "from": 1})[1]["shows"]
        self.assertIn("Your shortlist", got); self.assertIn("because of the earlier file", got)

    ONE = "Top queries,Clicks,Impressions,Position\nfernway,50,100,2\nother,10,100,5\n"
    OLD = "Top queries,Clicks,Impressions,Position\nboots,80,200,1\n"
    TWO = "Top queries,Current clicks,Previous clicks,Current impressions,Previous impressions\nboots,20,10,200,100\n"

    def test_a_file_with_two_periods_does_not_use_the_earlier_file(self):
        """BUG-1352: the earlier file was used whenever there was one, also behind a closed panel."""
        steps = [{"files": {"current.csv": self.ONE}}, {"files": {"earlier.csv": self.OLD}, "from": 1}, {"files": {"two.csv": self.TWO}}, {"click": "Remove the earlier file"}]
        _one, both, two, alone = self.use("analyser", *steps)
        self.assertIn("80 clicks before and 60 now", both["shows"]); self.assertRegex(both["all"], r"Your file: current\.csv.*Earlier file: earlier\.csv")
        self.assertIn("10 clicks before and 20 now", two["shows"]); self.assertIn("Earlier file: earlier.csv, which isn't used because your file has two periods of its own", two["all"])
        self.assertNotIn("Earlier file:", alone["all"]); self.assertEqual(alone["shows"], two["shows"]); self.assertEqual(alone["says"][1], "")
        self.assertEqual(self.use("analyser", {"files": {"two.csv": self.TWO}})[0]["shows"], two["shows"])
        gone = self.use("analyser", *steps[:2], {"click": "Remove your file"})[-1]
        self.assertEqual(gone["shows"], ""); self.assertNotIn("Your file:", gone["all"]); self.assertIn("Earlier file: earlier.csv", gone["all"])

    BOTH = "Top queries,Current clicks,Previous clicks,Current impressions,Previous impressions,Current position,Previous position\nboots,20,10,200,100,4,5\nhats,0,15,100,100,4,5\n"

    def test_the_brand_is_left_out_of_both_periods_too(self):
        """BUG-1367: the curve left the brand out, and the comparison under it and its downloads had it."""
        full, brand, every, cleared = self.use("analyser", {"paste": self.BOTH}, {"type": [0, "boots"], "csv": 1}, {"type": [0, "boots|hats"]}, {"click": "Clear the brand", "csv": 1})
        part = lambda one: one["shows"][one["shows"].index("The two periods"):]
        self.assertIn("25 clicks before and 20 now", part(full)); self.assertIn("boots", part(full))
        self.assertIn("15 clicks before and 0 now", part(brand)); self.assertIn("Your brand leaves out 1 of 2 searches here, in both periods", part(brand)); self.assertIn("from 100 to 100", part(brand))
        self.assertNotIn("boots", part(brand)); self.assertRegex(part(brand), r"Lost most.*hats\s+15\s+0\s+\u221215.*in both\s+1\s+\u221215")
        self.assertEqual([name for name, text in brand["csv"].items() if "boots" in text], []); self.assertIn("hats", brand["csv"]["lost-most.csv"]); self.assertIn("boots", cleared["csv"]["gained-most.csv"])
        self.assertIn("Your brand leaves out every search in both periods", part(every)); self.assertNotRegex(part(every), "boots|hats|Lost most"); self.assertEqual(cleared["shows"], full["shows"])

    def test_the_brand_goes_from_an_earlier_file_too(self):
        now, before = ("Top queries,Clicks,Impressions,Position\n" + rows for rows in ("boots,20,200,4\n", "boots,10,100,5\nacme boots,70,90,1\nhats,15,100,5\n"))
        full, brand, cleared = self.use("analyser", {"paste": now}, {"paste": before, "from": 1}, {"type": [0, "acme"], "csv": 1}, {"click": "Clear the brand"})[1:]
        self.assertIn("95 clicks before and 20 now", full["shows"]); self.assertIn("25 clicks before and 20 now", brand["shows"]); self.assertNotIn("acme", brand["shows"] + "".join(brand["csv"].values()))
        self.assertRegex(brand["shows"], r"only in the earlier one\s+1\s+\u221215"); self.assertEqual(cleared["shows"], full["shows"])
        only = self.use("analyser", {"paste": now}, {"paste": before, "from": 1}, {"type": [0, "boots"]})[-1]["shows"]
        self.assertIn("15 clicks before and 0 now", only); self.assertIn("Your brand leaves out 2 of 3 searches here", only)           # every search of the later file is the brand

    def test_the_example_is_the_same_as_in_a_new_tab(self):
        given = {"WDT_EXAMPLES": {"queries": self.QUERIES.replace("tent 1,", "fernway,")}, "WDT_BRAND": "fernway"}
        clean = self.use("analyser", {"example": 1}, window=given)[0]
        first = [{"files": {"current.csv": self.ONE}}, {"files": {"earlier.csv": self.OLD}, "from": 1}, {"type": [0, "mine"]}]
        before, shown, back, new = self.use("analyser", *first, {"example": 1}, {"click": "Go back to your own file"}, {"files": {"two.csv": self.TWO}}, window=given)[2:]
        for name in ("shows", "boxes"):
            self.assertEqual(shown[name], clean[name])
        for mine in ("boots", "earlier.csv", "current.csv"):
            self.assertNotIn(mine, shown["all"])
        self.assertEqual((back["shows"], back["boxes"], back["says"]), (before["shows"], ["mine"], before["says"])); self.assertNotIn("Go back", back["all"])
        self.assertNotIn("Go back", new["all"]); self.assertIn("Earlier file: earlier.csv", new["all"])
        self.assertNotIn("Go back", clean["all"])

    def test_the_example_of_a_move_does_not_mix_with_your_own_files(self):
        given = {"WDT_EXAMPLES": {"before": self.PAGES, "after": self.PAGES, "moves": "https://www.example.com/a/,https://www.example.com/b/"}}
        shown, own = self.use("migration", {"example": 1}, {"paste": self.PAGES}, window=given)
        self.assertIn("moved to the new address", shown["shows"])
        self.assertEqual((own["shows"], own["says"][1], own["boxes"][2]), ("", "", ""))

    MOVE = {"WDT_EXAMPLES": {"before": PAGES, "after": PAGES, "moves": "https://www.example.com/a/,https://www.example.com/b/"}}

    def test_the_example_of_a_move_gives_your_files_back(self):
        mine = [{"files": {"old.csv": self.PAGES.replace("/b/", "/mine/")}}, {"files": {"new.csv": self.PAGES}, "from": 1}, {"type": [2, "https://www.example.com/mine/,https://www.example.com/b/"]}]
        for more in ([], [{"example": 1}]):                                                  # also when the example is chosen twice
            before, *_rest, shown, back = self.use("migration", *mine, {"example": 1}, *more, {"click": "Go back to your own files"}, window=self.MOVE)[2:]
            self.assertNotIn("old.csv", shown["all"]); self.assertIn("Go back to your own files", shown["all"])
            self.assertEqual([back[name] for name in ("shows", "boxes", "says", "all")], [before[name] for name in ("shows", "boxes", "says", "all")])
        one = self.use("migration", *mine, {"example": 1}, {"files": {"newer.csv": self.PAGES}, "from": 1}, window=self.MOVE)[-1]       # the other file comes back too
        self.assertIn("old.csv", one["says"][0]); self.assertIn("newer.csv", one["says"][1]); self.assertIn("/mine/", one["boxes"][2]); self.assertIn("moved to the new address", one["shows"])
        before, *_rest, back = self.use("migration", {"type": [0, "14"]}, *mine, {"example": 1}, {"type": [0, "56"]}, {"click": "Go back to your own files"}, window=self.MOVE)[3:]
        self.assertEqual((back["boxes"], back["shows"]), (before["boxes"], before["shows"]))           # what was changed in the example doesn't stay
        back = self.use("migration", {"paste": self.PAGES}, {"paste": self.PAGES, "from": 1}, {"example": 1}, {"click": "Go back to your own files"}, window=self.MOVE)[-1]
        self.assertNotIn("aren't in use", back["all"])
        self.assertNotIn("Go back", one["all"]); self.assertNotIn("Go back", self.use("migration", {"example": 1}, window=self.MOVE)[0]["all"])

    def test_old_addresses_that_are_not_in_the_file_are_not_called_pages_without_clicks(self):
        run = lambda moves: self.use("migration", {"paste": self.PAGES}, {"paste": self.PAGES, "from": 1}, {"type": [2, moves]})[-1]["shows"]
        shown = run("https://www.example.com/typo/,https://www.example.com/new/")
        self.assertIn("None of the old addresses is in the earlier file", shown); self.assertNotIn("had no clicks", shown); self.assertNotIn("0.0 clicks a day", shown)
        shown = run("https://www.example.com/typo/,https://www.example.com/new/\nhttps://www.example.com/a/,https://www.example.com/c/")
        self.assertIn("1 new page of 2 has no old address in the earlier file", shown); self.assertIn("moved to the new address", shown)

    def test_every_result_of_an_example_says_so(self):
        for tool, (text, steps) in self.TOOLS.items():
            if tool == "migration": continue                                                 # it has an example for both files, below
            name = {"decay": "decay", "competing": "competing", "seasons": "seasons"}.get(tool, "dates" if tool in ("significance", "drop", "updates") else "queries")
            given = {"WDT_EXAMPLES": {name: text}, "WDT_BRAND": "tent 1"}
            made, own = self.use(tool, {"example": 1}, {"paste": text}, window=given)
            with self.subTest(tool):
                self.assertIn("This is example data, not yours.", made["shows"]); self.assertNotIn("This is example data", own["shows"]); self.assertNotIn("Your searches at", made["shows"])
        self.assertIn("This is example data, not yours.", self.use("migration", {"example": 1}, window=self.MOVE)[0]["shows"])
        typed = self.use("curve", {"example": 1}, {"type": [0, "4"]}, window={"WDT_EXAMPLES": {"queries": self.QUERIES}})[-1]
        self.assertIn("This is example data, not yours.", typed["shows"])

    def test_your_own_rows_are_never_called_an_example(self):
        given = {"WDT_EXAMPLES": {"queries": self.QUERIES}}
        typed, back = self.use("group", {"example": 1}, {"click": "Type them in"}, {"type": [0, "red kite\nblue boat"]}, {"click": "From a file"}, window=given)[2:]
        self.assertIn("(no shared word)", typed["shows"]); self.assertNotIn("example data", typed["shows"]); self.assertIn("This is example data", back["shows"])
        late = self.use("analyser", {"files": {"current.csv": self.ONE}}, {"example": 1}, {"files": {"earlier.csv": self.OLD}, "from": 1}, window=given)[-1]
        self.assertIn("This is example data", late["shows"])                                 # an earlier file that comes in later isn't in it

    def test_numbers_typed_in_the_example_go_with_it(self):
        shop, daily = {"WDT_EXAMPLES": {"queries": self.QUERIES}}, {"WDT_EXAMPLES": {"dates": days(90, lambda n: 9)}}
        for tool, name, text, given, mine, other in (("curve", "own.csv", self.QUERIES, shop, "4", "7"), ("significance", "own.csv", days(60, lambda n: 5 + n % 3), daily, "14", "21"), ("drop", "own.csv", days(60, lambda n: 5 + n % 3), daily, "14", "21")):
            with self.subTest(tool):
                before, _made, _typed, _again, back = self.use(tool, {"type": [0, mine], "files": {name: text}}, {"example": 1}, {"type": [0, other]}, {"example": 1}, {"click": "Go back to your own file"}, window=given)
                self.assertEqual((back["boxes"], back["shows"]), (before["boxes"], before["shows"]))
                new = self.use(tool, {"example": 1}, {"type": [0, other]}, {"files": {name: text}}, window=given)[-1]
                self.assertEqual(new["boxes"][0], other)                                     # what you type stays with a file you choose after it

    def test_a_download_of_an_example_says_so_once(self):
        given = {"WDT_EXAMPLES": {"queries": self.QUERIES}}
        for tool, name in (("curve", "example-click-rate-by-position.csv"), ("group", "example-groups.csv")):
            self.assertEqual(self.use(tool, {"example": 1, "save": 1}, window=given)[0]["saved"], name)
            self.assertEqual(self.use(tool, {"paste": self.QUERIES, "save": 1}, window=given)[0]["saved"], name.replace("example-", "your-" if tool == "curve" else ""))

    def test_the_average_has_seven_days_in_a_row_or_is_not_there(self):
        """BUG-1368: it took the last seven rows, so 70 clicks from six weeks before were in the average of 20 November."""
        head, first = "Date,Clicks,Impressions\n", dt.date(2026, 10, 5)
        updates = head + "".join(f"{first + dt.timedelta(n) if n < 6 else '2026-11-20'},{0 if n else 70},100\n" for n in range(7))
        drop = head + "".join(f"{first + dt.timedelta(n)},{80 if n == 39 else 20 if n < 28 else 10},100\n" for n in range(56) if not 40 <= n < 48)
        for tool, text, date, clicks in (("updates", updates, "2026-11-20", "0.0"), ("drop", drop, "2026-11-22", "10.0")):
            got = self.use(tool, {"paste": text, "csv": 1})[0]
            self.assertRegex(got["shows"], rf"{date}\s+{re.escape(clicks)}\s+needs 7 days"); self.assertRegex(got["shows"], r"2026-11-15\s+no data\s+needs 7 days"); self.assertIn("have no data. The average needs all seven days.", got["shows"])
            chart = next(text for name, text in got["csv"].items() if name.startswith("clicks-by-day"))
            self.assertIn(f'"{date}","{clicks.replace(".0", "")}",""', chart); self.assertIn('"2026-11-15","",""', chart)          # an empty cell for a spreadsheet, and not a 0
        self.assertRegex(got["shows"], r"2026-11-27\s+10\.0\s+needs 7 days\s+2026-11-28\s+10\.0\s+10\.0")
        self.assertEqual([path.count("M") for path in got["paths"]], [2, 2])                          # both lines stop at the gap
        last = self.use("updates", {"paste": drop.replace("2026-11-29,10,100\n", "")})[0]["paths"][1]
        self.assertTrue(last.endswith("h0"))                                                          # one day with a full week after the gap is a dot
        whole = self.use("updates", {"paste": days(30, lambda n: n)})[0]
        self.assertRegex(whole["shows"], r"2024-01-06\s+5\.0\s+needs 7 days\s+2024-01-07\s+6\.0\s+3\.0\s"); self.assertNotIn("no data", whole["shows"]); self.assertEqual([path.count("M") for path in whole["paths"]], [1, 1])

    def test_the_average_of_the_first_days_uses_the_days_before_them(self):
        got = self.use("drop", {"paste": days(70, lambda n: 80 if n < 14 else 10)})[0]["shows"]                 # 14 days of the file are before the two periods
        self.assertRegex(got, r"2024-01-15\s+10\.0\s+70\.0"); self.assertNotIn("needs 7 days", got)

    def test_an_update_in_a_gap_of_the_file_is_listed(self):
        rows = [row for row in days(60, lambda n: 5, "2026-03-01").splitlines() if not "2026-03-23" <= row[:10] <= "2026-03-26" or row.startswith("date")]
        given = {"WDT_UPDATES": [{"name": "spam", "start": "2026-03-24", "end": "2026-03-25"}, {"name": "core", "start": "2026-03-27", "end": "2026-04-08"}]}
        shown = self.use("updates", {"paste": "\n".join(rows)}, window=given)[0]["shows"]
        self.assertIn("spam (2026-03-24, no data on its days)", shown); self.assertIn("another update is close", shown)

    def test_nothing_is_read_out_before_somebody_does_something(self):
        self.assertEqual(self.use("scenario", {"hear": 1})[0]["live"], "")
        self.assertIn("in total", self.use("scenario", {"type": [1, "100"], "hear": 1})[0]["live"])

    def test_searches_without_a_shared_word_are_not_a_group(self):
        ask = lambda text: self.use("group", {"click": "Type them in"}, {"type": [0, text], "hear": 1})[-1]["live"]
        self.assertEqual(ask("red kite\nblue boat"), "No groups from 2 typed searches."); self.assertEqual(ask("red kite\nred boat\nred sea\nblue sky"), "1 group from 4 typed searches.")

    def test_a_line_that_is_there_twice_is_one_search(self):
        """BUG-1383: red boots three times and red jacket once were a group of four."""
        typed = lambda text: self.use("group", {"click": "Type them in"}, {"type": [0, text], "hear": 1})[-1]
        twice = typed("red boots\nred boots\nRed  boots\nred jacket")
        self.assertEqual(twice["live"], "No groups from 2 typed searches on 4 lines."); self.assertIn("A line that's there twice counts once.", twice["shows"]); self.assertEqual(twice["shows"].count("red boots"), 1)
        three = typed("red boots\nred boots\nred hat\nred jacket")
        self.assertRegex(three["shows"], r"red\s+3\s+red boots, red hat, red jacket"); self.assertEqual(three["live"], "1 group from 3 typed searches on 4 lines.")
        self.assertNotIn("counts once", typed("red boots\nred hat\nred jacket")["shows"])

    def test_part_of_a_day_is_refused(self):
        """BUG-1384: 7.5 was taken as 7."""
        for tool in ("significance", "drop"):
            half, empty, fine = self.use(tool, {"paste": days(483, lambda n: 5 + n % 3)}, {"type": [0, "7.5"]}, {"type": [0, ""]}, {"type": [0, "30"]})[1:]
            self.assertIn("Days in each period has to be a whole number.", half["shows"]); self.assertNotIn("Using", half["all"]); self.assertNotIn("impressions", half["shows"])
            self.assertIn("Fill in Days in each period", empty["shows"]); self.assertIn("Using 28 days in each period and not 30", fine["all"])

    def test_the_example_gives_back_what_was_typed(self):
        given = {"WDT_EXAMPLES": {"before": self.PAGES, "after": self.PAGES, "moves": "https://www.example.com/a/,https://www.example.com/b/"}}
        mine = "https://www.example.com/x/,https://www.example.com/y/"
        own = self.use("migration", {"type": [0, "14"]}, {"type": [2, mine]}, {"example": 1}, {"example": 1}, {"paste": self.PAGES}, window=given)[-1]
        self.assertEqual(own["boxes"], ["14", "28", mine])
        given = {"WDT_EXAMPLES": {"queries": self.QUERIES}, "WDT_BRAND": "fernway"}
        back = self.use("analyser", {"files": {"current.csv": self.ONE}}, {"type": [0, "mine"]}, {"example": 1}, {"type": [0, "other"]}, {"click": "Go back to your own file"}, window=given)[-1]
        self.assertEqual(back["boxes"], ["mine"])

    def test_a_position_that_is_not_in_the_file(self):
        none = self.use("analyser", {"paste": self.TWO})[0]["shows"]
        self.assertNotIn(" to  ", none); self.assertRegex(none, r"Gained most\s+Show all 4 columns\s+search\s+before\s+now\s+change\s+boots")
        some = self.use("analyser", {"paste": self.ONE + "boots,20,200,3\n"}, {"paste": self.OLD, "from": 1})[1]["shows"]
        self.assertIn("1.0 \u2192 3.0", some); self.assertIn("unavailable \u2192 2.0", some)

    def test_rows_with_a_broken_count_are_named(self):
        rows = "Top queries,Clicks,Impressions,Position\nboots,10%,100,4\nsocks,1.5,100,6\nhats,12 34,2000,8\n"
        bad, good = self.use("analyser", {"paste": rows}, {"paste": self.ONE})
        self.assertEqual(bad["shows"], ""); self.assertIn("None of the 3 rows could be used", bad["says"][0]); self.assertIn("boots, row 2: Clicks is 10%", bad["says"][0])
        self.assertIn("50.0%", good["shows"]); self.assertNotIn("10%", good["says"][0])

    def test_a_position_that_cannot_be_right_is_named(self):
        bad, good = self.use("analyser", {"paste": "Top queries,Clicks,Impressions,Position\nboots,20,100,10%\nhats,2,100,5\n"}, {"paste": self.ONE})
        self.assertIn("1 row of the pasted rows has a position that can't be right, such as boots, row 2: Position is 10%.", bad["says"][0]); self.assertIn("The clicks are used", bad["says"][0])
        self.assertNotIn("can't be right", good["says"][0])

    def test_a_draft_that_is_not_used_says_so(self):
        given, note = {"WDT_EXAMPLES": {"queries": self.QUERIES}}, "These rows aren't in use"
        typed, used, other, example = self.use("analyser", {"draft": "Product,Revenue\nboots,100\n"}, {"paste": self.ONE}, {"files": {"two.csv": self.TWO}}, {"example": 1}, window=given)
        self.assertIn(note, typed["all"]); self.assertNotIn(note, used["all"]); self.assertIn(note, other["all"]); self.assertIn(note, example["all"])

    def test_a_brand_that_matches_everything_is_named(self):
        """BUG-1356: it said that no search has enough impressions."""
        rows = "query,clicks,impressions,position\nred boots,5,100,3\nblue boots,4,100,3\nboots,30,200,1\n"
        for tool, box in (("analyser", 0), ("curve", 2)):
            some, all_of, cleared = self.use(tool, {"paste": rows}, {"type": [box, "red"]}, {"type": [box, "boots"]}, {"click": "Clear the brand"})[1:]
            self.assertIn("Your brand leaves out 1 of 3 searches", some["shows"]); self.assertIn("Your brand leaves out 3 of 3 searches", all_of["shows"])
            self.assertNotIn("No search in this file", all_of["shows"]); self.assertNotIn("Your brand leaves out", cleared["shows"]); self.assertEqual(cleared["boxes"][box], "")

    def test_a_scenario_needs_every_box(self):
        start, empty, half, zero = self.use("scenario", {}, {"type": [1, ""]}, {"type": [1, "1.5"]}, {"type": [1, "0"]})
        self.assertIn("+50 to +250 clicks", start["shows"]); self.assertIn("Fill in Clicks now", empty["shows"]); self.assertIn("whole number", half["shows"]); self.assertIn("+200 to +400 clicks", zero["shows"])

    def test_a_position_has_a_range(self):
        zero, fine = self.use("curve", {"paste": self.QUERIES}, {"type": [0, "0"]}, {"type": [0, "5"]})[1:]
        self.assertIn("Position has to be from 1 to 20", zero["shows"]); self.assertNotIn("no searches near", zero["shows"]); self.assertIn("Your click rate by position", zero["shows"]); self.assertIn("clicks at your own", fine["shows"])

    def test_the_dates_come_before_the_answer(self):
        for tool in ("significance", "drop"):
            got, few = self.use(tool, {"paste": days(483, lambda n: 5 + n % 3)}, {"type": [0, "30"]}, {"type": [0, "5"]})[1:]
            self.assertIn("Using 28 days in each period and not 30, because only whole weeks are compared", got["all"])
            self.assertLess(got["shows"].index("2025-03-31 to 2025-04-27 against 2025-03-03 to 2025-03-30"), got["shows"].index("normal day-to-day"))
            self.assertNotIn("Using 28", few["all"]); self.assertIn("7 days or more", few["shows"])

    def test_typed_searches_show_no_figures_of_a_file(self):
        given = {"WDT_EXAMPLES": {"queries": self.QUERIES}}
        typed, back = self.use("group", {"example": 1}, {"click": "Type them in"}, {"type": [0, "red boots\nblue boots\ngreen boots\nred jacket"]}, {"click": "From a file"}, window=given)[2:]
        self.assertIn("From 4 typed searches", typed["shows"]); self.assertNotIn("30 rows", typed["all"]); self.assertEqual(typed["boxes"][0], back["boxes"][0]); self.assertNotIn("impressions", typed["shows"]); self.assertIn("30 rows", back["says"][0]); self.assertIn("impressions", back["shows"])

    def test_a_map_says_which_line_is_wrong_above_the_answer(self):
        first = [{"paste": self.PAGES}, {"paste": self.PAGES, "from": 1}]
        bad, mixed = self.use("migration", *first, {"type": [2, "/a,/b"]}, {"type": [2, "https://www.example.com/a/,https://www.example.com/b/\n/c,/d"]})[2:]
        self.assertIn("Row 1 needs two full URLs starting with https:// or http://", bad["shows"])
        self.assertIn("1 line of your list is used and 1 is left out, because both addresses have to start with https:// or http:// (row 2)", mixed["shows"])
        self.assertLess(mixed["shows"].index("is left out"), mixed["shows"].index("The pages you moved")); self.assertIn("kept at both addresses", mixed["shows"])

    def test_a_zip_gives_queries_and_pages(self):
        """ENH-464: a ZIP has both, and only the searches could be seen."""
        given = {"files": {"Queries.csv": self.QUERIES, "Pages.csv": self.PAGES + "https://www.example.com/c/,0,900,4\n", "Dates.csv": days(56, lambda n: 5)}}
        both, pages, queries, alone = self.use("analyser", given, {"click": "Pages"}, {"click": "Queries"}, {"paste": self.QUERIES})
        self.assertIn("tent 29", both["shows"]); self.assertNotIn("/c/", both["shows"]); self.assertIn("Queries", both["all"])
        self.assertIn("https://www.example.com/c/", pages["shows"]); self.assertNotIn("tent 29", pages["shows"]); self.assertNotIn("Your brand", pages["all"])
        self.assertEqual(queries["shows"], both["shows"]); self.assertNotRegex(alone["all"], r"Queries\s+Pages")
        self.assertRegex(both["shows"], r"Dates\.csv has 56 days\. The\s+traffic drop tool\s+compares"); self.assertIn("Choose the file again there, because nothing is passed on", both["shows"])
        self.assertIn("What each search lost or gained isn't in the daily figures. That takes a second export", both["shows"]); self.assertNotIn("The daily trend", alone["shows"])

    BOOTS = "Top queries,Clicks,Impressions,Position\nred boots,0,100,5\ngreen boots,0,100,5\ntent,10,100,5\n"

    def test_the_shortlist_gives_one_reason_and_says_what_it_compares(self):
        """ENH-464, ENH-470: two reasons for one symptom, and five clicks next to a table that says 3.3%."""
        got = self.use("analyser", {"paste": self.BOOTS})[0]["shows"]
        self.assertIn("0 clicks \u00b7 about 5 expected at position 5", got); self.assertNotIn("No clicks at all", got)
        self.assertIn("Estimates use other searches at similar positions. They overlap, so don't add them.", got)
        self.assertIn("For red boots that leaves 10 clicks in 200 impressions at position 5", got); self.assertIn("3.3%", got)
        self.assertIn("use other pages at", self.use("analyser", {"paste": self.BOOTS.replace("Top queries", "Top pages")})[0]["shows"])

    def test_an_example_is_called_one(self):
        given = {"WDT_EXAMPLES": {"queries": self.BOOTS}}
        for tool in ("analyser", "curve"):
            shown, own = self.use(tool, {"example": 1}, {"paste": self.BOOTS}, window=given)
            self.assertIn("Example click rate by position", shown["shows"]); self.assertNotRegex(shown["shows"], r"Your (shortlist|click rate by)"); self.assertNotIn("Example", own["shows"])
        self.assertIn("Example shortlist", self.use("analyser", {"example": 1}, window=given)[0]["shows"])

    def test_the_estimate_says_how_many_searches_it_comes_from(self):
        got = self.use("curve", {"paste": self.QUERIES})[0]["shows"]
        self.assertRegex(got, r"The rate comes from \d+ searches at positions? \d( to \d)?, out of 30 with")

    def test_a_scenario_has_the_total_too(self):
        self.assertIn("+50 to +250 clicks, so 200 to 400 in total", self.use("scenario", {})[0]["shows"])
        self.assertIn("\u2212150 to 0 clicks, so 0 to 150 in total", self.use("scenario", {"type": [2, "0"]}, {"type": [3, "1.5"]})[-1]["shows"])

    def test_a_scenario_with_one_answer_gives_it_once(self):
        """ENH-473: "+700 to +700 clicks, so 800 to 800 in total", and a half click that was rounded twice."""
        same = self.use("scenario", {"type": [1, "100"]}, {"type": [2, "8"]}, {"type": [3, "8"]})[-1]["shows"]
        self.assertIn("800 projected clicks (+700)", same); self.assertNotIn(" to ", same.split("You have")[0])
        half = self.use("scenario", {"type": [0, "5"]}, {"type": [1, "3"]}, {"type": [2, "10"]}, {"type": [3, "60"]})[-1]["shows"]
        self.assertIn("\u22122 to 0 clicks, so 1 to 3 in total", half)

    def test_a_file_without_positions_says_what_is_missing(self):
        text, words = "Top queries,Clicks,Impressions\nboots,10,100\nhats,0,300\n", "This file has no positions. Include the Position column to calculate CTR by position."
        for tool in ("analyser", "curve"):
            without, fine = self.use(tool, {"paste": text}, {"paste": self.ONE})
            self.assertIn(words, without["shows"]); self.assertNotIn("No search in this file has", without["shows"]); self.assertNotIn(words, fine["shows"]); self.assertIn("click rate by position", fine["shows"])
        got = self.use("analyser", {"paste": text})[0]["shows"]
        self.assertRegex(got, r"No clicks.*search\s+impressions\s+hats\s+300"); self.assertNotRegex(got, r"Just off page one|Your shortlist|insufficient")

    def test_pasted_rows_are_folded_away_while_the_example_is_there(self):
        given = {"WDT_EXAMPLES": {"queries": self.QUERIES}}
        shown, again, back = self.use("analyser", {"open": True, "paste": self.ONE}, {"example": 1}, {"example": 1}, {"click": "Go back to your own file"}, window=given)[1:]
        self.assertEqual((shown["open"][0], again["open"][0], back["open"][0]), (False, False, True)); self.assertIn("fernway", back["drafts"][0])
        self.assertFalse(self.use("analyser", {"open": False, "paste": self.ONE}, {"example": 1}, {"click": "Go back to your own file"}, window=given)[-1]["open"][0])
        move = self.use("migration", {"open": True, "paste": self.PAGES}, {"example": 1}, {"click": "Go back to your own files"}, window=self.MOVE)
        self.assertEqual([one["open"][0] for one in move], [True, False, True])

    def test_no_page_in_decline_is_said_in_words(self):
        rows = "".join(f"{dt.date(2026, 1, 1) + dt.timedelta(n)},https://example.com/a,20,1000\n" for n in range(168))
        self.assertIn("No page is far enough below its peak to list.", self.use("decay", {"paste": "Date,Page,Clicks,Impressions\n" + rows})[0]["shows"])

    def test_missing_days_stand_above_the_result(self):
        rows = [row for row in days(56, lambda n: 5 + n % 3).splitlines(True) if not "2024-02-05" <= row[:10] <= "2024-02-12" or row.startswith("date")]
        for tool in ("significance", "drop"):
            some, every = self.use(tool, {"paste": "".join(rows)}, {"paste": days(56, lambda n: 5 + n % 3)})
            words = "20 of 28 days available \u00b7 previous period 28 of 28."
            self.assertIn(words, some["shows"]); self.assertLess(some["shows"].index(words), some["shows"].index("normal day-to-day")); self.assertNotIn("days available", every["shows"])
            self.assertIn("We weight both periods by the weekdays in the later period.", every["shows"]); self.assertNotIn("Mondays", every["shows"])

    def test_a_rate_from_another_position_is_named_in_the_answer(self):
        rows = "Top queries,Clicks,Impressions,Position\nalpha,50,100,2\nbeta,10,100,5\n"
        one, two, five = self.use("curve", {"type": [0, "1"], "paste": rows}, {"type": [0, "2"]}, {"type": [0, "5"]})
        self.assertIn("click rate of 50.0%, taken from position 2", one["shows"]); self.assertNotIn("taken from", two["shows"] + five["shows"])

    def test_a_share_of_nothing_is_a_dash(self):
        none, some = self.use("brand", {"type": [0, "red"], "paste": "query,clicks,impressions\nred boots,0,100\nhats,0,300\n", "csv": 1}, {"paste": "query,clicks,impressions\nred boots,1,100\nhats,0,300\n"})
        self.assertRegex(none["shows"], r"brand\s+1\s+0\s+\u2014\s+100\s+25\.0%"); self.assertNotIn("\u2014", "".join(none["csv"].values()) + some["shows"])

    def test_the_downloads_can_be_checked(self):
        """ENH-473: the file said No clicks at all where the page gave the clicks to expect, and the shares of a move couldn't be worked out from it."""
        made = self.use("analyser", {"paste": self.BOOTS, "csv": 1})[0]["csv"]["shortlist.csv"]
        self.assertIn('"red boots","0 clicks \u00b7 about 5 expected at position 5"', made)
        given = {"WDT_EXAMPLES": {"before": self.PAGES, "after": self.PAGES, "moves": "https://www.example.com/a/,https://www.example.com/b/"}}
        own, sample = self.use("migration", *self.TOOLS["migration"][1], {"paste": self.PAGES, "csv": 1}, {"example": 1, "csv": 1}, window=given)[-2:]
        self.assertIn('"1.25","0.178571","1.071429","14.29%","100.00%",""', own["csv"]["each-new-page.csv"]); self.assertIn("Download new pages as CSV", own["shows"])
        self.assertIn("example-each-new-page.csv", sample["csv"]); self.assertIn("Download example new pages as CSV", sample["shows"])

    def test_what_to_check_is_seen_without_all_columns(self):
        moves = "https://www.example.com/a/,https://www.example.com/b/\nhttps://www.example.com/c/,https://www.example.com/new/"
        got = self.use("migration", {"paste": self.PAGES + "https://www.example.com/c/,9,90,3\n"}, {"paste": self.PAGES, "from": 1}, {"type": [2, moves]})[-1]["shows"]
        self.assertRegex(got, r"/new/\s+https://www\.example\.com/new/\s+not seen in search yet\s+https://www\.example\.com/c/"); self.assertEqual(got.count("not seen in search yet"), 2)      # under the address and in the last column

    def test_more_than_all_the_clicks_is_said_in_words(self):
        file = lambda clicks: "page,clicks,impressions\n" + "".join(f"https://www.example.com/{name}/,{some},900\n" for name, some in clicks.items())
        ask = lambda before, after, length: self.use("migration", {"paste": file(before)}, {"paste": file(after), "from": 1}, {"type": [1, length]}, {"type": [2, "https://www.example.com/a/,https://www.example.com/b/"]})[-1]["shows"]
        self.assertIn("40% moved to the new address. Both addresses together get 1.8\u00d7 the previous daily clicks across both URLs", ask({"a": 100}, {"a": 70, "b": 20}, "14"))
        self.assertIn("20% moved to the new address and 90% kept at both addresses", ask({"a": 100}, {"a": 70, "b": 20}, "28"))
        self.assertIn("The new address gets 2.0\u00d7 the previous daily clicks across both URLs. Both addresses together get the same", ask({"a": 100}, {"b": 200}, "28"))
        self.assertIn("100% moved to the new address and 100% kept", ask({"a": 100}, {"b": 100}, "28"))

    def test_every_column_has_a_name(self):
        """ENH-465: the columns with the state of a row had no heading."""
        code = "const heads = root.all((one) => one.tag === 'th').map((one) => one.textContent); if (heads.some((one) => !one.trim())) throw new Error('a heading is empty in ' + heads.join('|'));"
        window = {"WDT_UPDATES": [{"name": "Spring update", "start": "2024-01-20", "end": "2024-01-25"}]}
        page = PAGE.replace("const seen = (one)", code + "\n    const seen = (one)")
        for tool, (good, first) in self.TOOLS.items():
            done = subprocess.run([NODE, "-e", page, str(SITE / "measure.js"), str(SITE / "tools.js"), tool, json.dumps([*first, {"paste": good}]), json.dumps(window)], capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual((done.returncode, done.stderr), (0, ""), tool)
        self.assertIn('["search", "result"]', (SITE / "tools.js").read_text(encoding="utf-8"))

    def test_one_short_line_is_read_out(self):
        good, bad, wrong, brand = self.use("analyser", {"paste": self.QUERIES + "x,9,1,1\n", "hear": 1}, {"paste": "a,b\n1,2\n", "hear": 1}, {"paste": "country,clicks,impressions\nFrance,7,88\n", "hear": 1}, {"paste": self.QUERIES, "hear": 1})
        self.assertRegex(good["live"], r"^Read 30 rows and left out 1\. (\d+ search(es)? on the shortlist|No search met the shortlist criteria)\.$")
        self.assertIn("needs columns for clicks and impressions", bad["live"]); self.assertRegex(wrong["live"], r"^Read 1 row\. None of these files has"); self.assertLess(len(brand["live"]), 80)
        self.assertEqual(self.use("competing", {"paste": self.TOOLS["competing"][0], "hear": 1})[0]["live"], "Read 2 rows. 1 search to review.")

    def test_a_result_folds_and_the_file_stays(self):
        shown, folded, back, typed = self.use("analyser", {"files": {"one.csv": self.ONE}}, {"click": "Hide the result"}, {"click": "Show the result"}, {"type": [0, "x"]})
        self.assertNotIn("Your shortlist", folded["all"]); self.assertIn("Your file: one.csv", folded["all"]); self.assertIn("Read one.csv", folded["says"][0]); self.assertEqual(folded["shows"], shown["shows"])
        self.assertEqual(back["all"], shown["all"]); self.assertIn("Your shortlist", typed["all"])
        self.assertIn("Your shortlist", self.use("analyser", {"paste": self.ONE}, {"click": "Hide the result"}, {"paste": self.ONE})[-1]["all"])

    def test_a_drop_starts_with_the_change_and_its_two_parts(self):
        got = self.use("drop", {"paste": days(56, lambda n: 10 if n < 28 else 4)}, window={"WDT_UPDATES": [{"name": "Spring update", "start": "2024-01-20", "end": "2024-01-25"}]})[0]["shows"]
        self.assertRegex(got, r"\u22126\.0 clicks a day, from 10\.0 to 4\.0\s+0\.0 comes from impressions and \u22126\.0 from click rate\.")
        self.assertRegex(got, r"Spring update: 2024-01-20 to 2024-01-25\s+That's timing and doesn't show a cause"); self.assertLess(got.index("from click rate"), got.index("Spring update"))

    def test_an_update_can_be_marked_on_the_chart(self):
        window = {"WDT_UPDATES": [{"name": "Spring update", "start": "2024-02-01", "end": "2024-02-05"}, {"name": "Too late", "start": "2025-02-01", "end": "2025-02-05"}]}
        shown, marked = self.use("updates", {"paste": days(60, lambda n: 5)}, {"click": "Spring update 2024-02-01"}, window=window)
        self.assertNotIn("Marked:", shown["shows"]); self.assertIn("Marked: Spring update, 2024-02-01 to 2024-02-05.", marked["shows"])
        self.assertNotIn("Too late", shown["shows"]); self.assertEqual(shown["shows"].count("Dates show overlap. Check affected pages and queries before attributing the change to an update."), 1); self.assertNotIn("proof", shown["shows"]); self.assertIn("no other update close", shown["shows"])

    def test_competing_pages_are_something_to_review(self):
        got = self.use("competing", {"paste": self.TOOLS["competing"][0]})[0]["shows"]
        self.assertIn("Searches to review", got); self.assertIn("Two pages in the results don't prove any harm", got); self.assertRegex(got, r"60%\s+/a/\s+https://www\.example\.com/a/.*40%\s+/b/")

    def test_rows_without_a_name_are_counted_on_the_page(self):
        rows = "Query,Page,Clicks,Impressions,Position\nboots,https://www.example.com/a,3,90,4\nboots,,1,10,6\n"
        got = self.use("competing", {"paste": rows, "hear": 1}, {"paste": rows.replace(",,", ",https://www.example.com/b,")})
        self.assertIn("1 row has no search or page and is left out, with 1 click and 10 impressions.", got[0]["shows"]); self.assertIn("No search with 100 impressions", got[0]["shows"])
        self.assertNotIn("left out", got[1]["shows"]); self.assertRegex(got[1]["shows"], r"90%\s+/a.*10%\s+/b")
        blank = self.QUERIES + ",7,800,2\n"
        for tool in ("analyser", "curve", "brand", "group"):
            first = self.TOOLS[tool][1]
            self.assertIn("1 row has no search and is left out, with 7 clicks and 800 impressions.", self.use(tool, *first, {"paste": blank})[-1]["shows"], tool)
            self.assertNotIn("has no search and", self.use(tool, *first, {"paste": self.QUERIES})[-1]["shows"], tool)
        move = self.use("migration", {"paste": self.PAGES}, {"paste": self.PAGES + ",5,50,3\n", "from": 1}, {"type": [2, "https://www.example.com/a/,https://www.example.com/b/"]})[-1]["shows"]
        self.assertIn("1 row of the later file has no page and is left out, with 5 clicks", move)

    def test_a_fading_page_has_its_periods_and_a_status(self):
        rows = "page,date,clicks,impressions\n" + "".join(f"https://www.example.com/a/,{dt.date(2024, 1, 1) + dt.timedelta(n)},{20 if n < 200 else 5},100\n" for n in range(420))
        got = self.use("decay", {"paste": rows})[0]["shows"]
        self.assertIn("status", got); self.assertIn("clicks a day from 2024-12-02 to 2025-02-23", got); self.assertRegex(got, r"/a/\s+https://www\.example\.com/a/\s+2024-\d\d-\d\d to 2024-\d\d-\d\d\s+20\.0\s+5\.0\s+\u221275%")
        peak = ask("(({ rows, latest }) => [rows[0].peak, latest])(M.decay(read(given)))", rows)["out"]
        for first, last in peak:
            self.assertEqual((dt.date.fromisoformat(last) - dt.date.fromisoformat(first)).days, 83)

    def test_a_gap_in_the_blocks_is_named(self):
        rows = lambda gone: "page,date,clicks,impressions\n" + "".join(f"https://www.example.com/a,{dt.date(2026, 1, 1) + dt.timedelta(n)},{100 if n < 84 else 20},1000\n" for n in range(224) if n not in gone)
        late, early, full = self.use("decay", {"paste": rows(range(140, 168))}, {"paste": rows([*range(84, 112), 200])}, {"paste": rows(())})
        self.assertIn("there's no verdict", late["shows"]); self.assertNotIn("80%", late["shows"])
        self.assertIn("2026-03-26 to 2026-04-22 has data on 0 of its 28 days", early["shows"]); self.assertIn("83 of 84 days available", early["shows"]); self.assertIn("\u221280%", early["shows"])
        self.assertNotIn("of its 28 days", full["shows"]); self.assertNotIn("days available", full["shows"]); self.assertIn("\u221280%", full["shows"])

    def test_the_text_about_seasons_claims_no_certainty(self):
        wave = lambda n: 50 + 40 * ((dt.date(2024, 1, 1) + dt.timedelta(n)).month in (5, 6, 7))
        same, other = self.use("seasons", {"paste": days(731, wave)}, {"paste": days(731, lambda n: wave(n) if n < 366 else 140 - wave(n))})
        self.assertRegex(same["shows"], r"Similar monthly patterns in both years\s+Repeated campaigns can produce this too\."); self.assertIn("Monthly patterns differed across the two years", other["shows"])
        for one in (same, other):
            self.assertNotIn("to be sure", one["shows"])

    def test_years_without_an_answer_say_so(self):
        flat, none, half, gap = self.use("seasons", {"paste": days(731, lambda n: 10)}, {"paste": days(731, lambda n: 0)}, {"paste": days(731, lambda n: 0 if n < 366 else 10 + n % 31)},
                                         {"paste": "".join(row for row in days(762, lambda n: 5 + n % 200).splitlines(True) if not row.startswith("2025-01"))})
        for one in (flat, none, half, gap):
            self.assertNotIn("Monthly patterns differed", one["shows"])
        self.assertIn("Clicks were flat in both years. No seasonal variation detected.", flat["shows"]); self.assertIn("Each month", flat["shows"])
        self.assertIn("No clicks in either year. A seasonal comparison needs clicks in both years.", none["shows"]); self.assertIn("January 2025 has data on 0 of its 31 days", gap["shows"])
        for one in (none, gap):
            self.assertNotIn("Each month", one["shows"]); self.assertEqual(one["paths"], [])
        self.assertIn("No clicks from 2024-01 to 2024-12", half["shows"]); self.assertRegex(half["shows"], r"January\s+no clicks to compare\s+\d+%")

    def test_an_address_is_short_unless_the_host_matters(self):
        moves = "https://www.example.com/a/,https://www.example.com/b/"
        got = self.use("migration", {"paste": self.PAGES}, {"paste": self.PAGES, "from": 1}, {"type": [2, moves]}, {"type": [2, moves + "\nhttps://www.example.com/x/,https://shop.example.com/b/"]})[2:]
        self.assertRegex(got[0]["shows"], r"to check\s+/b/\s+https://www\.example\.com/b/"); self.assertRegex(got[0]["shows"], r"14%\s+100%\s+Download new pages")          # nothing to check, and no word about it
        self.assertNotRegex(got[1]["shows"], r"\s/b/\s"); self.assertRegex(got[1]["shows"], r"\d+% moved to the new address and \d+% kept at both addresses\s+The pages you moved had")

    def test_the_regex_can_be_copied(self):
        page = PAGE.replace("const [measure, tools", "let copied = ''; Object.defineProperty(globalThis, 'navigator', { value: { clipboard: { writeText: async (text) => { copied = text; } } } });\nconst [measure, tools").replace("shows: root.query", "copied, shows: root.query")
        done = subprocess.run([NODE, "-e", page, str(SITE / "measure.js"), str(SITE / "tools.js"), "regex", json.dumps([{"type": [0, "c++"]}, {"click": "Copy regex", "hear": 1}])], capture_output=True, text=True, encoding="utf-8", timeout=60)
        got = json.loads(done.stdout)[1]
        self.assertEqual((got["copied"], got["live"]), (r"(^|[^\p{L}\p{M}\p{N}_])(c\+\+)([^\p{L}\p{M}\p{N}_]|$)", "Copied."))

    def test_the_lists_of_tools_have_every_tool(self):
        """ENH-465, ENH-470: links to all tools at the top, and what each one needs next to it."""
        for name in ("calculators", "file-tools"):
            text = (SITE / "tools" / f"{name}.md").read_text(encoding="utf-8")
            top, tools = text[:text.index("\n## ")], re.split(r"\n## ", text)[1:-1]
            self.assertEqual(re.findall(r"\]\(#([\w-]+)\)", top), [re.sub(r"\W+", "-", tool.split("\n")[0].lower()) for tool in tools])
            for tool in tools:
                self.assertEqual(tool.count("data-tool="), 1)
                if name == "file-tools":
                    self.assertRegex(tool, r"It needs .*[Ff]irst row (of the files )?(looks )?like|with a first row like".replace(".*", "[\\s\\S]*"))

    def test_an_answer_waits_while_somebody_types(self):
        half, done = self.use("analyser", {"paste": self.QUERIES}, {"half": [0, "ten"]}, {"type": [0, "tent 1"]})[1:]
        self.assertTrue(half["busy"]); self.assertFalse(done["busy"])

    def test_typed_searches_and_a_file_take_turns(self):
        words = {"type": [0, "red kite\nblue kite\nbig kite"]}
        typed, empty, file, again, erased, refused = self.use("group", {"click": "Type them in"}, words, {"click": "From a file"}, {"paste": self.QUERIES}, {"click": "Type them in"}, {"click": "From a file"}, {"paste": "a,b\n1,2\n"})[1:]
        self.assertEqual(empty["shows"], "")
        self.assertIn("kite", typed["shows"]); self.assertIn("kite", again["shows"])
        for one in (file, erased):
            self.assertIn("tent", one["shows"]); self.assertNotIn("kite", one["shows"])
        self.assertEqual(refused["shows"], "")

    def test_the_example_brings_its_own_brand_and_takes_it_away_again(self):
        given = {"WDT_EXAMPLES": {"queries": self.QUERIES.replace("tent 1,", "fernway,")}, "WDT_BRAND": "fernway"}
        for tool, box in (("brand", 0), ("curve", 2), ("analyser", 0)):
            shown, own = self.use(tool, {"example": 1}, {"paste": self.QUERIES}, window=given)
            self.assertEqual((shown["boxes"][box], own["boxes"][box] or ""), ("fernway", ""), tool); self.assertTrue(shown["shows"])
        self.assertEqual(self.use("brand", {"example": 1}, {"type": [0, "mine"]}, {"paste": self.QUERIES}, window=given)[-1]["boxes"][0], "mine")

    def test_the_text_says_which_days_were_compared(self):
        head = "Date,Last 28 days Clicks,Previous 28 days Clicks,Last 28 days Impressions,Previous 28 days Impressions\n"
        text = head + "".join(f"{dt.date(2026, 10, 1) + dt.timedelta(n)},{100 if n < 14 else 50},{100 if n < 14 else ''},1000,{1000 if n < 14 else ''}\n" for n in range(28))
        got = self.use("drop", {"paste": text})[0]["shows"]
        self.assertIn("14 days of the later period, from 2026-10-01 to 2026-10-14", got); self.assertIn("14 later days from 2026-10-01 on are left out, because one of the periods has no data there", got)
        blank = head + "".join(f"{dt.date(2026, 10, 1) + dt.timedelta(n)},,5,,100\n" for n in range(28))
        self.assertIn("None of the days in this period have data", self.use("updates", {"paste": blank}, window={"WDT_UPDATES": [{"name": "x", "start": "2026-10-02", "end": "2026-10-03"}]})[0]["shows"])

    def test_files_and_rows_that_are_left_out_are_named(self):
        got = self.use("significance", {"files": {"Dates.csv": days(60, lambda n: 5) + "soon,1,2,3\n", "Notes.csv": "a,b\n1,2\n", "Filters.csv": "Filter,Value\nDate,x\n"}})[0]
        self.assertIn("Dates.csv (60 rows, 1 row left out: 1 with a date that can't be read, such as soon)", got["says"][0])
        self.assertIn("Not read: Notes.csv:", got["says"][0]); self.assertNotIn("Filters", got["says"][0]); self.assertIn("clicks", got["shows"])

    def test_the_calculator_shows_the_impressions_of_the_days_it_compares(self):
        text = "Date,Current clicks,Previous clicks,Current impressions,Previous impressions\n" + "".join(f"2026-11-{n + 1:02},1,1,{1000 if n < 2 else 100},100\n" for n in range(30))
        for asked, got in zip((28, 7, 14), self.use("significance", {"paste": text}, {"type": [0, "7"]}, {"type": [0, "14"]})):
            self.assertRegex(got["shows"], r"impressions\s+100\.0\s+100\.0\s+0\.0"); self.assertIn(f"compares {asked} days of the later period", got["shows"])
            self.assertNotIn("Mondays are only compared", got["shows"])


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

    def test_the_sum_of_positions_in_the_bulk_export_is_turned_into_an_average(self):
        for head in ("sum_position", "sum_top_position"):
            rows = self.out("read(given).rows.map((row) => row.position)", f"data_date,query,impressions,clicks,{head}\n2026-01-01,a,10,5,45\n2026-01-01,b,10,5,0\n2026-01-01,c,10,5,\n2026-01-01,d,10,5,-4\n")
            self.assertEqual(rows, [5.5, 1, None, None], head)
        self.assertEqual(self.out("read(given).rows[0].position", "Top queries,Clicks,Impressions,Average position\na,5,10,45\n"), 45)

    def test_a_backslash_with_a_digit_is_text_and_a_backreference_is_still_refused(self):
        self.assertEqual(self.out(r"['a \\1 b', 'a 1 b'].map((one) => M.toRegex(M.writeRegex(['\\1'], true)).test(one))"), [True, False])
        self.assertEqual(self.out(r"M.toRegex('\\(?a').test('(a')"), True)
        for bad in (r"(a)\\1", r"(?=a)", r"\\\\\\1"):
            self.refused("lookarounds or backreferences", f"M.toRegex('{bad}')")

    def test_a_message_names_the_row_of_the_spreadsheet_after_empty_lines(self):
        self.assertIn("row 5: ", self.out("read(given).left[0].first", "Top queries,Clicks,Impressions,Position\nboots,1,10,3\n\n,,,\nhats,15,10,4\n"))
        self.assertIn("row 4: ", self.out("read(given).unplaced.first", "Top queries,Clicks,Impressions,Position\nboots,1,10,3\n\nhats,1,10,-4\n"))
        self.assertEqual(self.out("M.movesOf(given).left", "https://example.com/a,https://example.com/b\n\nnope/,x\n"), [3])

    def test_the_name_of_a_day_or_a_week_number_next_to_the_date_is_not_a_second_date(self):
        for head, cell in (("Date,Day", "2026-01-01,Thursday"), ("Week,Date", "1,2026-01-01")):
            self.assertEqual(self.out("read(given).rows[0].date", f"{head},Clicks,Impressions\n{cell},5,10\n"), "2026-01-01")
        self.refused("2 columns for the date", "read(given)", "Date,Week start,Clicks,Impressions\n2026-01-01,2025-12-29,5,10\n")

    def test_a_position_column_without_any_values_is_no_position(self):
        self.assertEqual(self.out("given.map((one) => read(one).positions)", ["Top queries,Clicks,Impressions,Position\na,1,100,\n", "Top queries,Clicks,Impressions,Position\na,1,100,\nb,1,100,4\n"]), [False, True])

    def test_three_blocks_that_run_into_the_latest_ones_are_no_earlier_peak(self):
        """Weeks 5 to 8 are missing. The only three blocks in a row end in the first of the latest three, so nothing can be compared."""
        days = [n for n in range(196) if not 28 <= n < 56]
        rows = "".join(f"2026-{(d := dt.date(2026, 1, 1) + dt.timedelta(n)):%m-%d},https://example.com/a,{100 if n < 112 else 20},1000\n" for n in days)
        self.refused("before the latest three", "M.decay(read(given))", "Date,Page,Clicks,Impressions\n" + rows)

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

    def test_a_date_has_to_exist(self):
        got = self.out("read(given)", "Date,Clicks,Impressions\n2026-02-28,1,10\n2026-02-30,1,10\n2026-13-01,1,10\n2024-02-29,1,10\n")
        self.assertEqual(([row["date"] for row in got["rows"]], got["skipped"]), (["2026-02-28", "2024-02-29"], 2))

    def test_the_position_does_not_depend_on_the_order_of_the_rows(self):
        rows = ["boots,US,1,100,2", "boots,GB,1,900,", "boots,CA,1,100,8"]
        for some in (rows, rows[::-1], [rows[1], rows[0], rows[2]], [rows[0], rows[2], rows[1]]):
            got = self.out("M.pick([{ table: read(given) }], \"query\").rows[0]", "query,country,clicks,impressions,position\n" + "\n".join(some))
            self.assertEqual((got["impressions"], got["placed"]), (1100, 200)); self.assertAlmostEqual(got["position"], 5)

    def test_the_averages_are_the_ones_that_are_tested(self):
        # Every day the same for its weekday, and two Sundays gone from the earlier period: nothing changed.
        text = "Date,Clicks,Impressions\n" + "".join(f"{day},{10 if day.weekday() == 6 else 100},1000\n" for n in range(28) if (day := dt.date(2026, 11, 2) + dt.timedelta(n)) not in (dt.date(2026, 11, 8),))
        got = self.out("M.drop(read(given), 14)", text)
        self.assertEqual((got["days"], got["change"]), ([13, 14], 0)); self.assertEqual(got["clicks"][0], got["clicks"][1])

    def test_an_escaped_slash_is_not_a_slash(self):
        code = "M.migration(read(given[0]), read(given[1]), [['https://a.com/x%2fy', 'https://a.com/new']], [1, 1]).rows[0]"
        got = self.out(code, ["page,clicks,impressions\nhttps://a.com/x/y,70,100\nhttps://a.com/x%2Fy,10,100\n", "page,clicks,impressions\nhttps://a.com/new,10,100\n"])
        self.assertEqual((got["was"], got["now"]), (10, 10))
        same = "(([a, b]) => { try { return M.migration(read('page,clicks,impressions\\n' + a + ',1,1\\n'), read('page,clicks,impressions\\n' + a + ',1,1\\n'), [[a, b]], [1, 1]).rows.length === 0; } catch (error) { return /apart from http/.test(error.message); } })(given)"
        for one, two in (("%26", "&"), ("%3d", "="), ("%2B", "+"), ("%3F", "?"), ("%252F", "%2F"), ("%25", "%2525"), ("%2f", "%2F"), ("%C3%A9", "é"), ("%c3%a9", "%C3%A9"), ("/", "//"), ("/?q=1", "?q=1"), ("?", ""), (":443/", "/"), ("?q=/", "?q=")):
            pair = [f"https://a.com{part}" if one[:1] in "/?:" else f"https://a.com/x{part}y" for part in (one, two)]
            self.assertEqual(self.out(same, pair), lists.url_key(pair[0]) == lists.url_key(pair[1]), (one, two))

    def test_other_files_are_refused(self):
        self.refused("isn't a Search Console export", "read(given)", "name,price\nchair,3\n")
        self.refused("no rows", "read(given)", "Top queries,Clicks,Impressions,CTR,Position\n")

    def test_rows_that_cannot_be_right_are_left_out_and_counted(self):
        got = self.out("read(given)", "query,clicks,impressions\na,5,10\nb,11,10\nc,-,10\n")
        self.assertEqual((len(got["rows"]), got["skipped"]), (1, 2))

    def test_both_periods_get_the_same_check(self):
        heads = "Query,Current clicks,Previous clicks,Current impressions,Previous impressions\n"
        got = self.out("read(given)", heads + "boots,10,invalid,100,100\nshoes,10,250,100,100\nhats,5,-,50,-\ntent,,8,,80\nrope,5,-,50,100\nsock,1,1,10,10\n")
        self.assertEqual({row["query"]: (row["clicks"], row["before"]["clicks"]) for row in got["rows"]}, {"hats": (5, 0), "tent": (0, 8), "sock": (1, 1)})
        self.assertEqual((got["skipped"], got["left"]), (3, [{"why": "a number that can't be read", "rows": 2, "first": "boots, row 2: Previous clicks is invalid"}, {"why": "more clicks than impressions", "rows": 1, "first": "shoes, row 3: 250 clicks and 100 impressions"}]))
        for heads in ("Query,Current clicks,Previous clicks,Impressions\n", "Query,Clicks,Current impressions,Previous impressions\n"):
            self.refused("Export both for the two periods", "read(given)", heads + "boots,1,2,3\n")

    def test_the_heading_says_which_period_a_column_is(self):
        """BUG-1353: the first column of clicks was always the later period, so a file the other way round turned a gain into a loss."""
        names, values = ("clicks", "impressions", "ctr", "position"), {("now", "clicks"): 20, ("now", "impressions"): 200, ("now", "ctr"): "10%", ("now", "position"): 3, ("before", "clicks"): 10, ("before", "impressions"): 100, ("before", "ctr"): "10%", ("before", "position"): 5}
        rng, columns = random.Random(5), list(values)
        for now, before in (("Current", "Previous"), ("Last 28 days", "Previous 28 days"), ("Last 3 months", "Same period last year"), ("2026-10-29 - 2026-11-25", "2026-10-01 - 2026-10-28"), ("10/29/26 - 11/25/26", "10/1/26 - 10/28/26"),
                            ("29/10/2026 - 25/11/2026", "01/10/2026 - 28/10/2026"), ("Oct 29, 2026 - Nov 25, 2026", "Oct 1, 2026 - Oct 28, 2026"), ("29 Oct 2026", "1 Oct 2026"), ("2026", "2025"), ("This month", "Last month"), ("After", "Before"), ("", "Previous")):
            for turn in range(6):
                order = columns if not turn else rng.sample(columns, len(columns))
                heads = ['"' + f"{now if when == 'now' else before} {name}".strip() + '"' for when, name in order]
                row = self.out("read(given).rows[0]", f"Top queries,{','.join(heads)}\nboots,{','.join(str(values[one]) for one in order)}\n")
                self.assertEqual((row["clicks"], row["impressions"], row["position"], row["before"]), (20, 200, 3, {"clicks": 10, "impressions": 100, "position": 5}), heads)
        self.assertEqual(len(names), 4)

    def test_dates_that_can_be_read_two_ways_keep_the_order_of_search_console(self):
        got = self.out("read(given)", "Top queries,3/4/26 Clicks,4/3/26 Clicks,3/4/26 Impressions,4/3/26 Impressions\nboots,20,10,200,100\n")
        self.assertEqual((got["rows"][0]["clicks"], got["rows"][0]["before"]["clicks"], got["names"], got["unsure"]), (20, 10, ["3/4/26", "4/3/26"], True))
        self.assertFalse(self.out("read(given)", "Top queries,Current clicks,Previous clicks,Current impressions,Previous impressions\nboots,20,10,200,100\n")["unsure"])

    def test_dates_are_read_in_headings_that_are_not_in_english(self):
        head = lambda a, b: "H\u00e4ufigste Suchanfragen," + ",".join(f"{when} {name}" for name in ("Klicks", "Impressionen", "CTR", "Position") for when in (a, b)) + "\n"
        code = "(({ rows: [one], unsure, names }) => [one.clicks, one.before.clicks, one.impressions, one.position, unsure, names])(read(given))"
        row = "tent,20,10,200,100,10%,10%,3,4\n"
        october, november = "04.10.26 - 31.10.26", "01.11.26 - 28.11.26"
        self.assertEqual(self.out(code, head(october, november) + row), [10, 20, 100, 4, False, [november, october]])
        self.assertEqual(self.out(code, head(november, october) + row), [20, 10, 200, 3, False, [november, october]])
        self.assertEqual(self.out(code, head("2025", "2026") + row)[:2], [10, 20])
        self.assertEqual(self.out(code, head("Letzte", "Vorherige") + row), [20, 10, 200, 3, True, ["", ""]])
        for later, earlier in (("Dez. 2026", "Nov. 2026"), ("Mai 2026", "April 2026"), ("Okt. 2026", "Sept. 2026"), ("d\u00e9c. 2026", "nov. 2026"), ("1. Dez. 2026 - 28. Dez. 2026", "3. Nov. 2026 - 30. Nov. 2026")):
            self.assertEqual(self.out(code, head(later, earlier) + row), [20, 10, 200, 3, True, ["", ""]], later)              # the month isn't known, so the order of the file stays and the page says so
        self.assertEqual(self.out(code, head("Dez. 2025", "Jan. 2026") + row)[:2] + self.out(code, head("Dez. 2025", "Dez. 2026") + row)[:2], [10, 20, 10, 20])
        for late, early in (("26/11/1 - 26/11/28", "26/10/4 - 26/10/31"), ("26/11/01 - 26/11/28", "26/10/04 - 26/10/31"), ("01.11.26 - 28.11.26", "04.10.26 - 31.10.26"), ("11/1/26 - 11/28/26", "10/4/26 - 10/31/26"), ("2026/11/01 - 2026/11/28", "2026/10/04 - 2026/10/31")):
            for pair, clicks in (((late, early), [20, 10]), ((early, late), [10, 20])):
                got = self.out(code, head(*pair) + row)
                self.assertEqual((got[:2], got[4]), (clicks, False), pair)
        english = lambda a, b: f"query,{a} clicks,{b} clicks,{a} impressions,{b} impressions\ntent,20,10,200,100\n"
        self.assertIn("I can't tell which column", ask("read(given)", english("Mai 2026", "Apr 2026"))["error"])
        self.assertIn("don't name the same two periods", ask("read(given)", (head(october, november) + row).replace(f"{october} Impr", "X Impr"))["error"])

    def test_periods_that_cannot_be_told_apart_are_refused(self):
        for heads in ("Period A clicks,Period B clicks,Period A impressions,Period B impressions", "Clicks,Clicks,Impressions,Impressions", "Current clicks,Previous clicks,2026 impressions,2025 impressions",
                      "Current clicks,Previous clicks,Current impressions,Previous impressions,Position", "Current clicks,Previous clicks,Current impressions,Previous impressions,May position,June position"):
            self.refused("Current clicks, Previous clicks, Current impressions, Previous impressions", "read(given)", f"Top queries,{heads}\nboots,10,20,100,200,3,4\n")

    def test_a_number_of_clicks_is_a_whole_number(self):
        """BUG-1354: 10% was 0.1 clicks, 1.5 was 1.5 and 12 34 was 1,234."""
        for good, value in (("1,234", 1234), ("1.234", 1234), ("1 234", 1234), ("1\u202f234\u202f567", 1234567), ("1'234", 1234), ("1234", 1234), ("5.0", 5), ("1,234.00", 1234), ("0", 0), (" 7 ", 7), ("1.2e3", 1200)):
            self.assertEqual(self.out("read(given).rows[0].clicks", f'query,clicks,impressions\nboots,"{good}",5000000\n'), value, good)
        for bad in ("10%", "1.5", "1,5", "12 34", "1 2345", "1234 567", "1e309", "-5", "9007199254740993", "£4", "abc", "1.2e0"):
            got = self.out("read(given)", f'Top queries,Clicks,Impressions,Position\nboots,"{bad}",5000,4\nsocks,3,100,6\n')
            self.assertEqual(([row["query"] for row in got["rows"]], got["left"]), (["socks"], [{"why": "a number that can't be read", "rows": 1, "first": f"boots, row 2: Clicks is {bad}"}]), bad)
        self.refused("boots, row 2: Clicks is 10%", "read(given)", "Top queries,Clicks,Impressions,Position\nboots,10%,100,4\nsocks,1.5,100,6\nhats,12 34,2000,8\n")
        self.assertEqual(self.out("['12 34', '1 234.5', '12 %', '1 2'].map(M.number)"), [None, 1234.5, .12, None])

    def test_two_columns_for_the_same_thing_are_refused(self):
        """BUG-1371: the first one was taken without a word, so the clicks depended on the order of the columns."""
        for heads, row, words in (("Top queries,Top queries", "boots,shoes", "2 columns for the search: column 1 (Top queries) and column 2 (Top queries)"), ("Query,Keyword", "boots,shoes", "column 1 (Query) and column 2 (Keyword)"),
                                  ("Page,Query,URL", "https://www.example.com/a,boots,https://www.example.com/b", "2 columns for the page: column 1 (Page) and column 3 (URL)"), ("Date,Day", "2026-11-01,2026-11-02", "for the date"), ("Device,Devices", "MOBILE,DESKTOP", "for the device"), ("Country,Countries", "fra,gbr", "for the country")):
            self.refused(words, "read(given)", f"{heads},Clicks,Impressions,Position\n{row},20,100,1\n")
        self.refused("2 columns for the position and only one for clicks", "read(given)", "Query,Clicks,Impressions,Position,Average position\nboots,20,100,1,9\n")
        got = self.out("read(given)", "Query,Page,Date,Device,Country,Clicks,Impressions,Position\nboots,https://www.example.com/a,2026-11-01,MOBILE,gbr,20,100,1\n")
        self.assertEqual((got["parts"], got["rows"][0]["query"], got["rows"][0]["page"]), (["query", "page", "date", "device", "country"], "boots", "https://www.example.com/a"))

    def test_a_position_that_cannot_be_right_is_unknown(self):
        """BUG-1372: 10% was position 0.1, and -2 and infinity were fine too."""
        head = "Top queries,Clicks,Impressions,Position\n"
        for bad in ("10%", "-2", "0", "0.9", "1e309", "abc", "1,2,3"):
            got = self.out("read(given)", f'{head}boots,20,100,"{bad}"\nsocks,3,100,6\n')
            self.assertEqual([(row["query"], row["clicks"], row["position"]) for row in got["rows"]], [("boots", 20, None), ("socks", 3, 6)], bad)
            self.assertEqual((got["skipped"], got["unplaced"]), (0, {"rows": 1, "first": f"boots, row 2: Position is {bad}"}))
            self.assertEqual([row["position"] for row in self.out("M.curve(read(given).rows)", f'{head}boots,20,100,"{bad}"\nsocks,3,100,6\n')], [6], bad)
        for good, value in (("1", 1), ("1.0", 1), ("3.2", 3.2), ("3,2", 3.2), ("3,125", 3.125), ("1.000", 1), ("47.35", 47.35), ("", None), ("-", None)):
            got = self.out("read(given)", f'{head}boots,20,100,"{good}"\n')
            self.assertEqual((got["rows"][0]["position"], got["unplaced"]["rows"]), (value, 0), good)
        self.assertEqual(self.out("read(given).unplaced.rows", head + "boots,0,0,0\n"), 0)              # it wasn't shown, so there's no position to have
        both = "Query,Current clicks,Previous clicks,Current impressions,Previous impressions,Current position,Previous position\nboots,20,10,200,100,4,-5\n"
        got = self.out("read(given)", both)
        self.assertEqual((got["rows"][0]["position"], got["rows"][0]["before"]["position"], got["unplaced"]["first"]), (4, None, "boots, row 2: Previous position is -5"))

    def test_a_day_without_a_position_is_not_at_position_one(self):
        rows = "Date,Clicks,Impressions,Position\n2026-11-01,1,100,\n2026-11-02,1,100,5\n"
        self.assertEqual([row["position"] for row in self.out("M.daily(read(given))", rows)], [None, 5])

    def test_the_mean_of_seven_days(self):
        rows = [{"date": str(dt.date(2026, 2, 25) + dt.timedelta(n)), "clicks": n} for n in range(12) if n != 2]
        self.assertEqual(self.out("M.weekly(given)", rows), [None] * 9 + [6, 7, 8])                # 3 to 9 are the first seven days in a row
        self.assertEqual(len(self.out("M.calendar(given)", rows)), 12)
        self.refused("one of them can't be right", "M.calendar(given)", [{"date": "0202-11-01"}, {"date": "2026-11-01"}])

    def test_signs_between_thousands_have_to_be_in_the_right_place(self):
        """BUG-1373: 12,34.00 was 1,234."""
        for text, value in (("1,234.00", 1234), ("1.234,00", 1234), ("1,234,567.5", 1234567.5), ("1.234.567,5", 1234567.5), ("-1,234.5", -1234.5), ("1,234.5%", 12.345), ("0,123", .123), ("1,000", 1000),
                            ("12,34.00", None), ("12.34,00", None), ("1,2345.0", None), ("1.234,567.8", None), ("1,234.567,8", None), ("0,123.5", None), ("1234,567.8", None), ("1,234.", None), ("1e309", None)):
            self.assertEqual(self.out("M.number(given)", text), value, text)
        head = "Top queries,Clicks,Impressions,Position\n"
        for text, clicks in (("1,234.00", 1234), ("1.234,00", 1234), ("1.000", 1000), ("1,000", 1000)):
            self.assertEqual(self.out("read(given).rows[0].clicks", f'{head}boots,"{text}",2000,5\n'), clicks, text)
        for text in ("12,34.00", "12.34,00", "0.123"):
            self.refused(f"boots, row 2: Clicks is {text}", "read(given)", f'{head}boots,"{text}",2000,5\n')

    def test_a_week_is_a_date(self):
        for head in ("week_start", "Week start", "Week", "data_date", "date"):
            self.assertEqual(self.out("read(given).parts", f"{head},Page,Clicks,Impressions\n2026-11-01,https://example.com/,10,100\n"), ["page", "date"], head)

    def test_weeks_are_not_read_as_days(self):
        weeks = "week_start,clicks,impressions\n" + "".join(f"{dt.date(2024, 1, 1) + dt.timedelta(7 * n)},70,1000\n" for n in range(120))
        pages = "page," + weeks.replace("\n2", "\nhttps://e.com/,2")
        for code, given in (("M.drop(read(given))", weeks), ("M.daily(read(given))", weeks), ("M.seasons(read(given))", weeks), ("M.decay(read(given))", pages)):
            self.assertIn("a row for each week or month", ask(code, given)["error"], code)
        gaps = "date,clicks,impressions\n2026-11-01,1,2\n2026-11-02,1,2\n2026-11-20,1,2\n"
        self.assertEqual(self.out("M.daily(read(given)).length", gaps), 3)

    def test_a_file_with_two_periods_uses_its_own(self):
        one, two = "query,clicks,impressions\nboots,60,200\n", "query,current clicks,previous clicks,current impressions,previous impressions\nboots,20,10,200,100\n"
        code = "(({ from, why, rows }) => [from, why || '', rows && rows[0].before.clicks])(M.comparison(read(given[0]), given[1] ? [{ name: 'e.csv', table: read(given[1]) }] : [], 'query'))"
        self.assertEqual(self.out(code, [two, one])[::2], ["own", 10]); self.assertEqual(self.out(code, [one, one])[::2], ["earlier", 60])
        self.assertEqual(self.out(code, [one, None]), ["none", "", None]); self.assertEqual(self.out(code, [two, None])[::2], ["own", 10])
        wrong = self.out(code, [one, "page,clicks,impressions\nhttps://e.com/,1,2\n"])
        self.assertEqual(wrong[0], "none"); self.assertIn("None of these files has a column for the query", wrong[1])

    def test_what_is_typed_in_has_to_be_a_number(self):
        """BUG-1356: an empty box counted as 0 and 1.5 clicks was fine."""
        self.assertEqual(self.out("[M.amount('0', 'Clicks now'), M.amount('2.5', 'Low CTR', { whole: false })]"), [0, 2.5])
        self.refused("Fill in Clicks now", "M.amount(' ', 'Clicks now')"); self.refused("Clicks now has to be a whole number", "M.amount('1.5', 'Clicks now')")
        for text in ("0", "0.9", "21"):
            self.refused("Position has to be from 1 to 20", f"M.amount('{text}', 'Position', {{ whole: false, least: 1, most: 20 }})")

    def test_the_lines_of_a_map_say_what_is_wrong(self):
        self.refused("Row 1 needs two full URLs starting with https:// or http://", "M.movesOf(given)", "/a,/b\n")
        self.refused("Row 1 needs", "M.movesOf(given)", "https://e.com/a\n")
        got = self.out("M.movesOf(given)", "old,new\nhttps://e.com/a,https://e.com/b\n/c,https://e.com/d\nHTTPS://e.com/e , https://e.com/f\n")
        self.assertEqual((got["list"], got["left"]), ([["https://e.com/a", "https://e.com/b"], ["HTTPS://e.com/e", "https://e.com/f"]], [3]))

    def test_the_days_used_are_explained(self):
        for asked, held, words in ((30, 483, "Using 28 days in each period and not 30, because only whole weeks are compared"), (364, 483, "Using 238 days in each period and not 364. This file has 483 days"), (28, 483, "Using 28 days in each period. This file has 483 days")):
            got = self.out("M.daysNote(M.drop(read(given[0]), given[1]), given[1])", [days(held, lambda n: 5 + n % 3), asked])
            self.assertIn(words, got)

    def test_a_day_without_data_is_not_a_day_without_clicks(self):
        heads = "Date,Last 28 days Clicks,Previous 28 days Clicks,Last 28 days Impressions,Previous 28 days Impressions\n"
        def both(count, later=lambda n: True, earlier=lambda n: True, blank="", value=lambda n: 100):
            side = lambda there, n: (value(n), 1000) if there(n) else (blank, blank)
            return heads + "".join("{},{},{},{},{}\n".format(dt.date(2026, 10, 1) + dt.timedelta(n), *[one[k] for k in (0, 1) for one in (side(later, n), side(earlier, n))]) for n in range(count))
        for text, asked, held in ((both(28, earlier=lambda n: n < 14), 28, 14), (both(28, later=lambda n: n < 25), 28, 21), (both(28, later=lambda n: n < 25), 7, 7), (both(31, earlier=lambda n: n < 30, blank="-"), 28, 28),
                                  (both(31, earlier=lambda n: n < 30, blank="-"), 7, 7), (both(28, earlier=lambda n: n not in (8, 20)), 28, 26)):
            got = self.out("M.drop(read(given[0]), given[1])", [text, asked])
            self.assertEqual((got["clicks"], got["shown"], got["days"], got["verdict"]), ([100, 100], [1000, 1000], [held, held], "no clear change"))
        self.assertEqual(self.out("M.drop(read(given)).gap", both(31, earlier=lambda n: n < 30)), 30)                       # October next to September
        self.refused("None of the days in the earlier period have data", "M.drop(read(given))", both(28, earlier=lambda n: False))
        self.assertEqual(self.out("M.moved(read(given).rows).lost.length", "Query,Last 28 days Clicks,Previous 28 days Clicks,Last 28 days Impressions,Previous 28 days Impressions\ntent,,8,,80\n"), 1)
        # a week with quiet weekends, and the first or last row gone: the weekdays still have to match, or the 20% fall drowns
        rows = [f"{dt.date(2026, 10, 1) + dt.timedelta(n)},{(8 if n % 7 in (2, 3) else 80) + n % 3},{(10 if n % 7 in (2, 3) else 100) + n % 2},1000,1000\n" for n in range(28)]
        for some in (rows, rows[1:], rows[:-1]):
            self.assertEqual(self.out("(({verdict, gap, length}) => [verdict, gap, length])(M.drop(read(given)))", heads + "".join(some)), ["more than normal day-to-day variation", 28, 28])

    def test_the_distance_between_two_periods_when_days_are_missing(self):
        """BUG-1306: the ends of a period can be missing at any length, and a real period can be 34 days long."""
        def file(length, start=dt.date(2026, 3, 2), names=("Current", "Previous"), gone=(), quiet=.3, apart=None):
            def value(day, more, n):
                return round(1000 * more * (quiet if day.weekday() > 4 else 1)) + 7 * n % 11
            heads = "Date," + ",".join(f"{name} {what}" for what in ("clicks", "impressions") for name in names) + "\n"
            days = [start + dt.timedelta(n) for n in range(length)]
            return heads + "".join(f"{day},{value(day, .88, n)},{value(day - dt.timedelta(apart or length), 1, 3 * n)},9999,9999\n" for n, day in enumerate(days) if n not in gone)
        read = lambda text: self.out("(({gap, by, verdict}) => [gap, by, verdict])(M.drop(read(given), 28))", text)
        found = "more than normal day-to-day variation"
        for length in (28, 35, 42, 91):
            for gone in ((), (0,), (length - 1,), (0, 1)):
                with self.subTest(length=length, gone=gone):
                    gap, _by, verdict = read(file(length, gone=gone))
                    self.assertEqual((gap, verdict), (length, found))
        self.assertEqual(read(file(34)), [34, "length", found])                              # really 34 days, and not 35 with one missing
        self.assertEqual(read(file(27)), [27, "pattern", found])
        self.assertEqual(read(file(35, gone=(0,), quiet=1))[:2], [34, "length"])               # no weekly pattern to go by, and nothing to get wrong
        dated = ("3/2/26 - 4/5/26", "1/26/26 - 3/1/26")
        self.assertEqual(read(file(35, names=dated, gone=(0, 1), quiet=1))[:2], [35, "headings"])
        year = ("2026-03-02 to 2026-04-05", "2025-03-02 to 2025-04-05")
        self.assertEqual(read(file(35, names=year, apart=365))[:2], [365, "headings"])
        self.assertEqual(read(file(28, names=("Last 28 days", "Previous 28 days"), gone=(0, 1, 2), quiet=1))[:2], [28, "headings"])
        self.assertEqual(read(file(31, start=dt.date(2026, 3, 1), names=("2026-03-01 to 2026-03-31", "2026-02-01 to 2026-02-28"), apart=28))[:2], [28, "headings"])
        for names in (("March 2026", "March 2025"), ("March 1 2026", "March 1 2025")):
            self.assertEqual(read(file(31, start=dt.date(2026, 3, 1), names=names, apart=365))[:2], [365, "headings"])
        for apart in (364, 365, 366):
            self.assertEqual(read(file(28, names=("Last 28 days", "Same 28 days last year"), apart=apart)), [apart, "year", found])
        self.assertEqual(read(file(28, names=("Last 28 days", "Same 28 days last year"), apart=365, quiet=1))[:2], [365, "year"])
        self.assertEqual(read(file(31, start=dt.date(2026, 3, 1), names=("März 2026", "März 2025"), apart=365)), [365, "year", found])
        self.assertEqual(read(file(90, start=dt.date(2026, 1, 1), names=("Year to date", "Last year to date"), apart=365)), [365, "year", found])
        for length, start, names in ((31, dt.date(2026, 1, 1), ("Januar 2026", "Dezember 2025")), (90, dt.date(2026, 1, 1), ("Year to date", "Previous period")), (28, dt.date(2026, 1, 1), ("After new year", "Before new year")),
                                     (28, dt.date(2026, 1, 1), ("1. Jan. 2026 - 28. Jan. 2026", "4. Dez. 2025 - 31. Dez. 2025")), (90, dt.date(2026, 1, 1), ("Q1 2026", "Q4 2025")), (28, dt.date(2026, 3, 2), ("Last 2 years", "Previous 2 years")),
                                     (28, dt.date(2026, 3, 2), ("Since 2026-03-02", "Up to 2026-03-01")), (28, dt.date(2026, 3, 2), ("After 2 Mar 2026", "Until 1 Mar 2026")), (28, dt.date(2026, 3, 2), ("After 3/2/26", "Before 3/1/26")), (28, dt.date(2026, 3, 2), ("After redesign", "Before last year redesign"))):
            with self.subTest(names):
                gap, by, verdict = read(file(length, start=start, names=names))
                self.assertEqual((gap, verdict), (length, found)); self.assertNotEqual(by, "year")
        # a whole number of weeks is complete, so a change in the weekly pattern can't move it
        heads, days = "Date,Current clicks,Previous clicks,Current impressions,Previous impressions\n", [dt.date(2026, 3, 2) + dt.timedelta(n) for n in range(28)]
        monday = heads + "".join(f"{day},{(30 if day.weekday() == 0 else 100) + n % 3},{100 + n % 4},999,999\n" for n, day in enumerate(days))
        self.assertEqual(read(monday)[:2], [28, "length"])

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
        self.assertEqual(text, r"(^|[^\p{L}\p{M}\p{N}_])(tent|c\+\+)([^\p{L}\p{M}\p{N}_]|$)")
        self.assertTrue(self.out("M.toRegex('acme').test('ACME shop')"))
        self.refused("4,096", "M.writeRegex(given, true)", [f"word{n}" for n in range(900)])
        for text in ("(?=a)b", "(?<!a)b", r"(a)\1"):
            self.refused("can't use lookarounds", "M.toRegex(given)", text)
        self.refused("mistake", "M.toRegex(given)", "(a")

    def test_one_more_word_never_takes_a_match_away(self):
        """BUG-1376: with café in the list tent no longer matched in élétent, and without it it did."""
        code = "given.searches.map((one) => M.toRegex(M.writeRegex(given.words, given.whole)).test(one))"
        searches = ["big tent", "TENT", "tent-pole", "tent", "content", "élétent", "tenté", "東京tent", "tent_a", "tent2", "c++", "learn c++ fast", "c++17", "CAFÉ paris", "caféine", "cafe", "東京", "東京都", "a.b", "axb"]
        want = {"tent": searches[:4], "c++": ["c++", "learn c++ fast"], "café": ["CAFÉ paris"], "東京": ["東京"], "a.b": ["a.b"]}
        for word, found in want.items():
            self.assertEqual([one for one, hit in zip(searches, self.out(code, {"words": [word], "whole": True, "searches": searches})) if hit], found, word)
        rng = random.Random(4)
        for whole in (True, False):
            for _turn in range(6):
                words, before = rng.sample(list(want), len(want)), [False] * len(searches)
                for n in range(len(words)):
                    now = self.out(code, {"words": words[:n + 1], "whole": whole, "searches": searches})
                    self.assertEqual([one for one, was, has in zip(searches, before, now) if was and not has], [], words[:n + 1]); before = now
        for words in (["tent"], ["tent", "café", "c++"]):
            self.assertNotRegex(self.out("M.writeRegex(given, true)", words), r"\(\?[=!<]|\\[1-9]")          # nothing that RE2 doesn't have

    def test_the_groups_add_up(self):
        got = self.out("M.group(given)", [{"query": q, "clicks": 2, "impressions": 10} for q in ("red tent", "blue tent", "tent for two", "rope")])
        self.assertEqual([(one["group"], one["searches"], one["clicks"]) for one in got], [("tent", 3, 6), ("(no shared word)", 1, 2)])

    def test_a_search_on_several_rows_is_one_search_with_all_its_clicks(self):
        got = self.out("M.group(given)", [{"query": q, "clicks": 2, "impressions": 10} for q in ("red tent", "Red tent", "blue tent", "tent for two", "rope", "rope", "rope ")])
        self.assertEqual([(one["group"], one["searches"], one["clicks"], one["examples"]) for one in got], [("tent", 3, 8, ["red tent", "blue tent", "tent for two"]), ("(no shared word)", 1, 6, ["rope"])])
        self.refused("whole number", "M.drop(read(given), 7.5)", days(60, lambda n: 5))

    def test_a_scenario(self):
        got = self.out("M.scenario({impressions: 10000, clicks: 150, low: 0.02, high: 0.04})")
        self.assertEqual((round(got["low"], 6), round(got["high"], 6)), (50, 250))
        self.refused("can't be more than impressions", "M.scenario({impressions: 10, clicks: 15, low: 0, high: 1})")

    def test_the_change_is_the_total_minus_the_clicks_now(self):
        for clicks, change, total in ((3, -2.5, 1), (3, -.5, 3), (3, .5, 4), (150, 50, 200), (0, 0, 0), (3, -3, 0), (0, 3.4999999999999996, 4)):
            self.assertEqual(self.out("M.estimate(given[0], given[1])", [clicks, change]), {"total": total, "change": total - clicks}, (clicks, change))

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
        self.refused("7 days or more", f"M.drop({both}, 3)", [[str(dt.date(2026, 11, 1) + dt.timedelta(n)), 1, 1] for n in range(30)])
        for count in (28, 30, 31):                               # a day of one period is never counted in the other
            got = self.out(f"M.drop({both})", [[str(dt.date(2026, 11, 1) + dt.timedelta(n)), 100, 50] for n in range(count)])
            self.assertEqual((got["clicks"], got["days"]), ([50, 100], [28, 28]), count)

    def test_two_periods_in_one_file_use_the_same_days_for_every_figure(self):
        heads = "Date,Current clicks,Previous clicks,Current impressions,Previous impressions\n"
        both = lambda rows: heads + "".join(f"{dt.date(2026, 11, 1) + dt.timedelta(n)},{','.join(str(one) for one in row)}\n" for n, row in rows)
        code = "(({rows, ...got}) => ({ ...got, rows, impressions: M.significance(rows[1], rows[0], 'impressions') }))(M.drop(read(given[0]), given[1]))"
        # 30 days, and the first two are outside every window asked for. The later ones have 1,000 impressions and the earlier ones 9,000
        rows = [(n, (1, 1, 1000 if n < 2 else 100, 9000 if n < 2 else 100)) for n in range(30)]
        for asked in (7, 14, 28):
            for gone in (None, 25):                              # and with a day missing, which leaves too few of 7
                if gone and asked == 7:
                    self.refused("there are 6 and 6", code, [both([row for row in rows if row[0] != gone]), asked])
                    continue
                got = self.out(code, [both([row for row in rows if row[0] != gone]), asked])
                held = asked - (gone is not None)
                self.assertEqual((got["length"], got["days"], got["shown"], got["clicks"]), (asked, [held, held], [100, 100], [1, 1]), (asked, gone))
                self.assertEqual((got["impressions"]["before"], got["impressions"]["now"]), (100, 100), (asked, gone))
                self.assertEqual([len(side) for side in got["rows"]], [held, held])
        self.assertEqual(self.out(code, [both(rows), 90])["length"], 28)       # what the file has
        self.assertEqual(self.out("[M.drop(read(given)).length, M.drop(read(given)).days]", days(30, lambda n: 5)), [14, [14, 14]])       # what fits, in whole weeks
        self.refused("7 days or more", "M.drop(read(given))", days(13, lambda n: 5))
        self.refused("file with dates", "M.drop(read(given))", "query,clicks,impressions\na,1,2\n")

    def test_competing_pages_need_both_on_a_row(self):
        text = "query,page,clicks,impressions,position\na,https://e.com/1#x,1,60,2\na,https://e.com/1,1,20,2\na,https://e.com/2,1,40,5\na,https://e.com/3,0,5,9\nb,https://e.com/1,1,900,2\nc,https://e.com/1,1,40,2\nc,https://e.com/2,1,40,2\n"
        got = self.out("M.competing(read(given))", text)
        self.assertEqual([(one["query"], [page["page"] for page in one["pages"]]) for one in got], [("a", ["https://e.com/1", "https://e.com/2"])])
        self.refused("separate files", "M.competing(read(given))", "query,clicks,impressions\na,1,2\n")

    def test_rows_without_a_page_are_no_competitor(self):
        """BUG-1374: a row without a URL was the second page of a search."""
        code, head = "M.competing(read(given)).map((one) => [one.query, one.impressions, one.pages.map((page) => page.page)])", "Query,Page,Clicks,Impressions,Position\nboots,https://www.example.com/a,3,90,4\n"
        for page in ("", " ", "-", "#top"):
            self.assertEqual(self.out(code, head + f"boots,{page},1,10,6\n"), [], page)
            self.assertEqual(self.out("M.unnamed(read(given).rows, ['query', 'page'])", head + f"boots,{page},1,10,6\n"), {"rows": 1, "clicks": 1, "impressions": 10})
        self.assertEqual(self.out(code, head + "boots,https://www.example.com/b,1,10,6\nboots,,1,500,6\n"), [["boots", 100, ["https://www.example.com/a", "https://www.example.com/b"]]])       # exactly 10%
        self.assertEqual(self.out(code, head.replace("\nboots", "\n") + ",https://www.example.com/b,9,90,6\n"), [])                   # the searches Google doesn't name aren't one search

    def test_rows_without_a_name_are_left_out_of_every_list(self):
        got = self.out("M.pick([{ name: 'q.csv', table: read(given) }], 'query')", "Query,Clicks,Impressions,Position\n,50,900,3\nboots,5,100,4\n,1,100,5\n")
        self.assertEqual(([row["query"] for row in got["rows"]], got["unnamed"]), (["boots"], {"rows": 2, "clicks": 51, "impressions": 1000}))
        self.refused("empty on every row", "M.pick([{ name: 'q.csv', table: read(given) }], 'query')", "Query,Clicks,Impressions\n,50,900\n")
        pages = "page,clicks,impressions\n,70,900\nhttps://www.example.com/a,10,900\n"
        move = self.out("M.migration(read(given), read(given), [['https://www.example.com/a', 'https://www.example.com/b']], [1, 1])", pages)
        self.assertEqual((move["missing"], move["was"]), ([], 10))
        falls = "page,date,clicks,impressions\n" + "".join(f"{page},{dt.date(2026, 1, 1) + dt.timedelta(n)},{100 if n < 84 else 20},1000\n" for n in range(168) for page in ("", "https://www.example.com/a"))
        got = self.out("M.decay(read(given))", falls)
        self.assertEqual(([row["page"] for row in got["rows"]], got["unnamed"]["rows"]), (["https://www.example.com/a"], 168))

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
        self.refused("Three complete four-week blocks available. Six required.", "M.decay(read(given))", table(100, {"a": lambda n: 5}))
        self.refused("separate files", "M.decay(read(given))", days(60, lambda n: 5))

    def test_decay_never_joins_blocks_with_a_gap_between_them(self):
        """BUG-1369: with one block missing, 112 days were called the latest 12 weeks."""
        table = lambda count, gone=range(0), fall=84: "page,date,clicks,impressions\n" + "".join(f"https://www.example.com/a,{dt.date(2026, 1, 1) + dt.timedelta(n)},{100 if n < fall else 20},1000\n" for n in range(count) if n not in gone)
        for count in (168, 196):
            got = self.out("M.decay(read(given))", table(count))
            self.assertEqual((round(got["rows"][0]["change"], 6), got["rows"][0]["peak"], got["days"], got["thin"]), (-.8, ["2026-01-01", "2026-03-25"], 84, []))
            self.assertEqual((dt.date.fromisoformat(got["latest"][1]) - dt.date.fromisoformat(got["latest"][0])).days, 83)
        self.refused("2026-04-23 to 2026-05-20 has data on 0 of its 28 days. So there's no verdict", "M.decay(read(given))", table(196, range(112, 140)))
        self.refused("2026-04-23 to 2026-05-20 has data on 13 of its 28 days", "M.decay(read(given))", table(196, range(112, 127)))
        self.assertEqual([self.out("M.decay(read(given))", table(196, range(112, 126)))[name] for name in ("days", "thin")], [70, []])      # 14 days are enough
        # a gap before the latest three: the peak in front of it still counts, and three blocks across it are no peak
        early = self.out("M.decay(read(given))", table(224, range(84, 112)))
        self.assertEqual((early["rows"][0]["peak"], early["thin"]), (["2026-01-01", "2026-03-25"], [{"from": "2026-03-26", "to": "2026-04-22", "days": 0}]))
        self.refused("before the latest three to compare them with: 2026-02-26 to 2026-03-25 has data on 0", "M.decay(read(given))", table(224, range(56, 84)))
        self.refused("There are no three four-week blocks in a row before the latest three", "M.decay(read(given))", table(224, [*range(28, 56), *range(112, 140)]))
        self.refused("Five complete four-week blocks available. Six required.", "M.decay(read(given))", table(167))
        self.refused("One complete four-week block available.", "M.decay(read(given))", table(30))
        self.refused("No complete four-week blocks available.", "M.decay(read(given))", table(20))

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

    def test_seasons_say_why_there_is_no_answer(self):
        """BUG-1375: two flat years, two empty ones and a file without January 2025 all "differed across the two years"."""
        month = lambda n: (dt.date(2024, 1, 1) + dt.timedelta(n)).month
        ask = lambda text: (lambda got: (got["state"], got["seasonal"]))(self.out("M.seasons(read(given))", text))
        for state, seasonal, value in (("flat", None, lambda n: 10), ("no clicks", None, lambda n: 0), ("no clicks", None, lambda n: 0 if n < 366 else 10 * month(n)), ("no clicks", None, lambda n: 10 * month(n) if n < 366 else 0),
                                       ("repeats", True, lambda n: 10 * month(n)), ("differs", False, lambda n: 10 * month(n) if n < 366 else 130 - 10 * month(n)), ("little variation", False, lambda n: 100 + month(n)), ("little variation", False, lambda n: 200 + n)):
            self.assertEqual(ask(days(731, value)), (state, seasonal))
        text = days(762, lambda n: 10 * month(n))
        without = lambda part: "".join(row for row in text.splitlines(True) if not row.startswith(part))
        self.assertEqual(ask(text), ("repeats", True))                                        # from February to January
        gap = self.out("M.seasons(read(given))", without("2025-01"))
        self.assertEqual((gap["state"], gap["seasonal"], gap["missing"], gap["rows"], gap["years"]), ("missing month", None, [{"month": "2025-01", "days": 0, "of": 31}], [], ["2024-02 to 2025-01", "2025-02 to 2026-01"]))
        self.assertIn("January 2025 has data on 0 of its 31 days", gap["reason"])
        self.assertIn("June 2024 has data on 0 of its 30 days", self.out("M.seasons(read(given)).reason", without("2024-06")))
        self.assertIn("June 2024 has data on 20 of its 30 days", self.out("M.seasons(read(given)).reason", without("2024-06-1")))
        self.assertEqual(ask(without("2024-06-11")), ("repeats", True))                       # a day or two missing is fine
        older = days(1096, lambda n: 10 * month(n))
        self.assertEqual(ask("".join(row for row in older.splitlines(True) if not row.startswith("2024-03"))), ("repeats", True))         # not in the last two years
        self.refused("two full years", "M.seasons(read(given))", "".join(row for row in days(500, lambda n: 5).splitlines(True) if not row.startswith("2024-06")))

    def test_a_migration_with_two_old_pages_to_one_new_one(self):
        before, after = ("page,clicks,impressions\n" + rows for rows in ("https://e.com/a,280,900\nhttps://e.com/b,140,900\nhttps://e.com/lost,28,90\n", "https://e.com/new,105,900\nhttps://e.com/a,14,90\n"))
        got = self.out("M.migration(read(given[0]), read(given[1]), given[2], [28, 14])", [before, after, [["https://e.com/a", "https://e.com/new"], ["https://e.com/b", "https://e.com/new"]]])
        row = got["rows"][0]
        self.assertEqual((row["was"], row["now"], row["left"], row["kept"]), (15, 7.5, 1, 8.5 / 15))
        self.assertEqual((row["moved"], got["moved"], got["kept"]), (.5, .5, 8.5 / 15))
        self.assertEqual([one["page"] for one in got["missing"]], ["https://e.com/lost"])
        kept = self.out("M.migration(read(given[0]), read(given[1]), [['https://e.com/a','https://e.com/b'],['https://e.com/b','https://e.com/b']], [28, 14])", [before, "page,clicks,impressions\nhttps://e.com/b,140,900\n"])["rows"][0]
        self.assertEqual((kept["was"], kept["now"], kept["left"]), (15, 10, 0))      # merged into a page that stays, so nothing is left behind
        written = self.out("M.migration(read(given[0]), read(given[1]), [['https://e.com/é','https://e.com/b']], [28, 28])", ["page,clicks,impressions\nhttps://e.com/%C3%A9,280,900\n", "page,clicks,impressions\nhttps://e.com/b,140,900\n"])["rows"][0]
        self.assertEqual((written["was"], written["now"]), (10, 5))
        # BUG-1347: 70 stay on the old address and 20 are at the new one. The page that's a target of the map isn't missing from it
        both = self.out("M.migration(read(given[0]), read(given[1]), given[2], [1, 1])", ["page,clicks,impressions\nhttps://e.com/a,100,900\n", "page,clicks,impressions\nhttps://e.com/a,70,900\nhttps://e.com/b,20,900\n", [["https://e.com/a", "https://e.com/b"]]])
        self.assertEqual([both["rows"][0][name] for name in ("moved", "kept")], [.2, .9]); self.assertEqual((both["moved"], both["kept"]), (.2, .9))
        gone = self.out("M.migration(read(given[0]), read(given[1]), given[2], [1, 1])", ["page,clicks,impressions\nhttps://e.com/a,10,900\nhttps://e.com/b,20,900\nhttps://e.com/lost,5,90\n", "page,clicks,impressions\nhttps://e.com/other,1,900\n", [["https://e.com/a", "https://e.com/b"]]])
        self.assertEqual([one["page"] for one in gone["missing"]], ["https://e.com/lost"])
        self.refused("the same apart from http", "M.migration(read(given[0]), read(given[1]), [['http://e.com/a','https://e.com/a/']], [28, 28])", [before, after])
        self.refused("goes to two addresses", "M.migration(read(given[0]), read(given[1]), [['a','b'],['a','c']], [28, 28])", [before, after])


class Private(unittest.TestCase):
    def test_nothing_in_the_tools_can_send_or_keep_a_file(self):
        for name in ("measure.js", "tools.js"):
            code = re.sub(r"(?m)//.*$", "", (SITE / name).read_text(encoding="utf-8"))
            self.assertNotRegex(code, r"\bfetch\b|XMLHttpRequest|sendBeacon|WebSocket|EventSource|RTCPeer|localStorage|sessionStorage|indexedDB|cookie|\blocation\b|window\.open|new Image|\bimport\b|innerHTML|\beval\b|serviceWorker|postMessage", name)

    def test_a_test_that_finds_nothing_is_not_called_no_change(self):
        text = (SITE / "tools.js").read_text(encoding="utf-8")
        self.assertIn("isn't proof that nothing changed", text)
        self.assertEqual(text.count("${says(got.verdict)}"), 2)              # the calculator and the traffic drop
        self.assertNotIn("${got.verdict}", text)

    def test_the_pages_with_a_tool_and_the_tools_agree(self):
        used = [name for path in (SITE / "tools").glob("*.md") for name in re.findall(r'data-tool="(\w+)"', path.read_text(encoding="utf-8"))]
        made = re.findall(r"(?m)^  (\w+)\(root\) \{", (SITE / "tools.js").read_text(encoding="utf-8"))
        self.assertEqual(sorted(used), sorted(made)); self.assertEqual(len(made), 13)


if __name__ == "__main__":
    unittest.main()
