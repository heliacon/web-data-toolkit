#!/usr/bin/env bash
#
# The setup on a Debian without python3-venv, as a user without sudo. It runs as
# root in a container that goes away, and gets the real packages:
#   docker run --rm -v "$PWD:/source:ro" debian:bookworm-slim bash /source/tests/installer_debian.sh
#
set -eu
export DEBIAN_FRONTEND=noninteractive
[ -f /.dockerenv ] || { echo "Run this in a container: it installs system packages." >&2; exit 2; }

apt-get update -qq
apt-get install -y -qq python3 ca-certificates >/dev/null
useradd --create-home --home-dir "/home/new user" --shell /bin/bash tester
tree="/home/new user/toolkit"
mkdir "$tree"
tar -C /source --exclude=./.git --exclude='./.venv*' --exclude=./demo --exclude=./runs --exclude=./backups --exclude=./_site -cf - . | tar -C "$tree" -xf -
# Package managers that fail, and leave a line in a log
mkdir /fakes
for name in sudo apt-get apt brew; do
  printf '#!/bin/sh\necho "%s $*" >> /tmp/managers.log\nexit 99\n' "$name" > "/fakes/$name"
  chmod +x "/fakes/$name"
done
chown -R tester: "/home/new user"

failed=0
ok()    { printf 'ok    %s\n' "$1"; }
wrong() { printf 'WRONG %s\n' "$1"; failed=1; }
status_is() { if [ "$status" = "$2" ]; then ok "$1: exit status $2"; else wrong "$1: exit status $status, not $2"; fi; }
has()   { if grep -qF -- "$2" /tmp/said; then ok "$1: says '$2'"; else wrong "$1: does not say '$2'"; fi; }
hasnt() { if grep -qF -- "$2" /tmp/said; then wrong "$1: says '$2'"; else ok "$1: does not say '$2'"; fi; }
as_user() {
  status=0
  su tester -c "cd '$tree' && PATH=/fakes:/usr/local/bin:/usr/bin:/bin $*" >/tmp/said 2>&1 </dev/null || status=$?
  printf '\n$ %s\n' "$*"; cat /tmp/said
}

as_user ./setup.sh --yes
status_is "no venv module" 1
has   "no venv module" "ERROR WDT102"
has   "no venv module" "sudo apt-get install python3.11-venv"
hasnt "no venv module" "The installation is complete"
if [ -e "$tree/.venv" ]; then wrong "no venv module: it left a .venv"; else ok "no venv module: nothing is left behind"; fi

# What v1.5.0 left there: an environment without pip
as_user python3 -m venv .venv
status_is "the environment of v1.5.0" 1
su tester -c "echo keep > '$tree/.venv/my notes.txt'"
as_user ./setup.sh
status_is "an environment without pip" 1
has   "an environment without pip" "ERROR WDT102"

apt-get install -y -qq python3.11-venv >/dev/null      # the repair step, by somebody who may
as_user ./setup.sh
status_is "after the repair step" 0
has   "after the repair step" "The installation is complete"
has   "after the repair step" "Clicks fell from 29.3 to 9.0 a day."
has   "after the repair step" "189 clicks from 3,150 impressions"
if [ "$(cat "$tree/.venv/my notes.txt")" = keep ]; then ok "the user's file in .venv is still there"; else wrong "the user's file is gone"; fi

as_user .venv/bin/python -m pip uninstall -y google-auth-oauthlib
as_user ./setup.sh
status_is "a missing package" 0
as_user .venv/bin/python -c "'import google_auth_oauthlib.flow'"
status_is "the package is back" 0
as_user .venv/bin/python -m toolkit.doctor
status_is "the doctor" 0

as_user rm -rf .venv
as_user PIP_NO_INDEX=1 ./setup.sh
status_is "no network" 1
has   "no network" "ERROR WDT109"
hasnt "no network" "The installation is complete"

if [ -e /tmp/managers.log ]; then wrong "a package manager was called: $(cat /tmp/managers.log)"; else ok "no package manager was called"; fi
exit "$failed"
