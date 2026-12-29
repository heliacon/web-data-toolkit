"""Files and databases are closed. An unclosed one can't fail a test by itself, because Python only prints a warning."""
import ast
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def left_open(source):
    """The lines that call open() or sqlite3.connect() where nothing is sure to close it."""
    tree = ast.parse(source)
    closed = {id(node) for item in ast.walk(tree) if isinstance(item, ast.withitem) for node in ast.walk(item.context_expr)}
    # "with connect() as db" only saves the changes, so it needs closing() round it
    saved_only = {id(item.context_expr) for item in ast.walk(tree) if isinstance(item, ast.withitem)}
    shut = {id(node.func.value) and node.func.value.id for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "close" and isinstance(node.func.value, ast.Name)}
    stored = {id(node.value): node.targets[0].id for node in ast.walk(tree) if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Tuple) and isinstance(node.targets[0], ast.Tuple):
            stored.update({id(value): name.id for value, name in zip(node.value.elts, node.targets[0].elts) if isinstance(name, ast.Name)})
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
        owner = getattr(getattr(node.func, "value", None), "id", "")
        if name == "open" and (isinstance(node.func, ast.Name) or owner in ("gzip", "io")) and id(node) not in closed:
            yield node.lineno
        if name == "connect" and owner == "sqlite3" and (id(node) in saved_only or id(node) not in closed and stored.get(id(node)) not in shut):
            yield node.lineno


class Files(unittest.TestCase):
    def test_the_check_finds_what_it_should(self):
        for source, lines in (("rows = open('a').read()", [1]), ("with open('a') as f:\n    f.read()", []),
                              ("import sqlite3\nwith sqlite3.connect('a') as db:\n    pass", [2]), ("import sqlite3\ndb = sqlite3.connect('a')", [2]),
                              ("import sqlite3\nwith closing(sqlite3.connect('a')) as db, db:\n    pass", []),
                              ("import sqlite3\ndb = sqlite3.connect('a')\ndb.close()", [])):
            with self.subTest(source=source):
                self.assertEqual(list(left_open(source)), lines)

    def test_every_file_and_database_is_closed(self):
        for folder in ("toolkit", "GSC-setup", "site") if sys.version_info >= (3, 12) else ("toolkit", "GSC-setup"):      # site/ is written for 3.12
            for path in (ROOT / folder).glob("*.py"):
                if path.name == "basic_bing_pull.py":
                    continue
                with self.subTest(file=str(path.relative_to(ROOT))):
                    self.assertEqual(list(left_open(path.read_text(encoding="utf-8"))), [])

    def test_a_whole_run_gives_no_warning(self):
        with tempfile.TemporaryDirectory() as folder:
            go = lambda *command: subprocess.run([sys.executable, "-W", "always::ResourceWarning", "-m", *command], cwd=ROOT, check=True, capture_output=True, text=True,
                                                 env={**os.environ, "PYTHONWARNINGS": "always::ResourceWarning"}).stderr
            config, runs = f"{folder}/demo/config.json", f"{folder}/runs"
            said = go("toolkit.demo", f"{folder}/demo")
            said += go("toolkit.run", "ask", "traffic_change", "--start", "2026-11-03", "--end", "2026-11-30", "--config", config, "--out", runs)
            for action in ("render", "pack"):
                said += go("toolkit.run", action, str(next(pathlib.Path(runs).iterdir())), "--config", config)
            self.assertNotIn("ResourceWarning", said)


class Layers(unittest.TestCase):
    """Fetching, calculating and drawing stay apart, so one can change without the others."""
    @classmethod
    def setUpClass(cls):
        cls.uses = {}
        for path in (ROOT / "toolkit").glob("*.py"):
            found = set()
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.level:
                    found |= {node.module} if node.module else {name.name for name in node.names}
            cls.uses[path.stem] = found

    def reached(self, module):
        seen, left = set(), [module]
        while left:
            for name in self.uses.get(left.pop(), ()):
                if name not in seen:
                    seen.add(name); left.append(name)
        return seen

    def test_no_module_needs_itself(self):
        loops = {name for name in self.uses if name in self.reached(name)}
        self.assertEqual(loops, {"reports", "insights", "cohorts", "rankings", "scenarios", "explore", "content", "indexing", "moves", "outside", "trends"})           # these add their reports to the list in reports

    def test_calculating_and_drawing_never_fetch(self):
        for module in ("charts", "measures", "stats", "findings", "playbooks", "diagnose"):
            self.assertEqual(self.reached(module) & {"fetch", "saved", "run", "serve", "dashboard", "render"}, set(), module)
        self.assertNotIn("charts", self.reached("measures"))


if __name__ == "__main__":
    unittest.main()
