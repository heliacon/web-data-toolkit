"""The doctor, the repair, the update and the texts about them. tests/test_install.py runs them in a real environment."""
import contextlib
import io
import json
import pathlib
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from toolkit import database, demo, doctor, environment as E, repair, update  # noqa: E402
from toolkit.mcp_server import VERSION  # noqa: E402

read = lambda name: (ROOT / name).read_text(encoding="utf-8")


def printed(command, *words):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        status = command.main(list(words))
    return status, out.getvalue()


class Folder(unittest.TestCase):
    """A copy of the files that the checks read, with a sample."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = pathlib.Path(tmp.name).resolve()
        for name in ("GSC-setup", "queries", "toolkit", "site"):
            shutil.copytree(ROOT / name, self.folder / name, ignore=shutil.ignore_patterns("__pycache__", "config.json", "*.db", "client_secret.json", "service_account.json", "token.json"))
        shutil.copy2(ROOT / "requirements.txt", self.folder)
        for name, value in (("ROOT", self.folder), ("VENV", self.folder / ".venv")):
            patch = mock.patch.object(E, name, value)
            patch.start(); self.addCleanup(patch.stop)
        with contextlib.redirect_stdout(io.StringIO()):
            demo.main(str(self.folder / "demo"))
        self.db, self.config = self.folder / "demo" / "demo.db", self.folder / "toolkit" / "config.json"
        shutil.copy2(self.folder / "demo" / "config.json", self.config)

    def change(self, **entries):
        self.config.write_text(json.dumps(dict(json.loads(self.config.read_text()), **entries)))

    def found(self, name):
        return next(result for result in doctor.check() if result["name"] == name)

    def sql(self, *statements):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            for statement in statements:
                db.execute(statement)
            db.commit()


class Doctor(Folder):
    def test_every_check_says_what_it_found(self):
        status, said = printed(doctor, "--json")
        answer = json.loads(said)
        self.assertEqual(answer["version"], VERSION)
        states = {check["name"]: (check["status"], check.get("code")) for check in answer["checks"]}
        self.assertEqual(states, {"Python": ("ok", None), "Environment": ("problem", "WDT104"), "Configuration": ("ok", None), "Database": ("ok", None),
                                  "Reports": ("ok", None), "Dashboard": ("ok", None), "Google": ("not set up", None)})
        self.assertEqual((status, answer["problems"]), (1, 1))

    def test_it_never_prints_a_secret_or_the_property(self):
        secret, hook = "GOCSPX-this-is-secret", "https://hooks.example.org/T0/very-secret"
        for name in ("client_secret.json", "token.json"):
            (self.folder / "GSC-setup" / name).write_text(json.dumps({"secret": secret}))
        for entries in ({"notify": {"webhook": hook}}, {"notify": {"webhook": hook, "name": 5}}, {"site_url": "sc-domain:private-name.example", "tests": "private-name"},
                        {"site_url": ["sc-domain:private-name.example"]}, {"notify": hook}):
            with self.subTest(entries=entries):
                self.change(**entries)
                for words in ((), ("--json",)):
                    _status, said = printed(doctor, *words)
                    for private in (secret, "very-secret", "private-name", str(pathlib.Path.home())):
                        self.assertNotIn(private, said)
                    self.assertIn("client_secret.json is there, and an earlier sign-in is saved", said)

    def test_each_problem_has_its_code(self):
        cases = {"WDT202": lambda: self.change(sqlite_db="no/such.db"),
                 "WDT203": lambda: self.db.write_bytes(b"not a database" * 100),
                 "WDT204": lambda: self.sql("ALTER TABLE searchdata_site_impression DROP COLUMN clicks"),
                 "WDT205": lambda: self.sql("PRAGMA user_version = 9")}
        good, config = self.db.read_bytes(), self.config.read_text()
        for code, damage in cases.items():
            with self.subTest(code=code):
                self.db.write_bytes(good); self.config.write_text(config)
                damage()
                self.assertEqual(self.found("Database").get("code"), code)
        self.config.write_text("{")
        self.assertEqual(self.found("Configuration")["code"], "WDT201")
        self.assertEqual(self.found("Database")["status"], "not set up")          # one problem is named once
        (self.folder / "queries" / "site" / "site_overview.sql").unlink()
        self.assertEqual(self.found("Reports")["code"], "WDT301")
        (self.folder / "GSC-setup" / "service_account.json").touch()
        self.assertEqual(self.found("Google")["code"], "WDT401")
        (self.folder / "toolkit" / "web" / "dashboard.css").unlink()
        self.assertEqual(self.found("Dashboard")["code"], "WDT302")

    def test_an_old_python_is_told_where_the_new_one_is(self):
        with mock.patch.object(sys, "version_info", (3, 9, 6)):
            results = doctor.check()
        self.assertEqual([(result["name"], result["code"]) for result in results], [("Python", "WDT101")])

    def test_it_changes_nothing(self):
        before = {path: path.stat().st_mtime_ns for path in self.folder.rglob("*") if "__pycache__" not in path.parts}
        printed(doctor); printed(repair); printed(update)
        after = {path: path.stat().st_mtime_ns for path in self.folder.rglob("*") if "__pycache__" not in path.parts}
        before.pop(self.folder / "toolkit", None); after.pop(self.folder / "toolkit", None)          # Python writes its cache in there
        self.assertEqual(before, after)


class Environment(Folder):
    def test_a_python_that_cannot_make_an_environment_leaves_nothing_behind(self):
        with mock.patch.object(E, "can_make", return_value=False), self.assertRaises(E.Problem) as raised:
            E.make_ready(lambda _text: None)
        self.assertEqual(raised.exception.code, "WDT102")
        self.assertFalse(E.VENV.exists())

    def test_a_file_in_its_place_is_not_removed(self):
        E.VENV.write_text("mine")
        with self.assertRaises(E.Problem) as raised:
            E.make_ready(lambda _text: None)
        self.assertEqual((raised.exception.code, E.VENV.read_text()), ("WDT105", "mine"))

    def test_an_installed_package_has_to_be_new_enough_and_import(self):
        good = {name: {"version": lowest, "error": None} for name, lowest in E.requirements().items()}
        self.assertEqual(E.faults({"packages": good}), {})
        self.assertEqual(E.faults({"packages": dict(good, requests={"version": "2.9.0", "error": None})}), {"requests": "is version 2.9.0 and 2.33.0 or later is needed"})
        self.assertEqual(E.faults({"packages": dict(good, requests={"version": "2.100", "error": "ImportError"})}), {"requests": "does not import (ImportError)"})

    def test_a_conflict_is_a_problem(self):
        good = {"version": [3, 12, 0], "base": sys.executable, "pip": True, "packages": {name: {"version": lowest, "error": None} for name, lowest in E.requirements().items()}}
        E.env_python().parent.mkdir(parents=True)
        (E.env_python().parent / ("Activate.ps1" if E.WINDOWS else "activate")).touch()
        with mock.patch.object(E, "look", return_value=good), mock.patch.object(E, "conflicts", return_value="a needs b"):
            self.assertEqual(E.examine()[0].code, "WDT108")
        with mock.patch.object(E, "look", return_value=dict(good, version=[3, 9, 6])):
            problem, found = E.examine()
            self.assertEqual(problem.code, "WDT106")
            self.assertTrue(E.must_be_replaced(problem, found))

    def test_every_requirement_has_an_import(self):
        self.assertEqual(set(E.requirements()), set(E.IMPORTS))
        self.assertEqual(len(E.requirements()), len(re.findall(r"(?m)^[a-z]", read("requirements.txt"))))

    def test_a_path_is_quoted_for_its_shell(self):
        for windows, path, expected in ((False, "/a b/it's", "'/a b/it'\"'\"'s'"), (False, "/plain", "/plain"), (True, "C:\\new user\\x", '"C:\\new user\\x"'),
                                        (True, "C:\\x", "C:\\x"), (True, "C:\\$HOME\\it's", "'C:\\$HOME\\it''s'"), (True, "C:\\a&b", '"C:\\a&b"')):
            with self.subTest(path=path), mock.patch.object(E, "WINDOWS", windows):
                self.assertEqual(E.quoted(path), expected)


class Update(Folder):
    def setUp(self):
        super().setUp()
        for name in ("make_ready", "pip_install"):
            patch = mock.patch.object(E, name)
            setattr(self, name, patch.start()); self.addCleanup(patch.stop)
        patch = mock.patch.object(E, "examine", return_value=(None, {"version": [3, 12, 0]}))
        patch.start(); self.addCleanup(patch.stop)

    def test_a_database_of_a_newer_release_stops_it_before_any_change(self):
        self.sql("PRAGMA user_version = 9")
        for words in ((), ("--write",)):
            status, said = printed(update, *words)
            self.assertEqual(status, 1)
            self.assertIn("ERROR WDT205: ", said); self.assertNotIn("is complete", said)
        self.assertFalse((self.folder / "backups").exists())
        self.pip_install.assert_not_called()

    def test_a_migration_has_a_copy_first_and_a_failure_changes_nothing(self):
        version = lambda path: contextlib.closing(sqlite3.connect(path))
        with mock.patch.object(database, "SCHEMA_VERSION", 2):
            with mock.patch.object(database, "MIGRATIONS", {2: ["ALTER TABLE searchdata_site_impression ADD COLUMN extra", "not SQL"]}):
                status, said = printed(update, "--write")
                self.assertEqual(status, 1)
                self.assertIn("ERROR WDT206: ", said); self.assertNotIn("is complete", said)
                with version(self.db) as db:
                    self.assertNotIn("extra", database.columns(db)["searchdata_site_impression"])
            shutil.rmtree(self.folder / "backups")
            with mock.patch.object(database, "MIGRATIONS", {2: ["ALTER TABLE searchdata_site_impression ADD COLUMN extra"]}):
                self.assertIn("migrate it from schema version 1 to 2", printed(update)[1])
                status, said = printed(update, "--write")
                self.assertEqual(status, 0, said)
                self.assertIn(f"The update to {VERSION} is complete.", said)
        with version(self.db) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
        copy, = self.folder.glob("backups/*/demo.db")
        with version(copy) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)

    def test_the_backup_has_no_credentials(self):
        (self.folder / "GSC-setup" / "client_secret.json").write_text("{}")
        self.assertEqual(printed(update, "--backup")[0], 0)
        self.assertEqual({path.name for path in self.folder.glob("backups/*/*")}, {"config.json", "basic_gsc_pull.py", "basic_big_query_pull.py"})
        self.pip_install.assert_not_called()


class Texts(unittest.TestCase):
    def test_the_guide_has_every_code_and_no_other(self):
        code = "".join(path.read_text(encoding="utf-8") for path in [*(ROOT / "toolkit").glob("*.py"), ROOT / "setup.sh", ROOT / "setup.ps1"])
        listed = re.findall(r"(?m)^\| (WDT\d+) \|", read("docs/install.md"))
        self.assertEqual(listed, sorted(set(re.findall(r"WDT\d{3}", code))))

    def test_every_clone_command_names_this_release(self):
        seen = 0
        for path in [ROOT / "README.md", ROOT / "AGENTS.md", *(ROOT / "docs").glob("*.md"), *(ROOT / "site").glob("*.md")]:
            for line in re.findall(r"(?m)^git clone .*$", path.read_text(encoding="utf-8")):
                with self.subTest(file=path.name):
                    self.assertEqual(line, f"git clone --branch v{VERSION} https://github.com/heliacon/web-data-toolkit.git")
                seen += 1
        self.assertGreaterEqual(seen, 7)
        self.assertIn(f"/refs/tags/v{VERSION}.zip", read("docs/install.md"))

    def test_an_agent_offers_the_sample_before_it_asks_anything(self):
        text = read("AGENTS.md")
        steps = [text.index(words) for words in ("**Try sample data.**", "./setup.sh\n", "stop here.**", "Which Search Console property?", "Which credential method?")]
        self.assertEqual(steps, sorted(steps))
        for name in ("AGENTS.md", "README.md", "docs/prompts.md", "docs/agents.md", "docs/quick-start.md"):
            self.assertNotRegex(read(name), r"--yes|-Yes\b", name)

    def test_the_agent_prompt_is_the_same_everywhere(self):
        prompt = re.search(r"paste this:\n\n```\n(.*?)```", read("README.md"), re.S)[1]
        self.assertIn("sample data only", prompt); self.assertIn(f"v{VERSION}", prompt); self.assertIn("Stop there.", prompt)
        for name in ("docs/prompts.md", "docs/agents.md"):
            self.assertIn(prompt, read(name), name)

    def test_no_workflow_publishes_the_website(self):
        for path in (ROOT / ".github" / "workflows").glob("*.yml"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"deploy-pages|upload-pages-artifact|pages: write|id-token", path.name)

    def test_powershell_5_can_read_its_script(self):
        (ROOT / "setup.ps1").read_bytes().decode("ascii")          # without a byte order mark it takes other text for the computer's own code page


if __name__ == "__main__":
    unittest.main()
