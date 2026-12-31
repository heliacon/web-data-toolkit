"""docs/tutorial.md and docs/quick-start.md quote real output from the demo data. Each quoted line must still be what
the toolkit prints, so the docs cannot drift from the code."""
import csv
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class DocsMatchOutput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        subprocess.run([sys.executable, "-m", "toolkit.demo", str(t / "demo")], cwd=ROOT, check=True, capture_output=True)
        base = ["--config", str(t / "demo" / "config.json"), "--out", str(t / "runs")]
        go = lambda *a: subprocess.run([sys.executable, "-m", "toolkit.run", *a, *base], cwd=ROOT, capture_output=True,
                                       text=True, check=True).stdout
        cls.out = "\n".join([
            go("run", "overview", "--start", "2026-11-03", "--end", "2026-11-30"),
            go("ask", "traffic_change", "--start", "2026-11-03", "--end", "2026-11-30"),
            go("run", "outlier_drivers", "--day", "2026-10-20", "--start", "2026-10-06", "--end", "2026-11-02"),
            go("ask", "diagnose", "--start", "2026-11-10", "--end", "2026-11-30"),
            go("ask", "update_impact", "--start", "2026-10-01", "--end", "2026-11-30"),
            go("record", "--start", "2026-10-01", "--end", "2026-10-31", "--label", "October 2026"),
            go("check")])
        cls.flat = " ".join(cls.out.split())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def quoted(self, page):
        """Every line inside a fenced output block that is not a command, split at '...' into checkable pieces."""
        lines, inside, cmd = [], False, False
        for l in (ROOT / "docs" / page).read_text().splitlines():
            if l.startswith("```"):
                inside = not inside; cmd = False; continue
            if not inside: continue
            if l.startswith(("python3 ", "git ", "cd ", "  --", "./", "cp ", "source ", "python ")) or cmd:
                cmd = l.rstrip().endswith("\\"); continue
            lines += [p.strip() for p in l.split("...") if len(p.strip()) > 6]
        return lines

    def test_tutorial_quotes_are_real_output(self):
        for piece in self.quoted("tutorial.md"):
            with self.subTest(piece=piece):
                self.assertIn(" ".join(piece.split()), self.flat)

    def test_quick_start_quote_is_real_output(self):
        for piece in self.quoted("quick-start.md"):
            with self.subTest(piece=piece):
                self.assertIn(" ".join(piece.split()), self.flat)


class AiSearchGuide(unittest.TestCase):
    """docs/ai-search.md quotes the example shop, and docs/conversational-queries.md shows the default signals and an example config that must load."""
    TEXT = (ROOT / "docs" / "ai-search.md").read_text() + (ROOT / "docs" / "conversational-queries.md").read_text()

    def test_the_quoted_output_is_real(self):
        import re
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([sys.executable, "site/showcase.py", f"{folder}/shop"], cwd=ROOT, check=True, capture_output=True)
            out = subprocess.run([sys.executable, "-m", "toolkit.run", "run", "ai_share", "--start", "2026-05-18", "--end", "2026-11-29",
                                  "--config", f"{folder}/shop/config.json", "--out", f"{folder}/runs"], cwd=ROOT, check=True, capture_output=True, text=True).stdout
        quoted = re.findall(r"^AI share of .*$", self.TEXT, re.M)
        self.assertEqual(len(quoted), 2)
        for line in quoted:
            self.assertIn(line, out)

    def test_the_signals_and_the_config_example_work(self):
        import json, re
        sys.path.insert(0, str(ROOT))
        from toolkit.reports import CONVERSATIONAL, conversational_patterns
        rows = re.findall(r"^\| `(\w+)` \| .*? \| `(.*?)` \|$", self.TEXT, re.M)
        self.assertEqual([name for name, _example in rows], list(CONVERSATIONAL))
        for name, example in rows:
            self.assertRegex(example, "(?i)" + CONVERSATIONAL[name])
        for pattern in CONVERSATIONAL.values():             # the regex to paste into Search Console is the one the report uses
            self.assertIn(f"```\n{pattern}\n```", self.TEXT)
        block = re.search(r'^"query_classes": \{.*?^\}', self.TEXT, re.M | re.S).group(0)
        self.assertEqual(list(conversational_patterns(json.loads("{" + block + "}"))), ["question", "compare", "long"])


class GuideTables(unittest.TestCase):
    """The guides quote the example shop. Each row of a table that follows a command must be in that command's result."""
    CONFIG = re.compile(r"--config demo/shop/(growth|mixed|moved|years|trends)\.json")
    COMMAND = re.compile(r"```\n(python3 -m toolkit\.run (?:run|ask) .*?)```", re.S)

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = pathlib.Path(cls.tmp.name)
        subprocess.run([sys.executable, "site/showcase.py", str(cls.folder)], cwd=ROOT, check=True, capture_output=True)
        cls.guides = [path for path in sorted((ROOT / "docs").glob("*.md")) if cls.CONFIG.search(path.read_text(encoding="utf-8"))]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def output(self, command, example="growth"):
        """What the command prints and the rows of its result.csv, on one of the example sites."""
        words = command.replace("\\\n", " ").split()[1:]
        words = [str(self.folder / word) if (self.folder / word).is_file() else word for word in words]      # the reader's pages.csv is the shop's here
        done = subprocess.run([sys.executable, *words, "--config", str(self.folder / f"{example}.json"), "--out", str(self.folder / "runs")], cwd=ROOT, check=True, capture_output=True, text=True).stdout
        if " ask " in command:
            return done, []
        saved = pathlib.Path(re.search(r"^saved: (.+)$", done, re.M).group(1))
        with open((ROOT / saved) / "result.csv", newline="", encoding="utf-8") as file:
            return done, list(csv.DictReader(file))

    def test_every_quoted_row_is_in_the_result(self):
        checked = {}
        for path in self.guides:
            for match in self.COMMAND.finditer(path.read_text(encoding="utf-8")):
                after = match.string[match.end():].split("\n```\n")[0].split("\n## ")[0]
                table = re.search(r"^\|.*(?:\n\|.*)+", after, re.M)
                if not table or ".run run " not in match.group(1):
                    continue
                names, _line, *rows = [[cell.strip().strip("`") for cell in line.strip("|").split("|")] for line in table.group(0).split("\n")]
                result = self.output(match.group(1), self.CONFIG.search(match.string)[1])[1]
                if not set(names) & set(result[0]):               # a table that explains the columns
                    continue
                self.assertLessEqual(set(names), set(result[0]), path.name)
                real = {tuple(row[name] for name in names) for row in result}
                for row in rows:
                    with self.subTest(guide=path.name, row=row):
                        self.assertIn(tuple(row), real)
                        checked[path.name] = checked.get(path.name, 0) + 1
        self.assertEqual(len(checked), 21, checked)

    def test_the_sample_commands_are_the_ones_in_the_guide(self):
        """The block for sample data repeats commands from the page, with the shop's config and files."""
        plain = lambda command: " ".join(re.sub(r" --config \S+", "", " ".join(command.replace("\\\n", " ").split())).replace("demo/shop/", "").split())
        blocks = 0
        for path in self.guides:
            text = path.read_text(encoding="utf-8")
            sample = re.search(r"<summary>Use sample data</summary>.*?</details>", text, re.S)
            self.assertIsNotNone(sample, path.name)
            body = "\n".join(re.findall(r"```\n(.*?)```", text.replace(sample[0], ""), re.S)).replace("\\\n", " ").split("\n")
            for line in re.search(r"```\n(.*?)```", sample[0], re.S)[1].replace("\\\n", " ").strip().split("\n")[1:]:
                with self.subTest(guide=path.name, command=line):
                    self.assertIn(plain(line), [plain(one) for one in body])
            blocks += 1
        self.assertGreaterEqual(blocks, 21)

    def test_the_list_of_pages_is_what_the_playbook_prints(self):
        text = (ROOT / "docs" / "pages-to-work-on.md").read_text(encoding="utf-8")
        printed = self.output(self.COMMAND.search(text).group(1))[0]
        quoted = re.findall(r"^\| (https\S+) \| ([\d,]+) \| (.+) \|$", text, re.M)
        self.assertEqual(len(quoted), 5)
        for page, clicks, why in quoted:
            self.assertIn(f"- {page}: could be about {clicks} more clicks a month. {why}\n", printed)
        from toolkit.opportunities import WHAT
        for name in WHAT.values():                                # every kind of finding is explained
            self.assertIn(f"| {name} |", text)


    def test_the_explanations_are_what_the_playbook_prints(self):
        text = (ROOT / "docs" / "metrics-that-disagree.md").read_text(encoding="utf-8")
        printed = self.output(self.COMMAND.search(text).group(1), "mixed")[0]
        summary = re.findall(r"^> (- .+)$", text, re.M)
        self.assertEqual(printed.split("## In short\n\n")[1].split("\n\n")[0].split("\n"), summary)
        rows = re.findall(r"^\| ([^|]+) \| ([-+][\d.,]+ [a-z ]+) \| ([-+][\d.,]+ [a-z ]+)? ?\|$", text, re.M)
        self.assertEqual(len(rows), 2)
        for explanation, fits, against in rows:
            line = next(line for line in printed.split("\n") if explanation in line)
            self.assertIn(fits, line.split("For: ")[1].split(" Against:")[0])
            self.assertIn(against, line.split("Against: ")[1] if against else line)
        from toolkit.explain import PATTERNS
        for _needs, words, _numbers in PATTERNS.values():         # every pattern is in the guide
            self.assertIn(f"| {words} |", text)


    def test_the_audit_and_the_migration_say_what_the_guides_quote(self):
        text = (ROOT / "docs" / "content-audit.md").read_text(encoding="utf-8")
        printed = self.output(self.COMMAND.search(text).group(1))[0]
        quoted = re.findall(r"^\| ([A-Z][a-z ]+) \| ([\d,]+) \| ([\d,]+) \|$", text, re.M)
        self.assertEqual(len(quoted), len(re.findall(r"^\d+\. .*pages?.*clicks\.", printed, re.M)))
        for group, pages, clicks in quoted:
            self.assertRegex(printed, rf"\d+\. {group} \(.*?\): {pages} pages? with {clicks} clicks\.")
        from toolkit.audit import GROUPS
        for name in GROUPS:                                       # every group is explained
            self.assertIn(f"\n| {name.capitalize()} | ", text.split("## What each group means")[1])
        printed = self.output(self.COMMAND.search((ROOT / "docs" / "site-migration.md").read_text(encoding="utf-8")).group(1), "moved")[0]
        for piece in ("kept 79.8% of their clicks a day", "are at 100.3% of theirs", "moved to the new address", "has 3 and kept 43.9%", "has https://www.example.com/ and not", "Not found (404)"):
            self.assertIn(piece, printed)


class QuestionsPage(unittest.TestCase):
    """docs/questions.md answers each question from the companion article with a playbook, report or SQL file:
    every one it names must exist (ROADMAP S21)."""
    def test_every_named_playbook_report_and_file_exists(self):
        sys.path.insert(0, str(ROOT))
        from toolkit.playbooks import PLAYBOOKS
        from toolkit.reports import REPORTS
        import re
        text = (ROOT / "docs" / "questions.md").read_text()
        asks = re.findall(r"`ask (\w+)", text); runs = re.findall(r"`run (\w+)", text)
        files = re.findall(r"`((?:queries|GSC-setup)/[\w/.-]+)`", text)
        self.assertGreater(len(asks) + len(runs) + len(files), 15)
        for p in asks: self.assertIn(p, PLAYBOOKS)
        for r in runs: self.assertIn(r, REPORTS)
        for f in files: self.assertTrue((ROOT / f).exists(), f)
        self.assertIn("event add", text); self.assertIn("`impact`", text)


class InstallPrompt(unittest.TestCase):
    def test_the_prompt_library_carries_the_readme_install_prompt(self):
        import re
        readme = (ROOT / "README.md").read_text()
        prompt = re.search(r"Open the agent in the folder you want the toolkit in and paste this:\n\n```\n(.*?)```", readme, re.S).group(1)
        self.assertIn("dashboard --serve", prompt)
        self.assertIn(prompt, (ROOT / "docs" / "prompts.md").read_text())


class Release(unittest.TestCase):
    def test_the_citation_file_has_the_version_of_the_code(self):
        from toolkit.mcp_server import VERSION
        text = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
        own, _, earlier = text.partition("references:")
        self.assertIn(f'\nversion: "{VERSION}"\n', own); self.assertRegex(own, r'\ndate-released: "\d{4}-\d\d-\d\d"\n')
        self.assertNotIn("doi", own.lower()); self.assertIn("Search Console Stack", earlier)      # the DOI is for the first version only
        self.assertIn(f"| v{VERSION} |", (ROOT / "docs" / "ROADMAP.md").read_text(encoding="utf-8"))

    def test_a_test_that_finds_nothing_is_never_called_normal(self):
        # BUG-1318: "within normal variation" reads as proof that nothing changed
        files = [path for folder in ("toolkit", "docs", "skills", "kb", "site") for path in (ROOT / folder).rglob("*") if path.suffix in (".py", ".md", ".js") and "gates" not in path.parts]
        self.assertGreater(len(files), 80)
        for path in [*files, ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "RUNBOOK.md"]:
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?i)within normal (day-to-day )?variation|nothing to explain yet", path.name)

    def test_the_text_about_your_data_names_what_leaves(self):
        # BUG-1319
        for name in ("README.md", "site/home.md", "AGENTS.md", "docs/agents.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(file=name):
                self.assertRegex(text, r"hosted (AI )?(model|agent)"); self.assertNotRegex(text, r"(?i)(doesn't|don't) send (it|your data) anywhere")


class SkillDescriptions(unittest.TestCase):
    def test_a_skill_description_is_one_line(self):
        # an agent reads the frontmatter to decide when to load the skill, and a wrapped description is lost
        for path in sorted((ROOT / "skills").glob("*/SKILL.md")):
            with self.subTest(skill=path.parent.name):
                lines = path.read_text(encoding="utf-8").split("\n")
                self.assertEqual((lines[0], lines[3]), ("---", "---"))
                self.assertEqual(lines[1], f"name: {path.parent.name}")
                self.assertRegex(lines[2], r"^description: .{200,}")


    def test_the_messages_in_the_troubleshooting_tables_are_ones_the_code_gives(self):
        code = "".join(p.read_text(encoding="utf-8") for folder in ("toolkit", "GSC-setup") for p in (ROOT / folder).glob("*.py"))
        guides = 0
        for path in (ROOT / "docs").glob("*.md"):
            _, found, table = path.read_text(encoding="utf-8").partition("## If it doesn't work\n")
            guides += bool(found)
            for message in re.findall(r"^\| `(.+?)` \|", table.split("\n## ")[0], re.M):
                with self.subTest(guide=path.name, message=message):
                    self.assertIn(re.sub(r"^\d+ ", "", message), code)
        self.assertEqual(guides, 28)
