#!/usr/bin/env bash
#
# Installer for the Web Data Toolkit on macOS and Linux.
# This script finds a Python 3.10 or later that is already on the system. Then
# toolkit/install.py makes a local environment in the .venv folder, installs the
# packages there and tries the sample data.
# It works in this folder and it asks no questions. You can run it again: it
# repairs what is damaged and keeps the rest.
#
# How to use this script:
#   ./setup.sh                     Use a Python that is on the system.
#   ./setup.sh --python PATH       Use this Python.
#   ./setup.sh --system-packages   If Python or its venv module is missing, install
#                                  it with the package manager of the system. Only
#                                  this option lets the script change the system.
#
set -eu

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# The script runs this in each Python. Status 0: Python 3.10 or later that can
# make an environment. Status 3: it is new enough, but venv or ensurepip is
# missing. All others: this Python is not usable.
PROBE='import sys
if sys.version_info[:2] < (3, 10): sys.exit(1)
try: import ensurepip, venv
except ImportError: sys.exit(3)'

usage() {
  cat <<'EOF'
Usage: ./setup.sh [--python PATH] [--system-packages]
  --python PATH       Use this Python. It must be 3.10 or later.
  --system-packages   Install Python or its venv module with the package manager
                      of the system, if one of them is missing.
  --yes, -y           Has no effect. The script asks no questions.
EOF
}

die() {
  printf '\nERROR %s: %s\nRepair: %s\n' "$1" "$2" "$3" >&2
  exit 1
}

named_python=""
system_packages=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --python)
      [ "$#" -ge 2 ] && [ -n "$2" ] || { printf 'The option --python needs a path.\n' >&2; exit 2; }
      named_python="$2"; shift ;;
    --python=?*) named_python="${1#--python=}" ;;
    --system-packages) system_packages=1 ;;
    -y|--yes) ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

# The function gives the PROBE status of one Python.
probe() {
  # Without the command line tools, this macOS file only opens a window.
  if [ "$1" = /usr/bin/python3 ] && [ "$(uname -s)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1; then
    return 1
  fi
  "$1" -I -c "$PROBE" >/dev/null 2>&1
}

# The function sets $python to the first Python that can make an environment. If
# there is none, it takes the first one that is new enough and sets $has_venv
# to 0. In $too_old it keeps one that is too old, for the message.
find_python() {
  local name path status
  python="" has_venv=0 too_old=""
  for name in python3 python3.15 python3.14 python3.13 python3.12 python3.11 python3.10 python "$REPO_ROOT/.venv/bin/python"; do
    path="$(command -v "$name" 2>/dev/null)" || continue
    status=0
    probe "$path" || status=$?
    case "$status" in
      0) python="$path"; has_venv=1; return ;;
      3) [ -n "$python" ] || python="$path" ;;
      1) [ -n "$too_old" ] || too_old="$path" ;;
    esac
  done
}

as_root() {
  if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi
}

install_system_packages() {
  local manager failed="the package manager did not install Python"
  if [ "$(uname -s)" = Darwin ]; then
    command -v brew >/dev/null 2>&1 || die WDT103 "Homebrew is not on this system" \
      "Install Python from https://www.python.org/downloads/ and run ./setup.sh again."
    printf '\n==> Install Python with Homebrew.\n'
    brew install python || die WDT103 "$failed" "Read the message above, then run ./setup.sh again."
    return
  fi
  for manager in apt-get dnf yum pacman zypper none; do
    if command -v "$manager" >/dev/null 2>&1; then break; fi
  done
  [ "$manager" != none ] || die WDT103 "no supported package manager is on this system" \
    "Install Python 3.10 or later, then run ./setup.sh again."
  printf '\n==> Install Python with %s. The system can ask for your password.\n' "$manager"
  case "$manager" in
    apt-get) as_root apt-get update && as_root apt-get install -y python3 python3-venv ;;
    dnf)     as_root dnf install -y python3 python3-pip ;;
    yum)     as_root yum install -y python3 python3-pip ;;
    pacman)  as_root pacman -Sy --noconfirm python ;;
    zypper)  as_root zypper install -y python3 python3-pip ;;
  esac || die WDT103 "$failed" "Read the message above, then run ./setup.sh again."
}

if [ -n "$named_python" ]; then
  python="$(command -v "$named_python" 2>/dev/null)" || python=""
  case "$python" in ""|/*) ;; *) python="$PWD/$python" ;; esac
  status=1
  if [ -n "$python" ]; then status=0; probe "$python" || status=$?; fi
  case "$status" in
    0|3) ;;
    *) die WDT101 "$named_python is not a Python 3.10 or later that starts" "Name another one with --python, or leave the option out." ;;
  esac
else
  find_python
  if [ "$has_venv" = 0 ] && [ "$system_packages" = 1 ]; then
    install_system_packages
    find_python
  fi
  if [ -z "$python" ]; then
    message="no Python 3.10 or later is on this system"
    [ -z "$too_old" ] || message="$message. $too_old is $("$too_old" --version 2>&1)"
    die WDT101 "$message" "Install Python from https://www.python.org/downloads/ and run ./setup.sh again.
If you have one in another folder: ./setup.sh --python /path/to/python3
To let this script install one with the package manager of the system: ./setup.sh --system-packages"
  fi
fi

cd "$REPO_ROOT"
if [ -n "$named_python" ]; then
  exec "$python" -m toolkit.install --this-python
fi
exec "$python" -m toolkit.install
