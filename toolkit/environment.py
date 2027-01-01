"""The project's own Python environment in .venv: what state it is in, and how to make it ready.

setup.sh and setup.ps1 only find a Python. Everything after that is here, so the three systems do the same thing. Nothing in this file
changes the system: it writes to .venv and to folders beside it. This file also runs on a Python that is too old for the reports, so that
the doctor can say so."""
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV = ROOT / ".venv"
MINIMUM = (3, 10)
WINDOWS = os.name == "nt"
SETUP = ".\\setup.ps1" if WINDOWS else "./setup.sh"
# What to import for each line of requirements.txt. A package can be installed and still not import, so the name of the package isn't enough.
IMPORTS = {"google-api-python-client": "googleapiclient.discovery", "google-auth": "google.oauth2.service_account",
           "google-auth-oauthlib": "google_auth_oauthlib.flow", "requests": "requests", "urllib3": "urllib3",
           "google-cloud-bigquery": "google.cloud.bigquery"}
# Runs in the environment. Its last line of output is the answer.
LOOK = """
import importlib, importlib.metadata as installed, json, os, sys
found = {}
for name, module in json.loads(sys.argv[1]).items():
    try:
        version = installed.version(name)
    except Exception:
        version = None
    try:
        importlib.import_module(module)
        error = None
    except BaseException as problem:
        error = type(problem).__name__
    found[name] = {"version": version, "error": error}
try:
    import pip
    has_pip = True
except Exception:
    has_pip = False
base = getattr(sys, "_base_executable", None) or sys.executable
print()
print(json.dumps({"version": list(sys.version_info[:3]), "base": base, "pip": has_pip, "packages": found}))
"""


class Problem(Exception):
    """A problem with a code that stays the same, what is wrong and one step that repairs it. docs/install.md lists the codes."""
    def __init__(self, code, what, repair):
        super().__init__(f"{code}: {what}")
        self.code, self.what, self.repair = code, what, repair


def quoted(path):
    """A path as the reader's shell needs it."""
    path = str(path)
    if not WINDOWS:
        return shlex.quote(path)
    if re.fullmatch(r"[\w.:\\/~-]+", path):
        return path
    return "'" + path.replace("'", "''") + "'" if re.search(r"[$`]", path) else f'"{path}"'


def python_command():
    """How to start the Python that runs now, from the toolkit's folder."""
    running = pathlib.Path(sys.executable)
    if running.parent == env_python().parent:
        return shown_python()
    words = quoted(running)
    return f"& {words}" if WINDOWS and words != str(running) else words


def env_python():
    return VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")


def shown_python():
    return ".\\.venv\\Scripts\\python.exe" if WINDOWS else ".venv/bin/python"


def dotted(version):
    return ".".join(str(part) for part in version)


def requirements():
    """The lines of requirements.txt as {name: the lowest version}."""
    lines = (line.split("#")[0].strip() for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").split("\n"))
    return {name: lowest for name, lowest in (line.split(">=") for line in lines if line)}


def numbers(version):
    return tuple(int(part) for part in re.findall(r"\d+", version)[:3])


def python_in(python, *words, **more):
    """Runs a Python apart from PYTHONPATH and packages of the user, which can hide that one is missing from the environment."""
    return subprocess.run([str(python), "-I", *words], cwd=str(ROOT), **more)


def look(python):
    """What the LOOK script says about a Python, or None when it doesn't run."""
    try:
        done = python_in(python, "-c", LOOK, json.dumps(IMPORTS), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
        return json.loads(done.stdout.strip().split("\n")[-1]) if done.returncode == 0 else None
    except (OSError, ValueError):
        return None


def faults(found):
    """{package: what is wrong with it} for every line of requirements.txt."""
    wrong = {}
    for name, lowest in requirements().items():
        package = found["packages"].get(name, {"version": None, "error": None})
        if not package["version"]:
            wrong[name] = "is not installed"
        elif numbers(package["version"]) < numbers(lowest):
            wrong[name] = f"is version {package['version']} and {lowest} or later is needed"
        elif package["error"]:
            wrong[name] = f"does not import ({package['error']})"
    return wrong


def conflicts(python):
    """What pip check says, or None when there are no conflicts."""
    done = python_in(python, "-m", "pip", "check", "--disable-pip-version-check", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return None if done.returncode == 0 else done.stdout.strip()


def examine():
    """The first problem with the environment, or None when it is ready. The second value is what look() found."""
    if not os.path.lexists(str(VENV)):
        return Problem("WDT104", "there is no environment in .venv yet", f"Run {SETUP}"), None
    if not VENV.is_dir():
        return Problem("WDT105", ".venv is not a folder", f"Move it somewhere else and run {SETUP}"), None
    scripts = env_python().parent
    found = look(env_python())
    if found is None and os.path.lexists(str(env_python())):
        return Problem("WDT105", "the Python in .venv does not start", f"Run {SETUP}"), None
    if found is None or not found["pip"] or not (scripts / ("Activate.ps1" if WINDOWS else "activate")).exists():
        return Problem("WDT105", "the environment in .venv is not complete", f"Run {SETUP}"), found
    if tuple(found["version"]) < MINIMUM:
        return Problem("WDT106", f"the environment in .venv has Python {dotted(found['version'])} and {dotted(MINIMUM)} or later is needed", f"Run {SETUP}"), found
    wrong = faults(found)
    if wrong:
        return Problem("WDT107", "; ".join(f"{name} {what}" for name, what in wrong.items()), f"Run {SETUP}"), found
    said = conflicts(env_python())
    if said:
        return Problem("WDT108", f"pip check found a conflict: {said}", f"Run {shown_python()} -m pip install --upgrade -r requirements.txt"), found
    return None, found


def can_make(python):
    """True when this Python can make an environment. Debian keeps ensurepip in a package of its own."""
    try:
        return python_in(python, "-c", "import ensurepip, venv", stderr=subprocess.DEVNULL).returncode == 0
    except OSError:
        return False


def must_be_replaced(problem, found, version=None):
    """True when the environment can't be completed where it is: its Python doesn't start, is too old, isn't the version that was asked for or
    can't make an environment while the one that runs now can."""
    if problem and problem.code == "WDT104":
        return False
    if found is None:
        return VENV.is_dir() and os.path.lexists(str(env_python()))
    if tuple(found["version"]) < MINIMUM or version and tuple(found["version"][:2]) != tuple(version[:2]):
        return True
    return bool(problem) and problem.code == "WDT105" and not can_make(found["base"]) and can_make(base_python())


def plan(problem, found, version=None):
    """What make_ready() would do, in words."""
    replace = must_be_replaced(problem, found, version)
    if problem is None and not replace:
        return []
    steps = []
    if replace:
        steps.append("Rename .venv to .venv.old-<time>, so nothing in it is lost, and make a new one.")
    elif problem.code == "WDT104":
        steps.append("Make the environment in .venv.")
    elif problem.code == "WDT105":
        steps.append("Complete the environment in .venv. The files in it stay.")
    wrong = faults(found) if found and not replace else requirements()
    if wrong:
        steps.append(f"Install these packages in .venv: {', '.join(wrong)}.")
    elif problem.code == "WDT108":
        steps.append("Install the packages in .venv again, to settle the conflict.")
    return steps


def base_python():
    """The Python that runs now, outside any environment."""
    base = getattr(sys, "_base_executable", None)
    return base if base and os.path.exists(base) else sys.executable


def make_environment(python):
    """Makes .venv, or completes it. The venv module keeps the files that are there."""
    if not can_make(python):
        version = look(python)
        name = "python" + dotted(version["version"][:2]) if version else "python3"
        repair = (f"Run sudo apt-get install {name}-venv and then {SETUP} again" if os.path.exists("/etc/debian_version")
                  else f"Install the venv and ensurepip modules for this Python, or name another Python, and then run {SETUP} again")
        raise Problem("WDT102", f"the Python at {python} can't make an environment, because its venv or ensurepip module is missing", repair)
    if python_in(python, "-m", "venv", str(VENV)).returncode != 0:
        raise Problem("WDT105", "Python could not make the environment in .venv", f"Read the message above, then run {SETUP} again")


def pip_install(*words):
    if python_in(env_python(), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *words).returncode != 0:
        raise Problem("WDT109", "pip could not install the packages", f"Check your internet connection and run {SETUP} again")


def make_ready(say, version=None):
    """Makes the environment ready and proves it, or raises a Problem. It says each step, and a healthy environment is left as it is."""
    problem, found = examine()
    if must_be_replaced(problem, found, version):
        old = VENV.with_name(".venv.old-" + time.strftime("%Y%m%d-%H%M%S"))
        say(f"Rename .venv to {old.name}. You can delete it when you don't need anything in it.")
        try:
            os.rename(str(VENV), str(old))
        except OSError as error:
            raise Problem("WDT105", f".venv could not be renamed ({error.strerror})", f"Close the programs that use it and run {SETUP} again")
        problem, found = examine()
    if problem and problem.code in ("WDT104", "WDT105"):
        if os.path.lexists(str(VENV)) and not VENV.is_dir():
            raise problem
        say("Make the environment in .venv." if problem.code == "WDT104" else "Complete the environment in .venv. The files in it stay.")
        make_environment(found["base"] if found else base_python())
        problem, found = examine()
    if problem and problem.code in ("WDT107", "WDT108"):
        say("Install the packages in .venv: " + (", ".join(faults(found)) or "all of them again, to settle a conflict") + ". This can take a minute.")
        pip_install(*(["--upgrade"] if problem.code == "WDT108" else []), "-r", "requirements.txt")
        problem, found = examine()
        if problem and problem.code == "WDT107":               # pip sees them as installed, so their files are damaged
            broken = [f"{name}>={requirements()[name]}" for name in faults(found)]
            say("Install again: " + ", ".join(faults(found)) + ".")
            pip_install("--force-reinstall", *broken)
            problem, found = examine()
    if problem:
        raise problem
    return found


def stop(problem):
    """Prints a Problem in the form that every command uses, and gives the exit status."""
    sys.stdout.flush()
    print(f"\nERROR {problem.code}: {problem.what}.\nRepair: {problem.repair}.", file=sys.stderr)
    return 1


def too_old():
    """The Problem when the Python that runs now is too old, else None."""
    if sys.version_info[:2] >= MINIMUM:
        return None
    return Problem("WDT101", f"this is Python {dotted(sys.version_info[:3])} and the toolkit needs {dotted(MINIMUM)} or later",
                   f"Use {shown_python()} in place of it" if env_python().exists() else f"Run {SETUP}, which looks for a newer one")
