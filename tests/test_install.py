"""setup.sh and setup.ps1 from start to end, in a copy of the toolkit whose path has a space.

Nothing here can change the computer: the package managers on PATH are fakes that fail and leave a line in a log. The packages are small
stand-ins from a local folder, so no network is needed. With WDT_REAL_PACKAGES=1 pip gets the real ones. WDT_SHELL names the PowerShell
to use on Windows (powershell or pwsh). Each test looks at the exit status and at the message apart from each other."""
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
import urllib.request
import zipfile

ROOT = pathlib.Path(os.environ.get("WDT_TREE") or pathlib.Path(__file__).resolve().parent.parent)          # WDT_TREE: test another release
WINDOWS = os.name == "nt"
REAL = os.environ.get("WDT_REAL_PACKAGES") == "1"
PYTHON = getattr(sys, "_base_executable", None) or sys.executable
DONE = "The installation is complete"
SAMPLE = "Clicks fell from 29.3 to 9.0 a day."
MODULES = {"google-api-python-client": "googleapiclient/discovery.py", "google-auth": "google/oauth2/service_account.py",
           "google-auth-oauthlib": "google_auth_oauthlib/flow.py", "requests": "requests/__init__.py", "urllib3": "urllib3/__init__.py",
           "google-cloud-bigquery": "google/cloud/bigquery.py"}
FAKES = ("brew", "sudo", "apt-get", "dnf", "yum", "pacman", "zypper", "winget", "choco")


def wheels(folder):
    """A stand-in wheel for each line of requirements.txt."""
    folder.mkdir()
    for name, lowest in re.findall(r"^([\w-]+)>=([\d.]+)", (ROOT / "requirements.txt").read_text(encoding="utf-8"), re.M):
        plain = name.replace("-", "_")
        info = f"{plain}-{lowest}.dist-info"
        with zipfile.ZipFile(folder / f"{plain}-{lowest}-py3-none-any.whl", "w") as wheel:
            wheel.writestr(MODULES[name], "")
            wheel.writestr(f"{info}/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: {lowest}\n")
            wheel.writestr(f"{info}/WHEEL", "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
            wheel.writestr(f"{info}/RECORD", f"{MODULES[name]},,\n{info}/METADATA,,\n{info}/WHEEL,,\n{info}/RECORD,,\n")


def program(folder, name, posix, windows):
    """A small program on PATH."""
    path = folder / (name + ".cmd" if WINDOWS else name)
    path.write_text("@echo off\r\n" + windows + "\r\n" if WINDOWS else "#!/bin/sh\n" + posix + "\n")
    path.chmod(0o755)
    return path


@unittest.skipUnless(subprocess.run([PYTHON, "-c", "import ensurepip, venv"], capture_output=True).returncode == 0, "this Python can't make an environment")
class Setup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        top = pathlib.Path(self.tmp.name).resolve()
        self.bin, self.log, self.wheels = top / "bin", top / "package managers.log", top / "wheels"
        self.tree = top / "new user" / "toolkit"
        shutil.copytree(ROOT, self.tree, ignore=shutil.ignore_patterns(".git", ".venv*", "demo", "runs", "backups", "_site", "__pycache__", "config.json", "node_modules"))
        self.bin.mkdir()
        for name in FAKES:
            program(self.bin, name, f'echo "{name} $*" >> "{self.log}"\nexit 99', f'echo {name} %* >> "{self.log}"\r\nexit /b 99')
        if not WINDOWS:                                     # only what the script needs, so that no Python of this computer is on PATH
            for name in ("bash", "sh", "cat", "dirname", "uname", "id", "xcode-select"):
                if shutil.which(name):
                    (self.bin / name).symlink_to(shutil.which(name))
        if not REAL:
            wheels(self.wheels)
        self.python_on_path("python3")

    # --- the computer that the setup sees

    def python_on_path(self, name):
        return program(self.bin, name, f'exec "{PYTHON}" "$@"', f'"{PYTHON}" %*')

    def old_python(self, name="python3"):
        return program(self.bin, name, '[ "$1" = --version ] && echo "Python 3.9.6" && exit 0\nexit 1', "if \"%1\"==\"--version\" echo Python 3.9.6& exit /b 0\r\nexit /b 1")

    def no_python(self):
        for path in self.bin.glob("python*"):
            path.unlink()

    def env(self, offline=False):
        system = os.environ.get("SystemRoot", "C:\\Windows")
        path = [str(self.bin)] + ([f"{system}\\System32", f"{system}\\System32\\WindowsPowerShell\\v1.0"] if WINDOWS else [])
        env = {name: value for name, value in os.environ.items() if not name.upper().startswith(("PIP_", "PYTHON", "VIRTUAL_ENV")) and name.upper() != "PATH"}
        env.update(PATH=os.pathsep.join(path), PIP_DISABLE_PIP_VERSION_CHECK="1")
        if offline or not REAL:
            env["PIP_NO_INDEX"] = "1"
        if not offline and not REAL:
            env["PIP_FIND_LINKS"] = self.wheels.as_uri()
        return env

    def go(self, command, **more):
        # Without a terminal the old setup takes the default answer of each question
        return subprocess.run(command, cwd=more.pop("cwd", self.tree), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                              timeout=900, start_new_session=True, **more)

    def setup_script(self, *options, offline=False, cwd=None):
        shell = shutil.which(os.environ.get("WDT_SHELL", "powershell")) if WINDOWS else None
        start = [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(self.tree / "setup.ps1")] if WINDOWS else ["/bin/bash", str(self.tree / "setup.sh")]
        names = {"--yes": "-Yes", "--python": "-Python", "--system-packages": "-SystemPackages"} if WINDOWS else {}
        done = self.go(start + [names.get(word, str(word)) for word in options], env=self.env(offline), cwd=cwd or self.tree)
        done.flat = " ".join(done.stdout.split())
        return done

    def works(self, done):
        with self.subTest("exit status"):
            self.assertEqual(done.returncode, 0, done.stdout)
        with self.subTest("message"):
            self.assertIn(DONE, done.stdout)

    def fails(self, done, code):
        with self.subTest("exit status"):
            self.assertEqual(done.returncode, 1, done.stdout)
        with self.subTest("message"):
            self.assertIn(f"ERROR {code}: ", done.stdout)
        with self.subTest("one repair step"):
            self.assertEqual(done.stdout.count("Repair: "), 1, done.stdout)
        with self.subTest("nothing says that it's complete"):
            self.assertNotIn("is complete", done.stdout)

    def no_package_manager(self):
        with self.subTest("package managers"):
            self.assertEqual(self.log.read_text() if self.log.exists() else "", "")

    # --- the environment

    @property
    def python(self):
        return self.tree / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")

    def packages(self):
        return pathlib.Path(self.go([str(self.python), "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"]).stdout.strip())

    def imports(self, *modules):
        return self.go([str(self.python), "-I", "-c", "import " + ", ".join(modules or [path.replace("/__init__.py", "").replace(".py", "").replace("/", ".") for path in MODULES.values()])]).returncode == 0

    def installed(self):
        self.works(self.setup_script())
        self.assertTrue(self.python.exists())

    def shell(self, command, **more):
        start = [shutil.which(os.environ.get("WDT_SHELL", "powershell")), "-NoProfile", "-Command", command + "; exit $LASTEXITCODE"] if WINDOWS else ["/bin/sh", "-c", command]
        return self.go(start, env=self.env(), **more)

    # --- I01: no change to the system

    def test_yes_never_reaches_a_package_manager(self):
        done = self.setup_script("--yes")
        self.works(done)
        self.no_package_manager()

    def test_a_fresh_install_shows_its_python_and_proves_every_package(self):
        done = self.setup_script()
        self.works(done)
        self.no_package_manager()
        version = ".".join(str(part) for part in sys.version_info[:3])
        self.assertIn(f"Python {version} at ", done.stdout)
        self.assertTrue(self.imports())
        self.assertIn("all 6 packages import and pip check found no conflict", done.stdout)

    def test_only_its_own_option_reaches_a_package_manager(self):
        self.no_python()
        done = self.setup_script("--system-packages")
        self.fails(done, "WDT103")
        self.assertRegex(self.log.read_text(), r"^(brew install python|sudo apt-get update|apt-get update|winget install)")

    def test_that_option_does_nothing_when_python_is_there(self):
        self.works(self.setup_script("--system-packages"))
        self.no_package_manager()

    # --- I02: the Pythons that are there

    def test_an_old_default_does_not_hide_a_newer_python(self):
        self.old_python()
        name = "python" if WINDOWS else f"python3.{sys.version_info[1]}"
        self.python_on_path(name)
        done = self.setup_script()
        self.works(done)
        self.no_package_manager()
        self.assertIn(f"Python {sys.version_info[0]}.{sys.version_info[1]}.", done.stdout)

    def test_a_python_can_be_named(self):
        self.no_python()
        folder = self.tree.parent / "other python"
        folder.mkdir()
        mine = program(folder, "mine", f'exec "{PYTHON}" "$@"', f'"{PYTHON}" %*')
        self.works(self.setup_script("--python", PYTHON if WINDOWS else mine))
        # a path from the folder that the user is in, which isn't the toolkit's
        self.works(self.setup_script("--python", os.path.relpath(PYTHON, self.tree.parent) if not WINDOWS else PYTHON, cwd=self.tree.parent))
        self.fails(self.setup_script("--python", self.old_python("old")), "WDT101")
        self.no_package_manager()

    def test_without_a_python_it_says_what_the_choices_are(self):
        self.no_python()
        for option in ((), ("--yes",)):
            done = self.setup_script(*option)
            self.fails(done, "WDT101")
            self.assertIn("-SystemPackages" if WINDOWS else "--system-packages", done.stdout)
        self.assertFalse((self.tree / ".venv").exists())
        self.no_package_manager()

    def test_a_python_that_is_too_old_is_named(self):
        if WINDOWS:
            self.skipTest("the message on Windows doesn't name it")
        self.no_python()
        self.old_python()
        done = self.setup_script()
        self.fails(done, "WDT101")
        self.assertIn(f"{self.bin}/python3 is Python 3.9.6", done.stdout)

    # --- I06, I08: an environment that is damaged

    def test_a_repeat_keeps_a_healthy_environment_and_needs_no_network(self):
        self.installed()
        mine = self.tree / ".venv" / "my notes.txt"
        mine.write_text("keep")
        before = self.python.lstat().st_mtime_ns
        self.works(self.setup_script(offline=True))
        self.assertEqual((mine.read_text(), self.python.lstat().st_mtime_ns), ("keep", before))

    def test_a_missing_package_is_found_and_installed(self):
        self.installed()
        self.go([str(self.python), "-m", "pip", "uninstall", "-y", "google-auth-oauthlib"])
        self.assertFalse(self.imports("google_auth_oauthlib.flow"))
        done = self.setup_script()
        self.works(done)
        self.assertTrue(self.imports(), done.stdout)
        self.assertIn("Install the packages in .venv: google-auth-oauthlib.", done.stdout)

    def test_a_missing_package_without_a_network_is_never_a_success(self):
        self.installed()
        self.go([str(self.python), "-m", "pip", "uninstall", "-y", "google-auth-oauthlib"])
        self.fails(self.setup_script(offline=True), "WDT109")

    def test_a_package_whose_files_are_damaged_is_installed_again(self):
        self.installed()
        shutil.rmtree(self.packages() / "google_auth_oauthlib")          # pip still lists it
        done = self.setup_script()
        self.works(done)
        self.assertTrue(self.imports(), done.stdout)

    def test_an_environment_without_pip_is_completed_and_keeps_its_files(self):
        self.installed()
        for path in self.packages().glob("pip*"):
            shutil.rmtree(path)
        for path in self.python.parent.glob("[aA]ctivate*"):
            path.unlink()
        mine = self.tree / ".venv" / "my notes.txt"
        mine.write_text("keep")
        done = self.setup_script()
        self.works(done)
        self.assertEqual(mine.read_text(), "keep")
        self.assertEqual(list(self.tree.glob(".venv.old-*")), [])
        self.assertTrue(self.imports())

    def test_an_environment_whose_python_does_not_start_is_set_aside(self):
        self.installed()
        (self.tree / ".venv" / "my notes.txt").write_text("keep")
        self.python.unlink()
        if WINDOWS:
            self.python.write_text("not a program")
        else:
            self.python.symlink_to("/no/such/python")
        self.works(self.setup_script())
        old, = self.tree.glob(".venv.old-*")
        self.assertEqual((old / "my notes.txt").read_text(), "keep")
        self.assertTrue(self.imports())

    # --- I10: no network

    def test_pip_without_a_network_is_a_failure(self):
        self.fails(self.setup_script(offline=True), "WDT109")
        self.works(self.setup_script())                      # the repair step: the same command again

    # --- I03, I07: what the user sees at the end

    def test_the_end_shows_the_sample_and_its_commands_work(self):
        done = self.setup_script()
        self.works(done)
        said = done.stdout.split(DONE)[-1]
        self.assertIn(SAMPLE, said)
        self.assertIn("189 clicks from 3,150 impressions", said)
        self.assertIn("36 reports in queries/site and queries/url", said)
        self.assertIn("Press Ctrl+C to stop it", said)
        self.assertIn("To open it again later", said)
        self.assertNotRegex(said, "service_account|client_secret|PROJECT")
        sql, serve = (next(line.strip() for line in said.split("\n") if word in line) for word in (" sqlfile ", " dashboard --serve "))
        answer = self.shell(sql + " --json")
        self.assertEqual(answer.returncode, 0, answer.stdout)
        self.assertEqual({name: json.loads(answer.stdout)["rows"][0][name] for name in ("clicks", "impressions")}, {"clicks": 189, "impressions": 3150})
        self.assertIn(str(self.tree), next(line for line in said.split("\n") if line.startswith("  cd ")))
        words = [str(self.python)] + serve.split()[1:] + ["--port", "0"]
        server = subprocess.Popen(words, cwd=self.tree, env=dict(self.env(), PYTHONUNBUFFERED="1"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8")
        try:
            address = None
            for line in server.stdout:
                if found := re.search(r"http://127\.0\.0\.1:\d+/", line):
                    address = found[0]
                    break
            with urllib.request.urlopen(address, timeout=60) as page:
                self.assertEqual(page.status, 200)
                self.assertIn("<svg", page.read().decode())
        finally:
            server.terminate() if WINDOWS else server.send_signal(signal.SIGINT)
            server.communicate(timeout=30)
        with self.assertRaises(OSError):
            urllib.request.urlopen(address, timeout=5)

    # --- I04: the command that the demo prints

    def test_the_command_of_the_demo_works_as_it_is(self):
        for folder in ("demo", str(self.tree.parent / "my demo's $HOME")):
            with self.subTest(folder=folder):
                made = self.go([PYTHON, "-m", "toolkit.demo", folder], env=self.env())
                self.assertEqual(made.returncode, 0, made.stdout)
                command = re.search(r"^next: (.+)$", made.stdout, re.M)[1]
                done = self.shell(command)
                self.assertEqual(done.returncode, 0, command + "\n" + done.stdout)
                self.assertIn(SAMPLE, done.stdout)
        self.assertNotIn(str(self.tree), (self.tree / "demo" / "config.json").read_text())          # so the folder can move

    # --- doctor, repair and update, in a real environment

    def test_the_repair_shows_its_changes_before_it_makes_them(self):
        self.installed()
        run = lambda *words: self.go([str(self.python), "-m", *words], env=self.env())
        self.assertEqual(run("toolkit.doctor").returncode, 0)
        self.go([str(self.python), "-m", "pip", "uninstall", "-y", "google-auth-oauthlib"])
        seen = run("toolkit.doctor")
        self.assertEqual(seen.returncode, 1)
        self.assertIn("WDT107: google-auth-oauthlib is not installed", seen.stdout)
        preview = run("toolkit.repair")
        self.assertEqual(preview.returncode, 1)
        self.assertIn("Install these packages in .venv: google-auth-oauthlib.", preview.stdout)
        self.assertIn("Nothing has changed yet", preview.stdout)
        self.assertFalse(self.imports())
        self.assertEqual(run("toolkit.repair", "--write").returncode, 0)
        self.assertTrue(self.imports())
        self.assertIn("needs no repair", run("toolkit.repair").stdout)

    def test_the_update_copies_the_configuration_first(self):
        self.installed()
        run = lambda *words: self.go([str(self.python), "-m", "toolkit.update", *words], env=self.env())
        config = self.tree / "toolkit" / "config.json"
        shutil.copy2(self.tree / "demo" / "config.json", config)
        preview = run()
        self.assertEqual(preview.returncode, 0, preview.stdout)
        self.assertIn("Nothing has changed yet", preview.stdout)
        self.assertFalse((self.tree / "backups").exists())
        done = run("--write")
        self.assertEqual(done.returncode, 0, done.stdout)
        copy, = self.tree.glob("backups/*/config.json")
        self.assertEqual(copy.read_bytes(), config.read_bytes())
        self.assertTrue((copy.parent / "basic_gsc_pull.py").exists())


if __name__ == "__main__":
    unittest.main()
