"""The documentation site (site/build.py). Needs the packages in site/requirements.txt, so it is skipped without them."""
import datetime
import html
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
READY = all(importlib.util.find_spec(m) for m in ("markdown", "pygments"))


@unittest.skipUnless(READY, "needs site/requirements.txt")
class TheSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("site_build", ROOT / "site" / "build.py")
        cls.build = importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.build)
        cls.tmp = tempfile.TemporaryDirectory(); cls.out = pathlib.Path(cls.tmp.name).resolve() / "out"
        cls.build.main(str(cls.out))
        cls.pages = {str(p.parent.relative_to(cls.out)): p.read_text() for p in cls.out.rglob("index.html")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_page_has_its_own_title_description_and_address(self):
        for tag in (r"<title>(.*?)</title>", r'<meta name="description" content="(.*?)"', r'<link rel="canonical" href="(.*?)"', r"<h1>(.*?)</h1>"):
            found = [re.findall(tag, t) for t in self.pages.values()]
            self.assertEqual({len(f) for f in found}, {1}, tag)
            self.assertEqual(len({f[0] for f in found}), len(self.pages), tag)

    def test_the_sitemap_lists_every_page_at_its_canonical_address(self):
        listed = {e.text for e in ET.parse(self.out / "sitemap.xml").iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")}
        self.assertEqual(listed, {re.search(r'canonical" href="(.*?)"', t)[1] for t in self.pages.values()})
        self.assertTrue(all(u.startswith("https://heliacon.github.io/web-data-toolkit/") and u.endswith("/") for u in listed))

    def test_a_title_fits_a_search_result_or_leaves_out_the_site_name(self):
        for slug, text in self.pages.items():
            title = html.unescape(re.search(r"<title>(.*?)</title>", text)[1])
            with self.subTest(page=slug):
                self.assertTrue(len(title) <= 60 or "| Web Data Toolkit" not in title, title)
                self.assertLessEqual(title.count("Search Console"), 1, title)

    def test_a_report_title_names_the_data_it_reads(self):
        for slug, text in self.pages.items():
            if slug.startswith("reports/"):
                with self.subTest(page=slug):
                    self.assertRegex(text, r"<title>.*(Search Console report|in SQL)</title>")      # the heading is the short name

    def test_the_text_of_every_page_links_on_and_is_linked_to(self):
        """The sidebar and the previous and next links reach every page, so they are left out."""
        base, linked = "/web-data-toolkit/", {}
        for slug, text in self.pages.items():
            main = re.sub(r'<nav class="(?:crumbs|pager)".*?</nav>', "", text[text.index("<main"):text.index("</main>")])
            for target in set(re.findall(r'href="' + base + r'([^"#]*)', main)):
                if (target.strip("/") or ".") != slug:
                    linked.setdefault(target.strip("/") or ".", set()).add(slug)
        out = set().union(*linked.values())
        self.assertEqual(set(self.pages) - {"."} - set(linked), set(), "no page links here")
        self.assertEqual(set(self.pages) - out, set(), "links to no other page")

    def test_no_page_claims_to_be_older_than_the_site(self):
        dates = [e.text for e in ET.parse(self.out / "sitemap.xml").iter("{http://www.sitemaps.org/schemas/sitemap/0.9}lastmod")]
        self.assertEqual(len(dates), len(self.pages))
        self.assertGreaterEqual(min(dates), "2026-12-24")

    def test_commands_inside_a_numbered_step_keep_their_lines(self):
        page = self.pages["quick-start"]
        self.assertRegex(page, r"<pre[^>]*><code>source \.venv/bin/activate\ncd GSC-setup\npython basic_gsc_pull\.py\npython basic_check\.py\ncd \.\.\n</code></pre>")
        for slug, text in self.pages.items():
            self.assertNotIn("```", re.sub(r"<pre.*?</pre>", "", text, flags=re.S), slug)

    def test_the_example_page_commands_give_the_numbers_on_it(self):
        # BUG-1257: the command had no --config and the demo it named was another site
        import subprocess, tempfile, shlex
        page = self.pages["example-dashboard"]
        blocks = [html.unescape(re.sub(r"<[^>]+>", "", b)) for b in re.findall(r"<pre.*?</pre>", page, re.S)]
        steps = next(b for b in blocks if "git clone" in b)
        with tempfile.TemporaryDirectory() as t:
            printed = ""
            for line in [line for line in steps.replace("\\\n", " ").splitlines() if line.startswith("python3 ")]:
                words = [w.replace("demo/shop", f"{t}/shop") for w in shlex.split(line)][1:]
                if "toolkit.run" in words:
                    words = [w for w in words if w != "--serve"] + ["--out", f"{t}/runs"]
                done = subprocess.run([sys.executable, *words], cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                printed += done.stdout
        fall = re.search(r"It lost ([\d.]+%) of its Google clicks", page)[1]
        self.assertIn(f"(-{fall})", printed)
        guides, shop = re.search(r"guides lost (\d+) clicks a day</strong> while the shop pages gained (\d+)", page).groups()
        self.assertRegex(printed, rf"guides -{guides[:-1]}\d*\.\d+/day")
        self.assertRegex(printed, rf"shop \+{shop[:-1]}\d*\.\d+/day")

    def test_the_finder_has_every_report(self):
        sys.path[:0] = [str(ROOT / "site"), str(ROOT)]
        import finder
        from toolkit import playbooks, reports
        from toolkit.dialect import Dialect
        data = json.loads((ROOT / "site" / "finder.json").read_text())
        self.assertEqual(set(data["reports"]) | finder.INPUTS_ONLY, set(reports.REPORTS))
        self.assertEqual(set(data["playbooks"]), set(playbooks.PLAYBOOKS))
        self.assertEqual(set(data["sql"]), {path.stem for folder in ("site", "url") for path in (ROOT / "queries" / folder).rglob("*.sql")})
        page = (self.out / "reports" / "index.html").read_text()
        self.assertEqual(page.count("<tr role=\"row\" data-about="), sum(map(len, data.values())))
        self.assertEqual(len(re.findall(r'data-title="[^"]*cannibalisation[^"]*"', page)), 2)         # the words people use, not only the question
        # the ones that need another pull say so, and that pull only goes into the local database
        self.assertEqual({name for name, entry in data["reports"].items() if "extra pull" in entry[3]},
                         {"ai_share", "ai_share_movers", "ai_signal_check", "coverage", "index_status", "index_changes", "sitemap_gaps", "moved_index", "ai_groups", "ai_and_clicks"})
        # a report that stops without --file says so in the finder
        # moved_index asks for the checks of the index first, so it can't be found with no rows
        cfg, asks = {"site_url": "sc-domain:example.com", "host": "example.com", "segments": {"order": [], "patterns": {}}, "query_classes": {}}, {"moved_index"}
        for name, report in reports.REPORTS.items():
            for step in (lambda r=report: r.build(cfg, Dialect("sqlite", None, None), *[(datetime.date(2026, 11, 1), datetime.date(2026, 11, 28))] * 2, [], "WEB"),
                         lambda r=report: r.derive([], cfg, *[(datetime.date(2026, 11, 1), datetime.date(2026, 11, 28))] * 2, [], {})):
                try:
                    step()
                except ValueError as error:
                    asks |= {name} if "add --file" in str(error) else set()
                except (Exception, SystemExit):                    # it needs rows or a database, and not a file
                    pass
        self.assertGreaterEqual(len(asks), 8)
        self.assertEqual({name for name, entry in data["reports"].items() if "input file" in entry[3].lower()}, asks)
        self.assertIn("file", data["playbooks"]["migration"][3])
        self.assertEqual([finder.runs_on(*pair) for pair in (("appearance", ""), ("coverage", "An extra pull"), ("overview", ""))],
                         [finder.BIGQUERY, finder.LOCAL, finder.BOTH])

    def test_search_knows_every_page_and_heading(self):
        index = json.loads((self.out / "search.json").read_text())
        found = {page["u"] for page in index}
        found = {one.partition("#")[0] for one in found}
        made = {"/web-data-toolkit/" + str(path.parent.relative_to(self.out)) + "/" for path in self.out.rglob("index.html") if path.parent != self.out}
        self.assertEqual(found, made)
        for page in index:
            text = (self.out / page["u"].partition("#")[0].replace("/web-data-toolkit/", "") / "index.html").read_text()
            for anchor, _head in page["h"]:
                self.assertIn(f'id="{anchor}"', text)
        self.assertIn("ctr_gap", {page.get("n") for page in index})
        self.assertFalse([head for page in index for head in page["h"] if head[0].startswith("related")])
        known = {word for page in index for word in page["w"].split()}
        self.assertLessEqual({"is_anonymized_query", "is_anonymized_discover", "16", "ui", "ai"}, known)

    @unittest.skipUnless(shutil.which("node"), "Node isn't installed")
    def test_what_people_type_finds_the_page(self):
        code = (ROOT / "site" / "find.js").read_text(encoding="utf-8")
        cut = code[code.index("const FORMS"):code.index("// ---- search")] + code[code.index("  const starts"):code.index("  const show = ")]
        ask = cut + """const pages = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8")).map((page) => ({ ...page, w: words(page.w).join(" ") }));
            console.log(JSON.stringify(process.argv.slice(2).map((text) => pages.map((page) => [score(page, terms(text)), page.n || page.u]).filter(([points]) => points).sort((a, b) => b[0] - a[0]).slice(0, 4).map((one) => one[1]))));"""
        out = json.loads(subprocess.run(["node", "-e", ask, str(self.out / "search.json"), "page 2", "low hanging fruit", "cannibalization", "zero clicks", "queries with no clicks", "search console vs ga4", "why did my traffic drop", "lost clicks", "pages not indexed", "did the core update hit us", "analyse search console", "paired tests", "seo ab testing", "split testing", "did my title changes work", "ctr calculator", "regex tool"], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
        for found, want in zip(out, ("near_page_one", "near_page_one", "cannibalisation")):
            self.assertTrue(any(want in one for one in found), (want, found))
        for found, want in zip(out[3:], ("tools/search-console-csv-analyser", "tools/search-console-csv-analyser", "search-console-vs-google-analytics analytics_compare", "playbooks/traffic-change", "movers", "index-status-url-inspection-api", "playbooks/update-impact", "tools/search-console-csv-analyser", "seo-ab-testing", "seo-ab-testing", "seo-ab-testing", "seo-ab-testing", "tools/seo-calculators", "tools/seo-calculators")):
            self.assertTrue(any(one in found[0] for one in want.split()), (want, found))              # it comes first
        places = json.loads(subprocess.run(["node", "-e", ask.split("console.log")[0] + """console.log(JSON.stringify(process.argv.slice(2).map((text) => { const asked = terms(text), page = pages.map((one) => [score(one, asked), one]).sort((a, b) => b[0] - a[0])[0][1], head = place(page, asked); return page.u + (head ? "#" + head[0] : ""); })));""",
                                            str(self.out / "search.json"), "ctr calculator", "regex tool", "did my title changes work", "how do i compare two periods", "paired test", "split test", "test titles"], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
        self.assertEqual([one.replace("/web-data-toolkit/", "") for one in places], ["tools/seo-calculators/#ctr-by-position", "tools/seo-calculators/#regex-for-search-console", "guides/seo-ab-testing-search-console/", "tools/seo-calculators/#compare-two-periods", *["guides/seo-ab-testing-search-console/"] * 3])
        self.assertTrue(any("search-traffic-statistics" in one for one in out[11]), out[11])
        self.assertEqual(out[14][1:3], ["test", "impact"])          # with pages left alone, and without

    @unittest.skipUnless(shutil.which("node"), "Node isn't installed")
    def test_the_finder_answers_a_keyword_and_a_sentence_the_same(self):
        """BUG-1314: a sentence gave nothing, and "zero clicks" gave the pages with a low CTR."""
        page, tests = self.pages["reports"], {
            "traffic drop": "ask traffic_change", "why did my traffic drop": "ask traffic_change", "traffic dropped": "ask traffic_change", "organic traffic drop": "ask traffic_change",
            "page 2": "run near_page_one", "page two": "run near_page_one", "low hanging fruit": "run near_page_one", "GA4": "run analytics_compare", "search console vs ga4": "run analytics_compare",
            "lost clicks": "run movers", "which queries lost clicks": "run movers", "monthly report": "ask monthly_report", "content decay": "run fading_pages", "cannibalization": "run page_switching",
            "python3 -m toolkit.run ask traffic_change --start 2026-11-01 --end 2026-11-28": "ask traffic_change", "queries/site/site_query_movers.sql": "site_query_movers.sql", "zzzz": None,
            "zero clicks": "TOOL", "queries with no clicks": "TOOL", "keywords without clicks": "TOOL", "csv": "TOOL", "": "ALL",
            **dict.fromkeys(("paired tests", "paired test"), "run-first test new"), **dict.fromkeys(("seo ab testing", "seo a/b testing", "ab tests", "a/b testing", "split testing", "split test"), "test <name>"),
            **dict.fromkeys(("did my title changes work", "did changing my titles work", "title changes", "did my title tag changes work"), "test <name>"),
            "test new": "run-only test new",
            **dict.fromkeys(("ctr calculator", "expected ctr calculator"), "/tools/seo-calculators/#ctr-by-position"), **dict.fromkeys(("regex tool", "regex", "regex builder", "brand regex"), "/tools/seo-calculators/#regex-for-search-console"),
            **dict.fromkeys(("queries with impressions but no clicks", "keywords with impressions and no clicks", "queries that get no clicks", "queries getting no clicks", "queries with 0 clicks", "0 clicks", "csv analyser", "seo calculator", "download csv", "analyse search console", "content decay tool"), "TOOL"),
            **dict.fromkeys(("queries clicks", "search clicks", "impressions clicks", "zero impressions", "no impressions", "clicks but no impressions", "clicks without queries", "no queries", "google search console"), "NO TOOL"),
            **dict.fromkeys(("how to find low ctr pages", "low ctr pages", "low ctr"), "run ctr_gap"), **dict.fromkeys(("how do i check if a page is indexed", "is my page indexed", "url inspection"), "run "),
            "pages not indexed": "run index_status", "why are my pages not indexed": "run index_status", "pages with no clicks": "ask content_audit", "pages without clicks": "ask content_audit", "queries with clicks": "site_top_queries.sql", "lost queries": "site_new_lost_queries.sql", "drop in traffic": "ask traffic_change", "seo traffic drop": "ask traffic_change"}
        rows = [{"also": html.unescape(also), "title": html.unescape(title), "about": html.unescape(about), "kind": re.search(r"<td[^>]*>([^<]*)<br>", inside)[1], "text": html.unescape(re.sub(r"<[^>]+>", " ", inside)), "code": html.unescape(re.search(r"<code>(.*?)</code>", inside)[1])}
                for about, title, also, inside in re.findall(r'<tr role="row" data-about="([^"]*)".*?data-title="([^"]*)" data-also="([^"]*)">(.*?)</tr>', page, re.S)]
        self.assertEqual(len(rows), page.count('<tr role="row" data-about='))
        stub = """const data = JSON.parse(process.argv[1]), asks = JSON.parse(process.argv[2]);
            class El { constructor() { this.kids = []; this.dataset = {}; this.value = ""; this.options = []; } replaceChildren(...k) { this.kids = k; } append(...k) { for (const one of k) { this.kids = this.kids.filter((x) => x !== one); this.kids.push(one); } } before() {} setAttribute() {} focus() {}
              get selectedIndex() { return 0; } }
            const body = new El(), rows = data.rows.map((row) => Object.assign(new El(), { textContent: row.text, code: row.code, parentNode: body, dataset: { title: row.title, about: row.about, also: row.also, kind: row.kind, on: "", gives: "", needs: "" } }));
            body.kids = [...rows]; const tools = Object.assign(new El(), { children: data.tools.map((also) => Object.assign(new El(), { dataset: { also: also[1] }, href: also[0] })) });
            const made = [], table = Object.assign(new El(), { querySelectorAll: () => rows });
            globalThis.window = {}; globalThis.Option = El; globalThis.matchMedia = () => ({ matches: true, addEventListener() {} }); globalThis.addEventListener = () => {}; globalThis.location = { hash: "", pathname: "/", search: "" }; globalThis.history = { replaceState() {} };
            globalThis.document = { querySelectorAll: () => [], currentScript: { src: "/find.js" }, querySelector: (what) => ({ ".finder": table, ".finder-tools": tools })[what] || null, createElement: (tag) => { const el = new El(); el.tag = tag; made.push(el); return el; } };
            """
        ask = stub + (ROOT / "site" / "find.js").read_text(encoding="utf-8") + """
            const input = made.find((el) => el.tag === "input"), form = made.find((el) => el.tag === "form");
            console.log(JSON.stringify(asks.map((text) => { input.value = text; form.oninput(); const left = body.kids.filter((row) => !row.hidden);
              return { first: left.length ? left[0].code : null, left: left.length, shown: left.map((row) => row.code), offers: tools.children.filter((one) => !one.hidden).map((one) => one.href), tools: tools.hidden ? 0 : tools.children.filter((one) => !one.hidden).length, same: body.kids.every((row, n) => row === rows[n]) }; })));"""
        data = {"rows": rows, "tools": [(href, html.unescape(also)) for also, href in re.findall(r'<li data-also="([^"]*)"><a href="([^"]*)"', page)]}
        self.assertEqual(len(data["tools"]), 6)
        out = json.loads(subprocess.run(["node", "-e", ask, json.dumps(data), json.dumps(list(tests))], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
        for (text, want), got in zip(tests.items(), out):
            with self.subTest(asked=text):
                if want and want.startswith("/tools/"):           # the calculator itself, and not the top of a page with six of them
                    self.assertEqual((got["left"], got["offers"]), (0, ["/web-data-toolkit" + want]))
                elif want == "run-first test new":
                    self.assertEqual([code.split(" --")[0] for code in got["shown"]], ["test <name>", "test new"])
                elif want == "run-only test new":                 # the words added for titles don't widen it
                    self.assertEqual([code.split(" --")[0] for code in got["shown"]], ["test new"])
                elif want == "TOOL":
                    self.assertEqual((got["left"], got["tools"]), (0, 1))
                elif want == "NO TOOL":                 # the opposite question, or another number
                    self.assertEqual(got["tools"], 0); self.assertNotIn(got["first"], ("run movers", "run analytics_compare"))
                elif want == "ALL":
                    self.assertEqual((got["left"], got["tools"], got["same"]), (len(rows), 0, True))
                elif want is None:
                    self.assertEqual((got["left"], got["tools"]), (0, 0))
                else:
                    self.assertTrue(got["first"] and got["first"].startswith(want), got)

    def test_a_title_question_tells_a_control_group_from_a_change_to_every_page(self):
        """ENH-467: only a test can compare with pages that were left alone. Without them there's a before and after, and it says what that can't show."""
        rows = {code: html.unescape(question) for question, code in re.findall(r'<tr[^>]*data-also="[^"]*title changes[^"]*"><td[^>]*><a[^>]*>(.*?)</a></td><td[^>]*>[^<]*<br><code>(.*?)</code>', self.pages["reports"])}
        self.assertEqual(set(rows), {"test &lt;name&gt;", "impact"})
        self.assertIn("left alone", rows["test &lt;name&gt;"]); self.assertRegex(rows["impact"], "every page.*can't show the cause")
        self.assertIn('<a href="/web-data-toolkit/runbook/#watch-for-changes">', self.pages["reports"])

    def test_the_kinds_of_entry_have_a_short_list_to_jump_to(self):
        page = self.pages["reports"]
        jump = re.search(r'<nav class="jump".*?</nav>', page, re.S)[0]
        self.assertEqual(re.findall(r">([^<]+) <span>", jump), ["Playbooks", "Reports", "Commands", "SQL"])
        for anchor in re.findall(r'href="#([^"]+)"', jump):
            self.assertRegex(page, rf'<tr role="row" data-about="[^"]*" id="{anchor}"')
        self.assertLess(page.index(jump), page.index("<tbody"))

    def test_the_tools_are_in_the_menu_of_every_page(self):
        """ENH-467: a details element, so it opens on a phone and without JavaScript."""
        for slug, page in [*self.pages.items(), ("404", (self.out / "404.html").read_text(encoding="utf-8"))]:
            menu = re.search(r'<header>.*?<details class="tools">\s*<summary>Tools</summary>(.*?)</details>.*?</header>', page, re.S)
            self.assertTrue(menu, slug)
            self.assertEqual(re.findall(r'<a href="/web-data-toolkit/tools/([^"]+)/">([^<]+)</a>', menu[1]), [("search-console-csv-analyser", "Analyser"), ("seo-calculators", "Calculators"), ("search-console-file-tools", "File tools")], slug)

    def test_the_questions_page_starts_with_tasks_and_opens_the_right_reports(self):
        page = self.pages["questions"]
        main = page[page.index("<main"):page.index("</main>")]
        self.assertLess(main.index("<table"), main.index("python3 -m toolkit.run"))         # what do you want to do, and then how a command works
        about = {html.unescape(one) for one in re.findall(r' data-about="([^"]*)"', self.pages["reports"])}
        linked = re.findall(r'href="/web-data-toolkit/reports/#about=([^"]+)"', main)
        import urllib.parse
        self.assertEqual({urllib.parse.unquote_plus(one) for one in linked}, about - {"Set up"})

    def test_a_link_to_a_filter_that_finds_nothing_stops_the_build(self):
        rows = [{"about": "Pages", "gives": "Totals", "needs": "", "on": "BigQuery"}]
        import finder
        self.assertTrue(finder.opens(rows, "about=Pages&on=BigQuery"))
        for wrong in ("about=Page", "abot=Pages", "about=Pages&gives=A+test", "find-your-question"):
            self.assertFalse(finder.opens(rows, wrong), wrong)

    def test_a_guide_opens_with_its_answer_and_ends_with_the_day_it_was_checked(self):
        """ENH-471: the date was the first line of seven guides."""
        checked = json.loads((ROOT / "site" / "checked.json").read_text())
        slugs = {src: slug for _g, items in json.loads((ROOT / "site" / "pages.json").read_text()) for src, slug, *_ in items}
        self.assertGreater(len(checked), 5)
        for src, day in checked.items():
            page = self.pages[slugs[src]]
            main = page[page.index("</h1>"):page.index("</main>")]
            self.assertEqual(main.count(f'<time datetime="{day}">'), 1, src)
            rest = re.split(r'<time datetime="[^"]*">[^<]*</time>\.</p>', main)
            self.assertNotRegex(rest[1].split('<h2 id="related-pages">')[0].split('<nav class="pager"')[0], r"<(h2|p>|li|table)", src)       # nothing of the guide comes after it
            if 'id="sources"' in main:
                self.assertLess(main.index('id="sources"'), main.index("<time "), src)

    def test_an_old_address_of_a_heading_still_works(self):
        for slug, old, now in (("quick-start", "part-2-connect-your-own-data", "connect-with-the-api"), ("tools/seo-calculators", "is-the-change-real", "compare-two-periods"),
                               ("guides/seo-ab-testing-search-console", "matching-addresses", "join-any-data-by-url"), ("reports/site-overview", "related-guides", "related"), ("playbooks/diagnose", "findings", "example"),
                               ("quick-start", "run-the-agent-on-your-own-computer", "with-a-coding-agent"), ("quick-start", "pick-an-agent", "with-a-coding-agent"), ("diagnose-a-traffic-drop", "what-is-in-the-demo", "check-your-answer"),
                               ("questions", "questions-from-my-article", "questions-by-goal"), ("guides/seo-ab-testing-search-console", "try-it-on-example-pages", "read-the-result"),
                               *((slug, "asks", "run") for slug in self.pages if slug.startswith("playbooks/"))):
            self.assertRegex(self.pages[slug], rf'<span id="{old}"></span>(<span id="[^"]+"></span>)*<h[23] id="{now}"', slug)
        self.assertRegex(self.pages["."], r'id="why-did-the-shops-traffic-drop">[^<]*<a href="/web-data-toolkit/example-dashboard/">')      # the shop's story is there now
        for slug, page in self.pages.items():
            ids = re.findall(r'\bid="([^"]+)"', page)
            self.assertEqual(len(ids), len(set(ids)), (slug, [one for one in ids if ids.count(one) > 1][:3]))

    def test_the_days_a_month_leaves_out_are_seen_without_opening_anything(self):
        """BUG-1313: the page said clicks fell 7.1% in November, and that a day is missing was behind Limits."""
        page = self.pages["playbooks/monthly-report"]
        seen = re.sub(r"<details.*?</details>", "", page[page.index('id="example"'):], flags=re.S)
        self.assertLess(seen.index("1 to 29 November 2026. The last day of the month isn't in it"), seen.index("7.1%"))

    def test_the_examples_give_every_file_tool_something_to_show(self):
        data = (self.out / "tool-data.js").read_text(encoding="utf-8")
        self.assertLess(len(data), 300_000)
        for name in ("queries", "dates", "competing", "decay", "seasons", "before", "after", "moves"):
            self.assertIn(f'"{name}": "', data)

    def test_the_home_page_starts_with_the_readers_own_data(self):
        page = self.pages["."]
        main = page[page.index("<main"):page.index("</main>")]
        links = re.findall(r'<a [^>]*href="([^"]+)"', main)
        self.assertEqual(links[:3], ["/web-data-toolkit/tools/search-console-csv-analyser/", "/web-data-toolkit/quick-start/#get-the-toolkit", "/web-data-toolkit/example-dashboard/"])
        lead = re.search(r'<p class="lead">(.*?)</p>', main, re.S)[1]
        self.assertLess(len(lead.split()), 20); self.assertIn("daily data", lead); self.assertNotRegex(lead, "BigQuery|open source|free")
        self.assertRegex(main, r'class="caption"[^>]*>[^<]*free and open source')
        self.assertNotIn("camping", main)                                     # the made-up shop is on the example page
        self.assertRegex(main, r"(?s)<details[^>]*>\s*<summary>Set it up with an AI agent</summary>.*?<pre.*?</details>")
        seen = re.sub(r"<details.*?</details>", "", main, flags=re.S)
        self.assertLess(len(re.sub(r"<[^>]+>", " ", seen).split()), 400)      # it was 986 before v1.4 and 590 in it

    def test_a_cell_is_labelled_with_its_own_column(self):
        cells = re.findall(r'<td role="cell" data-label="([^"]*)">', self.pages["credentials"])
        self.assertEqual(cells[:4], ["Path", "Credential", "File in GSC-setup/", "Search Console access"])

    def test_a_cited_address_is_a_link(self):
        page = self.pages["guides/ui-api-bigquery-differences"]
        self.assertIn('<a href="https://support.google.com/webmasters/answer/7576553">', page)
        for slug, text in self.pages.items():
            rest = re.sub(r"<head>.*?</head>|<pre.*?</pre>|<code>.*?</code>|<a\b.*?</a>", "", text, flags=re.S)
            self.assertNotRegex(rest, r"https?://(?!(www\.)?example\.com)", slug)

    def test_the_sidebar_of_every_page_lists_every_page_and_marks_the_current_one(self):
        for slug, text in self.pages.items():
            if slug == ".":
                self.assertNotIn('class="side"', text)                       # the home page has a layout of its own
                continue
            side = re.search(r'<nav class="side".*?</nav>', text, re.S)[0]
            listed = [s.strip("/") or "." for s in re.findall(r'href="/web-data-toolkit/([^"]*)"', side)]
            self.assertEqual(sorted(listed), sorted(self.pages), slug)
            here = re.findall(r'href="/web-data-toolkit/([^"]*)" aria-current="page"', side)
            self.assertEqual([h.strip("/") or "." for h in here], [slug], slug)
        self.assertIn('class="side"', (self.out / "404.html").read_text())

    def test_a_long_page_lists_its_sections(self):
        for slug, text in self.pages.items():
            heads = re.findall(r'<h2 id="([^"]+)">', text[text.index("<main"):text.index("</main>")])
            toc = re.search(r'<nav class="toc".*?</nav>', text, re.S)
            if len(heads) >= 3 and slug != ".":
                self.assertEqual(re.findall(r'href="#([^"]+)"', toc[0]), heads, slug)

    def test_a_dense_table_becomes_cards_with_every_word_kept(self):
        import layout
        long = "a release (or a redirect; or both); an <code>x; y</code> change &amp; more; " + "words " * 25
        table = f"<table><thead><tr><th>Shape</th><th>Can mean</th><th>Needs</th></tr></thead><tbody><tr><td><strong>Cliff</strong></td><td>{long}</td><td>proof</td></tr></tbody></table>"
        out = layout.shape(table)
        self.assertIn('<section class="card"><h3>Cliff</h3>', out)
        self.assertEqual(re.findall(r"<li>(.*?)</li>", out)[:2], ["A release (or a redirect; or both)", "An <code>x; y</code> change &amp; more"])
        words = lambda t: sorted(re.findall(r"\w+", layout.plain(re.sub(r"<", " <", t)).lower()))
        self.assertEqual(words(out), words(table.replace("Shape", "")))         # the first column is the heading, so its own label goes
        small = "<table><tr><th>a</th><th>b</th><th>c</th></tr><tr><td>1</td><td>2</td><td>3</td></tr></table>"
        kept = layout.shape(small)
        self.assertEqual((kept.count("<tr"), re.findall(r"<td[^>]*>(.*?)</td>", kept)), (2, ["1", "2", "3"]))

    def test_the_guides_show_charts(self):
        for slug, least in (("guides/search-data-charts", 11), ("guides/seo-traffic-diagnosis", 8), ("diagnose-a-traffic-drop", 3), ("guides/search-traffic-statistics", 2)):
            self.assertGreaterEqual(len(re.findall(r"<svg[^>]*role=.?img", self.pages[slug])), least, slug)
        for slug in self.pages:
            if slug.startswith("playbooks/"):
                self.assertIn('<figure class="chart">', self.pages[slug], slug)

    def test_the_report_charts_and_the_diagrams_are_there(self):
        self.assertGreaterEqual(sum('<figure class="chart">' in text for slug, text in self.pages.items() if slug.startswith("reports/")), 30)
        page = self.pages["ways-to-run"]
        self.assertEqual(page.count('class="chart sequence"'), 2); self.assertNotIn("sequenceDiagram", page); self.assertNotIn("sequenceDiagram", self.pages["."])

    def test_a_picture_with_no_row_stops_the_build(self):
        import layout
        table = "<table><thead><tr><th>Q</th><th>A</th><th>B</th></tr></thead><tbody><tr><td>One?</td><td>a</td><td>b</td></tr></tbody></table>"
        self.assertIn("<svg>", layout.shape(table, {"One": "<svg></svg>"}))
        with self.assertRaises(SystemExit):
            layout.shape(table, {"Two": "<svg></svg>"})

    def test_nothing_mentions_bing(self):
        for name, text in [*self.pages.items(), *((p, (ROOT / p).read_text()) for p in ("README.md", "RUNBOOK.md"))]:
            self.assertNotRegex(text, r"(?i)\bbing\b", name)

    def test_next_from_the_first_page_reaches_every_page(self):
        slug, seen = "example-dashboard", ["."]
        while slug and slug not in seen:
            seen.append(slug)
            after = re.search(r'rel="next" href="/web-data-toolkit/([^"]*)"', self.pages[slug])
            slug = after and after[1].strip("/")
        self.assertEqual(sorted(seen), sorted(self.pages))

    def test_no_page_links_to_a_made_up_address(self):
        for slug, text in self.pages.items():
            self.assertNotRegex(text, r'href="https?://(www\.)?example\.com', slug)

    def test_no_page_shows_a_note_an_agent_left_for_itself(self):
        for slug, text in self.pages.items():
            self.assertNotRegex(text, r"(?i)returned 403|to this fetch|not verified|to be checked|the user asks|ask the user|read-on date", slug)

    def test_the_example_dashboard_is_published_and_kept_out_of_search(self):
        page = (self.out / "example-dashboard" / "shop.html").read_text()
        self.assertIn("content=noindex", page); self.assertIn("are made up", page); self.assertNotRegex(page, r"/Users/|/private/|/var/folders")
        self.assertNotIn("shop.html", (self.out / "sitemap.xml").read_text())
        self.assertNotIn("canonical", page)                                   # a page that asks to be left out shouldn't also name another one
        self.assertIn("if(self!==top)document.querySelector('.back').hidden=true", page); self.assertRegex(page, r"<a class=back target=_top[^>]*>Back to")
        self.assertIn("Open full screen", self.pages["example-dashboard"])

    def test_every_sql_report_has_a_page_with_the_sql_it_ships(self):
        for path in [*(ROOT / "queries" / "site").glob("*.sql"), *(ROOT / "queries" / "url").glob("*.sql")]:
            page = self.pages["reports/" + path.stem.replace("_", "-")]
            blocks = [html.unescape(re.sub(r"<[^>]+>", "", b)) for b in re.findall(r'<div class="code">(.*?)</div>', page, re.S)]
            sql = "\n".join(l for l in path.read_text().splitlines() if not l.startswith("--")).strip()
            with self.subTest(report=path.stem):
                if path.stem == "url_appearance_breakdown":                 # BigQuery only
                    self.assertEqual(len(blocks), 1)
                else:
                    self.assertEqual(blocks[0].strip(), sql)
                    self.assertEqual(len(blocks), 2)
                self.assertIn("`your-project.searchconsole.searchdata_", blocks[-1])
                self.assertNotIn("strftime", blocks[-1])

    def test_the_example_is_the_reports_real_output(self):
        # the totals come from the rows of the made-up shop, added up here and not by the report
        import sqlite3
        import showcase
        with tempfile.TemporaryDirectory() as t:
            showcase.history(t)
            db = sqlite3.connect(t + "/history.db")
            days = db.execute("SELECT clicks, impressions, sum_top_position FROM searchdata_site_impression WHERE search_type = 'WEB' "
                              "AND data_date >= '2026-09-01' AND data_date < '2026-10-01'").fetchall()
            db.close()
        clicks, impressions, positions = (sum(column) for column in zip(*days))
        page = self.pages["reports/site-overview"]
        row = re.findall(r"<td[^>]*>(.*?)</td>", page[page.index('id="example"'):])
        for value in (str(clicks), str(impressions), f"{clicks / impressions:.4f}".rstrip("0"), f"{positions / impressions + 1:.2f}".rstrip("0")):
            self.assertIn(value, row)

    def test_the_findings_are_word_for_word_what_the_toolkit_prints(self):
        import contextlib, io
        from toolkit import demo, run
        words = lambda t: re.findall(r"[\w.%+-]+", t)
        with tempfile.TemporaryDirectory() as t:
            demo.make_history(t + "/demo.db"); cfg = demo.demo_config(t + "/demo.db")
            pathlib.Path(t, "config.json").write_text(json.dumps(cfg))
            self.build.showcase.make_growth(t)
            self.build.showcase.make_mixed(t)
            self.build.showcase.make_moved(t)
            for name in self.build.PLAYBOOKS:
                start, end = self.build.PLAYBOOK_DATES[name]; printed = io.StringIO()
                config = f"{t}/{self.build.OTHER_EXAMPLE.get(name, 'config')}.json"
                with contextlib.redirect_stdout(printed):
                    run.main(["ask", name, "--start", start, "--end", end, "--config", config, "--out", t + "/runs"])
                page = self.pages["playbooks/" + name.replace("_", "-")]
                found = re.search(r'<div class="findings">(.*?)</div>\n', page, re.S)[1].replace("Report: ", "")
                shown = words(html.unescape(re.sub(r"<[^>]+>", " ", found)))
                lines = [l for l in printed.getvalue().split("## Runs")[0].splitlines()[1:]]
                want = words(re.sub(r"_source: (.*?)_ *(?=\n|$)", r"\1", re.sub(r"(?m)^(\d+\.|-) |^## |[`*]", "", "\n".join(lines))))
                with self.subTest(playbook=name):
                    self.assertEqual(shown, want)

    def test_a_report_page_has_every_edit_the_sql_file_asks_for(self):
        for path in self.build.Site("unused").reports:
            notes = " ".join(line[3:] for line in (ROOT / path).read_text().split("\n") if line.startswith("-- "))
            page = html.unescape(re.sub(r"<[^>]+>", "", self.pages[self.build.report_slug(path)].split('<h2 id="sql">')[1].split("</p>")[0]))
            for note in re.findall(r"Edit (.+?)\.(?: |$)", notes):
                with self.subTest(path=path, note=note):
                    if "site_url" in note:                                    # the property and the dates, in the page's own words
                        note = "the property and the dates"
                    self.assertIn(note.replace("url pattern", "URL pattern"), page)

    def test_a_playbook_page_prints_a_command_that_has_the_file_it_needs(self):
        # BUG-1311: the audit and the migration pages left out --file, and the set-up steps started without the clone
        import subprocess, tempfile
        with tempfile.TemporaryDirectory() as t:
            subprocess.run([sys.executable, "site/showcase.py", t], cwd=ROOT, check=True, capture_output=True)
            for slug, config, says in (("content-audit", "growth", "No data"), ("migration", "moved", "kept 79.8% of their clicks"), ("monthly-report", "growth", "2026-11-01")):
                config_file = pathlib.Path(t, config + ".json"); settings = json.loads(config_file.read_text())
                settings.pop("files", None); config_file.write_text(json.dumps(settings))      # as for a reader who hasn't put the files in the config
                command = html.unescape(re.sub(r"<[^>]+>", "", re.search(r"<pre.*?</pre>", self.pages["playbooks/" + slug], re.S)[0]))
                words = [str(pathlib.Path(t, w)) if w.endswith(".csv") else w for w in command.replace("\\\n", " ").split()[1:]]
                done = subprocess.run([sys.executable, *words, "--config", str(config_file), "--out", t + "/runs"], cwd=ROOT, capture_output=True, text=True)
                with self.subTest(playbook=slug):
                    self.assertEqual(done.returncode, 0, done.stderr); self.assertIn(says, done.stdout)
        page = self.pages["quick-start"]
        self.assertLess(page.index("git clone"), page.index('id="connect-with-the-api"'))
        self.assertLess(page.index('id="connect-with-the-api"'), page.index('id="use-an-existing-bigquery-export"'))
        self.assertLess(page.index('id="use-an-existing-bigquery-export"'), page.index('id="try-sample-data"'))          # the demo looked compulsory when it was first

    def test_a_link_between_repository_files_goes_to_a_heading_that_is_there(self):
        # AGENTS.md isn't on the site, so the build didn't see that a heading it links to had moved
        listed = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
        files = [ROOT / name for name in listed if name and not name.startswith("site/")]          # the build checks those
        code = lambda text: re.sub(r"(?ms)^```.*?^```", "", text)
        heads = lambda path: {self.build.slugify(re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", head).replace("`", "")) for head in re.findall(r"(?m)^#+ (.+)$", code(path.read_text(encoding="utf-8")))}
        seen = 0
        for path in files:
            for target, anchor in re.findall(r"\]\(([^)#:\s]*\.md)?#([^)\s]+)\)", code(path.read_text(encoding="utf-8"))):
                seen += 1
                with self.subTest(file=str(path.relative_to(ROOT)), link=f"{target}#{anchor}"):
                    self.assertIn(anchor, heads((path.parent / target).resolve() if target else path))
        self.assertGreater(seen, 50)

    def test_the_notes_for_agents_stay_off_the_website(self):
        for name in ("skills/seo-diagnosis/SKILL.md", "docs/questions.md"):
            self.assertIn("<!-- agents -->", (ROOT / name).read_text(encoding="utf-8"))
        for slug, page in self.pages.items():
            with self.subTest(page=slug):
                self.assertNotIn("Triage progress:", page); self.assertNotIn("Go for a playbook if there", page)

    def graph(self, slug):
        return json.loads(re.search(r'application/ld\+json">(.*?)</script>', self.pages[slug], re.S)[1])["@graph"]

    def test_the_structured_data_is_valid_and_names_the_page(self):
        for slug, text in self.pages.items():
            with self.subTest(page=slug):
                graph = self.graph(slug)
                nodes = {node["@id"]: node for node in graph}
                self.assertEqual(len(nodes), len(graph))
                self.assertEqual(text.count('type="application/ld+json"'), 1)
                url = re.search(r'canonical" href="(.*?)"', text)[1]
                page = nodes[url + "#webpage"]
                self.assertEqual(page["url"], url)
                self.assertEqual(nodes[page["isPartOf"]["@id"]]["@type"], "WebSite")
                if slug == ".":
                    self.assertEqual(nodes[page["mainEntity"]["@id"]]["@type"], "SoftwareSourceCode")
                    self.assertNotIn("breadcrumb", page)
                    continue
                trail = nodes[page["breadcrumb"]["@id"]]["itemListElement"]
                self.assertEqual(trail[-1]["item"], url)
                self.assertEqual([item["position"] for item in trail], list(range(1, len(trail) + 1)))
                if slug == "example-dashboard":
                    self.assertNotIn("mainEntity", page)
                    continue
                entity = nodes[page["mainEntity"]["@id"]]
                if slug in ("reports", "playbooks"):
                    self.assertEqual(page["@type"], "CollectionPage")
                    self.assertEqual(entity["@type"], "ItemList")
                    links = re.findall(r'<tr[^>]*><td[^>]*><a href="([^"]+)">([^<]+)</a>', text.split("<main", 1)[1])
                    self.assertGreater(len(links), 0)
                    self.assertEqual(entity["numberOfItems"], len(links))
                    self.assertEqual([(item["position"], item["url"], item["name"]) for item in entity["itemListElement"]],
                                     [(i, self.build.ORIGIN + href, html.unescape(name)) for i, (href, name) in enumerate(links, 1)])
                else:
                    self.assertEqual(entity["@type"], "WebApplication" if slug.startswith("tools/") else "TechArticle")
                    self.assertEqual(entity["mainEntityOfPage"]["@id"], page["@id"])

    def test_every_id_that_the_structured_data_refers_to_is_described_on_the_same_page(self):
        def look(node, described, referred):
            if isinstance(node, dict):
                if "@id" in node:
                    (referred if set(node) == {"@id"} else described).add(node["@id"])
                node = list(node.values())
            if isinstance(node, list):
                for one in node:
                    look(one, described, referred)
        for slug in self.pages:
            described, referred = set(), set()
            look(self.graph(slug), described, referred)
            self.assertTrue(referred, slug)
            self.assertEqual(referred - described, set(), slug)

    def test_the_author_the_publisher_and_the_software_have_the_ids_of_heliacon_com(self):
        home, profile, project = "https://heliacon.com/", "https://heliacon.com/pete-dainty/", "https://heliacon.com/work/web-data-toolkit/"
        for slug, text in self.pages.items():
            with self.subTest(page=slug):
                first = self.graph(slug)[0]
                self.assertEqual((first["author"]["@id"], first["author"]["url"], first["publisher"]["@id"]), (f"{home}#pete-dainty", profile, f"{home}#organization"))
                self.assertNotIn("heliacon.github.io/#person", text); self.assertNotIn("web-data-toolkit/#software", text)
                footer = text[text.index("<footer>"):]
                self.assertIn(f'<a rel="author" href="{profile}">', footer); self.assertIn(f'<a href="{project}">', footer)
                self.assertNotIn("zenodo", text)                              # that DOI is for the first version, under its old name
        software, site, page = self.graph(".")
        self.assertEqual((software["@id"], software["url"], software["subjectOf"]["@id"]), (f"{project}#project", project, site["@id"]))
        self.assertEqual((site["url"], site["about"]["@id"]), ("https://heliacon.github.io/web-data-toolkit/", software["@id"]))

    def test_a_browser_tool_is_an_application_and_no_other_page_is(self):
        for slug, text in self.pages.items():
            apps = [node for node in self.graph(slug) if node["@type"] == "WebApplication"]
            with self.subTest(page=slug):
                self.assertEqual(len(apps), slug.startswith("tools/"))
                for app in apps:
                    self.assertEqual(self.graph(slug)[0]["mainEntity"]["@id"], app["@id"])
                    self.assertEqual(len(app["featureList"]), text.count("data-tool="))
                    for feature in app["featureList"]:
                        self.assertIn(html.escape(feature, quote=False), text)
                    self.assertFalse({"aggregateRating", "review", "offers"} & set(app))

    @unittest.skipUnless(shutil.which("node"), "Node isn't installed")
    def test_the_tools_for_a_browser_agent_give_the_right_answers(self):
        """The scripts in tests/webmcp*.cjs, on the site that was built here. check_webmcp_sql.py runs webmcp-analysis.cjs and its queries."""
        node, out = shutil.which("node"), str(self.out)
        for command in ([node, "tests/webmcp.cjs", out + "/search.json"], [node, "tests/webmcp-calculators.cjs"], [node, "tests/webmcp-prompts.cjs", out],
                        [sys.executable, "tests/check_webmcp_sql.py", out]):
            with self.subTest(script=command[1]):
                done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
                self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-3000:])

    def test_the_queries_for_an_agent_are_only_loaded_when_one_asks(self):
        for slug, text in self.pages.items():
            self.assertNotIn("webmcp-sql.js", text, slug)
            self.assertEqual("/webmcp.js" in text, slug.startswith("tools/"), slug)
        self.assertTrue((self.out / "webmcp-sql.js").read_text(encoding="utf-8").startswith("window.WDT_SQL = {"))

    def test_the_counts_come_from_the_list_and_say_what_they_count(self):
        rows = self.pages["reports"].count(" data-about=")
        held = [int(n) for n in re.findall(r"<span>(\d+)</span></a>", re.search(r'<nav class="jump".*?</nav>', self.pages["reports"], re.S)[0])]
        self.assertEqual((sum(held), held[0], held[3]), (rows, sum(slug.startswith("playbooks/") for slug in self.pages), len(list((ROOT / "queries").glob("site/**/*.sql")) + list((ROOT / "queries").glob("url/**/*.sql")))))
        self.assertNotRegex(self.pages["."], rf"\b({rows}|{held[3]}) (entries|are plain SQL)")          # the counts are with the list

    def test_every_chart_says_that_it_is_sample_data(self):
        captions = [(slug, one) for slug, text in self.pages.items() for one in re.findall(r"<figcaption>(.*?)</figcaption>", text, re.S)]
        self.assertGreater(len(captions), 50)
        self.assertEqual([one for one in captions if "sample data" not in one[1].lower()], [])

    def test_no_local_path_or_raw_markdown_reaches_a_page(self):
        for slug, text in self.pages.items():
            self.assertNotRegex(text, r"/Users/|/private/|/var/folders|_source:|\\\|", slug)

    def test_a_link_that_goes_nowhere_stops_the_build(self):
        site = self.build.Site(self.out)
        with self.assertRaises(SystemExit):
            site.resolve("no-such-file.md", "docs/quick-start.md")
        page = self.out / "glossary" / "index.html"; good = page.read_text()
        try:
            page.write_text(good + '<a href="/web-data-toolkit/quick-start/#no-such-heading">x</a>')
            with self.assertRaises(SystemExit):
                site.check()
        finally:
            page.write_text(good)
        site.check()

    def test_a_build_error_says_what_to_fix(self):
        site = self.build.Site(self.out)
        with self.assertRaisesRegex(SystemExit, "/x: the description has 5 characters and it takes 50 to 160: short"):
            site.page("x", "A title", "short", "", ["README.md"])
        with self.assertRaisesRegex(SystemExit, "the chart adds up to 3 and 2 clicks, the table says 9 and 2"):
            self.build.figures.compare("a report", [{"clicks_now": 9, "clicks_prev": 2}], ([1, 2], [1, 1]))

    def test_the_build_never_relies_on_assert(self):
        """python -O leaves asserts out, and a bare one doesn't say what is wrong."""
        for path in (ROOT / "site").glob("*.py"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?m)^\s*assert\b", path.name)

    def test_it_will_not_delete_a_folder_it_did_not_make(self):
        with tempfile.TemporaryDirectory() as t:
            (pathlib.Path(t) / "keep.txt").write_text("x")
            with self.assertRaises(SystemExit):
                self.build.main(t)
            self.assertTrue((pathlib.Path(t) / "keep.txt").exists())
        for made_here, extra in ((False, ".nojekyll"), (True, ".git")):          # any GitHub Pages checkout has these
            with tempfile.TemporaryDirectory() as t, self.subTest(extra=extra):
                folder = pathlib.Path(t)
                for name in ("keep.txt", extra, *([self.build.MARKER] if made_here else [])):
                    (folder / name).write_text("x")
                with self.assertRaises(SystemExit):
                    self.build.main(t)
                self.assertTrue((folder / "keep.txt").exists())

    def test_an_example_names_the_url_pattern_it_used(self):
        for path in self.build.Site("unused").reports:
            page = self.pages[self.build.report_slug(path)]
            if 'id="example"' in page:
                with self.subTest(path=path):
                    self.assertEqual("/blog/%" in (ROOT / path).read_text(), "The sample is for the URL pattern" in page)

    def test_no_list_is_left_as_text(self):
        for slug, page in self.pages.items():
            with self.subTest(page=slug):
                self.assertNotRegex(page, r"<p>[^<]*(?:<(?!/p>)[^>]*>[^<]*)*\n- ")


if __name__ == "__main__":
    unittest.main()
