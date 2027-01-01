"""Run named reports the same way every time (see AGENTS.md, "Analysis with the toolkit").

  python3 -m toolkit.run list                             the reports
  python3 -m toolkit.run playbooks                        the analysis playbooks and the questions they answer
  python3 -m toolkit.run ask <playbook> --start ... --end ... [--compare previous|yoy]   run a playbook: FINDINGS.md
  python3 -m toolkit.run run <report> --start YYYY-MM-DD --end YYYY-MM-DD [--compare previous|yoy]
        [--day YYYY-MM-DD] [--years N] [--exclude d1,d2] [--search-type WEB] [--engine sqlite|bigquery] [--json]
  python3 -m toolkit.run sql <report> ...                 print the SQL only
  python3 -m toolkit.run sqlfile queries/site/site_overview.sql [--set OLD=NEW ...]   a standard report, translated
  python3 -m toolkit.run check                            re-run the config's known_periods; totals must not change
  python3 -m toolkit.run record --start ... --end ...     add a period's totals to known_periods
  python3 -m toolkit.run refresh [--days 28]              the standard set for the latest days, with changes since last
  python3 -m toolkit.run render runs/<dir>                an HTML page from a run or refresh folder
  python3 -m toolkit.run pack runs/<dir> [--redact-queries]  one Markdown file to upload to an agent without data access
  python3 -m toolkit.run portfolio <report> --configs a.json,b.json --start ... --end ...   one table across sites
  python3 -m toolkit.run event add --date YYYY-MM-DD --what "..." [--kind site|break]      keep the timeline current
  python3 -m toolkit.run events sync [--write]            Google update dates from the Search Status Dashboard
  python3 -m toolkit.run alerts [--end D] [--alert-drop N]  recent days against same-weekday, seasonally scaled expectations
  python3 -m toolkit.run pages --start ... --end ... [--by COLUMN]   one row per page with your own page data joined by URL
  python3 -m toolkit.run test [NAME] [--end D]            groups of pages before and after a date, against a control group
  python3 -m toolkit.run test new --kind titles --start D [--write]   picks similar pages for a new test and makes its config entry
  python3 -m toolkit.run sites --configs a.json,b.json    several sites on one page: fresh data, clicks, odd days, a dashboard for each
  python3 -m toolkit.run impact --start ... --end ...     each release, test, migration or update: after vs before, tested

SQLite runs in-process. BigQuery runs through the `bq` command line, signed in as the user, read-only: a dry run
first, a stop above cost_limit_gb, and --maximum_bytes_billed as a second guard. Every run writes a folder under
runs/ with result.csv, query.sql and manifest.json (parameters, windows, bytes, rows, query hash, notes)."""
import argparse, csv, datetime as dt, hashlib, json, os, re, shlex, shutil, sqlite3, sys, time

from . import events, monitor, newtest, pages, sites, watching
from .config import HERE, ROOT, did_you_mean, load_config, write_config
from .dashboard import LONG, REPORTS_USED, dashboard, reports_for
from .events import events_sync
from .fetch import (break_notes, check_date, check_dates, dry_run_bytes, engine_of, every_day_sql, known_report, latest_day, instead, needs_whole_site, only_pages, period_totals, refuse_options, run_report, runner_for,
                    search_types_in, strip_comments, translate, windows)
from .filters import BRANDS, NAMES as FILTERS, check as check_filters
from .files import read_csv, read_json, read_text, write_json, write_text
from .pack import pack
from .opportunities import start_for
from .playbooks import PLAYBOOKS, QUESTIONS, STEPS, run_playbook
from .render import render
from .reports import REPORTS, periods
from .saved import REFRESH, about_another_site, new_folder, property_name, refreshes, save, save_sql, show, sql_files
from .serve import serve

STANDARD_SET = ["overview", "contribution", "query_classes", "reach", "outlier_days", "weekly"]


def left_out(cfg, args):
    """The days to leave out: the ones in the config and the ones in --exclude."""
    return sorted(set(cfg.get("exclude_days") or []) | {day.strip() for day in args.exclude.split(",") if day.strip()})


def options_of(args):
    """The options that change what a report reads, for every command that runs one."""
    return {name: getattr(args, name) for name in ("day", "years", "grouping", "query_grouping", "segment", "days", "file", *FILTERS)}


def known_options(opts):
    """The options for a manifest: a file without its folder."""
    return dict(opts, file=os.path.basename(opts["file"]) if opts["file"] else None)


class Job:
    """One command: its arguments, the function that reports a wrong one and, once the config is read, what they mean."""
    def __init__(self, args, error, defaults=None):
        self.args, self.error, self.defaults = args, error, defaults or {}

    def read_config(self):
        args = self.args
        self.cfg = cfg = load_config(args.config)
        self.engine = engine_of(cfg, args.engine)
        self.search_type = (args.search_type or cfg.get("default_search_type") or "WEB").upper()
        self.excluded, self.opts = left_out(cfg, args), options_of(args)


def estimate(playbook, cfg, engine, start, end, compare, st, excl, opts):
    if engine != "bigquery":
        print("local SQLite copy: no query cost")
        return
    total, lines = 0, []
    for report, step_compare in STEPS[playbook]:
        for label, sql, days_query, _current, _comparison in windows(report, cfg, engine, start_for(report, start, end) if playbook in ("opportunities", "content_audit", "monthly_report") else start, end, step_compare or compare, st, excl, opts):
            query_bytes = dry_run_bytes(strip_comments(sql), cfg) + dry_run_bytes(strip_comments(days_query), cfg)
            total += query_bytes
            lines.append(f"  {report}{' ' + label if label else ''}: {query_bytes / 1e9:.2f} GB")
    print("\n".join(lines))
    print(f"total about {total / 1e9:.2f} GB before any data-dependent extra step "
          f"(for example an outlier sensitivity re-run); cost_limit_gb {cfg.get('cost_limit_gb', 20)} applies per query")


def config_paths(text):
    """The configs in a folder, or the ones with commas between them."""
    return sorted(os.path.join(text, name) for name in os.listdir(text) if name.endswith(".json")) if os.path.isdir(text) else [path.strip() for path in text.split(",") if path.strip()]


def several_sites(job):
    """One page for several sites, with a dashboard for each."""
    args = job.args
    if not args.configs:
        raise SystemExit("sites --configs a.json,b.json, or a folder of configs")
    if args.start or args.compare != "previous":
        raise SystemExit("sites uses the latest --days of each site against the days before them: leave out --start and --compare")
    if args.end:
        check_date(args.end, "--end")
    folder, found = new_folder(args.out, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "_sites"), []
    measured = []
    for path in config_paths(args.configs):
        inside, queries = None, []
        try:
            cfg = load_config(path)
            row, series, odd = sites.look(cfg, args.engine, args.days, args.search_type, args.end, left_out(cfg, args), queries)
            row["config"] = os.path.basename(path)
            one = Job(argparse.Namespace(**{**vars(args), "config": path, "start": row["start"], "end": row["end"], "out": os.path.join(folder, "dashboards"), "serve": False}), job.error)
            one.read_config()
            inside = build_dashboard(one)
            measured.append({"config": path, "site_url": cfg["site_url"], "engine": one.engine, "search_type": one.search_type, "excluded_days": one.excluded, "queries": "\n;\n".join(queries)})
        except (SystemExit, Exception) as error:              # one bad site never stops the others
            row, series, odd = {"config": os.path.basename(path), "site": path if inside is None else row["site"], "late": "", "clicks_change_pct": None, "problem": str(error)}, [], []
        found.append((row, series, odd, inside))
    found.sort(key=sites.worst_first)
    if all(row["problem"] for row, *_rest in found):
        raise SystemExit("no site could be measured:\n" + "\n".join(f"{row['site']}: {row['problem']}" for row, *_rest in found))
    columns = ["config", *(name for name in next(list(row) for row, *_rest in found if not row["problem"]) if name != "config")]
    sql, files = sql_files(measured)
    problems = sum(bool(row["problem"]) for row, *_rest in found)
    res = {"report": "sites", "label": f"sites; the latest {args.days} days of each" + (f"; {len(found) - problems} of {len(found)} sites measured" if problems else ""), "rows": [{name: row.get(name) for name in columns} for row, *_rest in found], "sql": sql, "bytes_processed": None,
           "notes": ["each site is compared with the same number of days before its own dates", "clicks_change_pct is from the plain averages. clicks_change_matched_pct compares each weekday with itself, so a period with an extra weekend doesn't look like a fall, and look_at goes by that one",
                     f"late is yes when the last day with data is more than {sites.LATE} days ago",
                     "sites that couldn't be measured come first, then late ones, then the ones that fell most with the same weekdays compared (clicks_change_matched_pct). look_at says what to look at, and it's empty when nothing stands out"]}
    saved_folder = save(res, folder, "sites", {"days": args.days, "sites": measured})
    save_sql(saved_folder, files)
    show(res, saved_folder, args.json)
    if not args.json:
        print(f"open this in a browser: {sites.page(found, folder)}")
    else:
        sites.page(found, folder)


def portfolio(job):
    """The same report for several sites, one config each, in one table."""
    a = job.args
    if not (a.target and a.start and a.end and a.configs):
        raise SystemExit("portfolio <report> --configs ... --start ... --end ...")
    paths = config_paths(a.configs)
    known_report(a.target)
    rows, notes, measured, missing = [], [], [], []
    opts = options_of(a)
    for path in paths:
        try:
            cfg = load_config(path)
            engine = engine_of(cfg, a.engine)
            search_type = (a.search_type or cfg.get("default_search_type") or "WEB").upper()
            check_dates(cfg, "sqlite" if REPORTS[a.target].local else engine, a.start, a.end, search_type)
            res = run_report(a.target, cfg, engine, a.start, a.end, a.compare, search_type, left_out(cfg, a), opts)
            res["notes"] += break_notes(cfg, res)
        except (SystemExit, Exception) as error:
            # One bad site never stops the others.
            missing.append({"config": path, "error": str(error)})
            continue
        measured.append({"config": path, "site_url": cfg["site_url"], "engine": "sqlite" if REPORTS[a.target].local else engine, "search_type": search_type, "excluded_days": res["excluded_days"],
                         "windows": res["windows"], "bytes_processed": res["bytes_processed"], "rows": len(res["rows"]), "queries": res["sql"]})
        rows += [dict(site=cfg["site_url"], search_type=search_type, **row) for row in res["rows"]]
        notes += [f"{cfg['site_url']}: {note}" for note in res["notes"]]
    left_over = [f"{one['config']}: not measured ({one['error']})" for one in missing]
    if not measured:
        raise SystemExit("no site could be measured:\n" + "\n".join(left_over))
    sql, files = sql_files(measured)
    res = {"report": f"portfolio_{a.target}", "label": f"portfolio {a.target}; {len(measured)} of {len(paths)} sites measured; {a.start}..{a.end} ({a.compare})" + (f"; {a.days} days ahead" if a.target == "forecast" else "") + "".join(f"; {name} {opts[name]}" for name in FILTERS if opts[name]),
           "rows": rows, "notes": [f"CHECK: {one}" for one in left_over] + notes, "sql": sql, "bytes_processed": None, "unchecked": left_over, "filters": {name: opts[name] for name in FILTERS if opts[name]}}
    saved_folder = save(res, a.out, f"portfolio_{a.target}", {"configs": paths, "start": a.start, "end": a.end, "compare": a.compare, "options": known_options(opts), "sites": measured, "not_measured": missing})
    save_sql(saved_folder, files)
    show(res, saved_folder, a.json)


def list_reports(job):
    """The reports and what each one is for."""
    for name, report in REPORTS.items():
        print(f"{name:16} {report.what}")


def list_playbooks(job):
    """The playbooks and the questions they answer."""
    for name, what in PLAYBOOKS.items():
        print(f"{name:15} {what}\n{'':15} questions: " + " | ".join(QUESTIONS[name]))


def make_pack(job):
    """One Markdown file of a run, for an agent without data access."""
    args = job.args
    if not args.target:
        job.error("pack needs a run folder, for example runs/<time>_ask-traffic_change")
    print(pack(args.target, args.redact_queries))


def make_page(job):
    """An HTML page of a run."""
    args = job.args
    if not args.target:
        job.error("render needs a run folder, for example runs/<time>_ask-traffic_change")
    print(render(args.target, config_for(args)))


def config_for(args):
    """The config for a saved run, when there is one. Another property's config would put the wrong name and events on the page."""
    if not os.path.exists(args.config):
        return None
    cfg = load_config(args.config)
    other = about_another_site(args.target, cfg)
    if other:
        raise SystemExit(f"{args.target} is about {other} and {args.config} is for {cfg['site_url']}: add --config with the config for {other}")
    return cfg


def add_event(job):
    """Adds an event or a known break to the config."""
    args, cfg = job.args, job.cfg
    if args.target != "add" or not (args.date and args.what):
        job.error('event add --date YYYY-MM-DD --what "..." [--kind site|break]')
    check_date(args.date, "--date")
    key = events.add_event(cfg, args.config, args.date, args.what, args.kind, args.confidence)
    print(f"added to {key}: {args.date} {args.what}" if key else f"already in {'known_breaks' if args.kind == 'break' else 'site_events'}: {args.date} {args.what}")


def sync_events(job):
    """Compares the config's Google updates with Google's own list."""
    args, cfg = job.args, job.cfg
    if args.target != "sync":
        job.error("events sync [--write]")
    return events_sync(cfg, args.config, args.write)


def watch(job):
    """alerts and impact: recent days or the days after each event against what was expected."""
    args, cfg, engine, search_type, unchecked = job.args, job.cfg, job.engine, job.search_type, None
    fetch, queries = segments_by_day(job, args.grouping)
    if args.action == "alerts":
        if args.end:
            check_date(args.end, "--end")
        end = args.end or latest_day(cfg, engine, search_type)
        try:
            rows, notes = monitor.alerts(fetch, cfg, end, args.recent_days, args.baseline_weeks, args.alert_drop, args.alert_min_clicks)
        except ValueError as error:
            if not args.also:
                raise SystemExit(str(error))
            rows, notes, unchecked = [], [f"CHECK: page groups: {error}"], str(error)      # the other checks can still be made
    else:
        if not (args.start and args.end):
            job.error("impact needs --start and --end (the range the events fall in)")
        check_date(args.start, "--start")
        check_date(args.end, "--end")
        if args.end < args.start:
            raise SystemExit("end is before start")
        rows, notes = monitor.event_impact(fetch, cfg, args.start, args.end, args.impact_days)
    more = []
    if args.action == "alerts":
        notes.append("what's expected follows the same weeks last year when there are any, so it can differ from the dashboard, which compares with the days before")
    if args.action == "alerts" and args.also:
        more, told = more_checks(job, end, None if args.end else dt.date.today())
        notes += told
    skipped = ([f"page groups: {unchecked}"] if unchecked else []) + [note.removeprefix("CHECK: ") for note in notes if note.startswith("CHECK") and "wasn't checked" in note]
    also = {**({"also": more} if args.also else {}), **({"unchecked": skipped} if args.action == "alerts" else {})}
    res = {"report": args.action, "label": f"{args.action}; search type {search_type}" + (f"; excluded days {', '.join(job.excluded)}" if job.excluded else ""), "rows": rows, "notes": notes, "excluded_days": job.excluded,
           "sql": "\n;\n".join(queries), "bytes_processed": None, "site_url": cfg["site_url"], **also}
    saved_folder = save(res, args.out, args.action, {"engine": engine, **also})
    show(res, saved_folder, args.json)
    if args.action != "alerts":
        return
    for row in more if not args.json else ():
        print(f"ALERT {row['check']}: {row['subject']}: {row['detail']}")
    groups, whole = fallen(rows)
    if args.alert_drop is None:
        print("CHECK: without --alert-drop no page group is an alert, whatever it did. Add how big a fall has to be, in percent, such as --alert-drop 20", file=sys.stderr if args.json else sys.stdout)
    unchecked = unchecked or next((note for note in notes if note.startswith("CHECK") and "wasn't checked" in note), None)
    tell(job, groups, more, whole, bool(unchecked))
    if groups or whole or more:
        raise SystemExit(3)
    # Not checked isn't the same as nothing found, so a scheduler gets another exit code for it.
    if unchecked:
        raise SystemExit(unchecked)


def segments_by_day(job, grouping=None):
    """(a function that gives the rows of daily_segments for some dates, the list that its SQL is added to)."""
    queries = []

    def fetch(start, end):
        found = run_report("daily_segments", job.cfg, job.engine, start, end, "previous", job.search_type, job.excluded, {"grouping": grouping})
        queries.append(found["sql"])
        return found["rows"]
    return fetch, queries


def fallen(rows):
    """(page groups with an alert, whether the whole site has one). The site is a row of its own and not a page group."""
    names = [row["segment"] for row in rows if row["alert"]]
    return sum(name != "(all)" for name in names), "(all)" in names


def more_checks(job, end, today):
    """The checks in --also: pulls, index and falls."""
    run = lambda report, start, last: run_report(report, job.cfg, job.engine, start, last, "previous", job.search_type, job.excluded)
    try:
        return watching.look(watching.chosen(job.args.also), run, end, today, job.excluded, only_pages(job.cfg, job.engine, job.search_type))
    except ValueError as error:
        raise SystemExit(str(error))


def tell(job, groups, more, whole=False, unchecked=False):
    """Sends the counts to the webhook in the config, only with --notify."""
    if job.args.notify:
        print(watching.notify(job.cfg, groups, more, whole_site=whole, unchecked=unchecked), file=sys.stderr if job.args.json else sys.stdout)


def new_test(job):
    """Picks the pages for a new test and prints its config entry, or puts it in the config with --write."""
    args, cfg = job.args, job.cfg
    if args.kind not in newtest.KINDS or not args.start:
        job.error(f"test new --kind {'|'.join(newtest.KINDS)} --start YYYY-MM-DD [--group NAME] [--pairs N] [--label NAME] [--write]")
    check_date(args.start, "--start")
    if args.pairs is not None and args.pairs < newtest.LEAST:
        raise SystemExit(f"--pairs needs to be {newtest.LEAST} or more, because a smaller group can't be tested")
    name = args.label or f"{args.kind}-{args.start}"
    if args.name:
        raise SystemExit("test new takes its name from --label")
    try:
        rows, notes, entry, sql, spans = newtest.pick(cfg, job.engine, args.kind, args.start, args.group, args.pairs, name, job.search_type, job.excluded)
    except ValueError as error:
        raise SystemExit(str(error))
    res = {"report": "test_new", "label": f"new test {name}; {args.kind}; search type {job.search_type}", "rows": rows, "notes": notes, "sql": sql, "bytes_processed": None, "search_type": job.search_type, "excluded_days": list(job.excluded),
           "windows": [{"label": "", "current": [str(day) for day in spans["after"]], "comparison": [str(day) for day in spans["before"]]}], "test": entry, "site_url": cfg["site_url"]}
    saved_folder = save(res, args.out, "test_new_" + re.sub(r"\W+", "-", name), {"engine": job.engine})
    write_json(os.path.join(saved_folder, "test.json"), entry)
    show(res, saved_folder, args.json)
    if args.write:
        cfg.setdefault("tests", []).append(entry)
        write_config(cfg, args.config)
    if not args.json:
        print(f"the test is in {args.config}. From {entry['start']} on, `test {shlex.quote(name)}` shows how it's going, and the result counts from {dt.date.fromisoformat(entry['start']) + dt.timedelta(days=7 * entry['weeks'])}, after {entry['weeks']} full weeks" if args.write else f"nothing was changed. test.json in that folder is the entry for \"tests\" in your config, and --write puts it there. With newer data the same command can pick other pages, so change the pages from the run that you save")


def close_test(job, name):
    """Writes the last day of a test in the config, which gives its pages back."""
    args, cfg = job.args, job.cfg
    if not name:
        raise SystemExit("say which test: test close NAME --end YYYY-MM-DD")
    test = next((test for test in cfg.get("tests", []) if test.get("name") == name), None)
    if not test:
        raise SystemExit(f"no test {name!r} in the config (tests: {', '.join(test.get('name', '?') for test in cfg.get('tests', [])) or 'none'})")
    if not args.end:
        raise SystemExit(f"test close {shlex.quote(name)} needs --end YYYY-MM-DD, the last day that counts")
    check_date(args.end, "--end")
    if args.end < str(test.get("start") or ""):
        raise SystemExit(f"{args.end} is before it starts, on {test['start']}. Take a test that never ran out of \"tests\" in the config")
    before, test["end"] = test.get("end"), args.end
    write_config(cfg, args.config)
    print(f"{name} ends on {args.end}" + (f" and not on {before}" if before and before != args.end else "") + ". Its pages can be in another test that starts after that")


# What each test command uses. The others share a parser with it, so without this they'd be accepted and do nothing.
TEST_OPTIONS = {"the list of tests": (), "test NAME": ("name", "start", "end", "search_type", "exclude"), "test close": ("name", "end"),
                "test new": ("start", "kind", "pairs", "label", "write", "group", "search_type", "exclude")}


def only_used(job, command):
    """Stops on the options that this test command doesn't use."""
    args = job.args
    given = ["--" + name.replace("_", "-") for name, value in vars(args).items() if name not in ("action", "target", "more", "config", "engine", "out", "json", *TEST_OPTIONS[command]) and value != job.defaults[name]]
    if given:
        raise SystemExit(f"{command} doesn't use {' or '.join(given)}" + (". The file with conversions goes in the config, as outcomes in files" if "--file" in given else ""))


# What each command uses. All of them share one parser, so without this an option would be accepted and do nothing. The test commands have
# a list of their own, and a command that says more about an option it refuses has it here.
PERIOD, CHOICES = ("start", "end", "compare", "search_type", "exclude"), ("day", "years", "grouping", "query_grouping", "segment", "days", "file", *FILTERS)
ALERTS = ("search_type", "exclude", "recent_days", "baseline_weeks", "alert_drop", "alert_min_clicks", "also", "notify")
USES = {"list": (), "playbooks": (), "render": (), "pack": ("redact_queries",), "sqlfile": ("set",), "check": (), "record": ("start", "end", "search_type", "label"),
        "ask": (*PERIOD, "month", "estimate", "grouping", "query_grouping", "years", "file"), "run": (*PERIOD, *CHOICES), "sql": (*PERIOD, *CHOICES), "portfolio": (*PERIOD, *CHOICES, "configs"),
        "refresh": (*ALERTS, "start", "end", "days"), "alerts": (*ALERTS, "end", "grouping"), "impact": ("start", "end", "search_type", "exclude", "grouping", "impact_days"),
        "dashboard": (*PERIOD, *FILTERS, "grouping", "serve", "port", "max_age"), "pages": (*PERIOD, "by"), "sites": (*PERIOD, "grouping", "days", "configs"),
        "event": ("date", "what", "kind", "confidence"), "events": ("write",)}


def refuse_unused(args, given, defaults, error):
    """Stops on an option that this command doesn't use, before anything runs. given has the options that were typed. One with the value
    it has anyway changes nothing, except for a .sql file, which has dates and a search type of its own."""
    command = args.action
    if command not in USES:
        return
    unused = [name for name in vars(given) if name not in ("action", "target", "more", "name", "config", "engine", "out", "json", *USES[command]) and (command == "sqlfile" or getattr(args, name) != defaults[name])]
    if not unused:
        if command in ("run", "sql", "portfolio") and args.target in REPORTS:
            refuse_options(args.target, {name: getattr(args, name) for name in vars(given) if name in defaults and getattr(args, name) != defaults[name]})
        return
    said = f"{command} doesn't use {' or '.join('--' + name.replace('_', '-') for name in unused)}"
    if command != "sqlfile":
        raise SystemExit(said)
    if not args.target or not os.path.isfile(args.target):
        error("sqlfile needs a path to a .sql report")
    for name in ("start", "end"):
        if name in unused:
            check_date(getattr(args, name), f"--{name}")
    wanted = {name: getattr(args, name) for name in ("start", "end", "search_type") if name in unused}
    swaps = instead(read_text(args.target), **wanted) if wanted else []
    raise SystemExit(said + ", because the file has its own dates and filters" + (f". Use {' '.join(swaps)}" if swaps else "")
                     + (". Each YYYY-MM-DD is a date of yours" if any(swap.endswith("YYYY-MM-DD") for swap in swaps) else "")
                     + (f". {'For the rest, change' if swaps else 'Change'} a copy of the file" if len(unused) > len(wanted) or not swaps or "search_type" in wanted and not any("'='" in swap for swap in swaps) else ""))


def page_reports(job):
    """pages and test: one row for each page, or a page test."""
    if job.args.action == "test":
        first, second = job.args.target, job.args.more or job.args.name
        if job.args.more and job.args.name or first not in (None, "close") and second:
            raise SystemExit("a test has one name: test NAME, test --name NAME or test close NAME")
        if first == "new" and not job.args.name:
            only_used(job, "test new")
            return new_test(job)
        if first == "close":
            only_used(job, "test close")
            return close_test(job, second)
        job.args.target = first or second
        only_used(job, "test NAME" if job.args.target else "the list of tests")
    args, cfg, engine, search_type, excluded, plan = job.args, job.cfg, job.engine, job.search_type, job.excluded, None
    try:
        if args.action == "pages":
            if not (args.start and args.end):
                job.error("pages needs --start and --end")
            check_dates(cfg, engine, args.start, args.end, search_type)
            current, previous = periods(args.start, args.end, args.compare, cfg)
            rows, notes, sql = pages.page_table(cfg, engine, current, previous, search_type, excluded, args.by)
            label = f"pages{' by ' + args.by if args.by else ''}; search type {search_type}; current {current[0]}..{current[1]}; compared with {previous[0]}..{previous[1]} ({args.compare})"
            listing, period = None, {"current": [str(day) for day in current], "comparison": [str(day) for day in previous]}
        elif not args.target:
            tests = [test for test in cfg.get("tests", []) if test.get("name")]
            print("\n".join(f"{test['name']}: from {test.get('start')}, groups {', '.join(test.get('groups', {}))}, {pages.state_of(test, str(dt.date.today()))}" for test in tests) or "no tests in the config: see docs/page-tests.md")
            return
        else:
            if args.end:
                check_date(args.end, "--end")
            start = next((test.get("start") for test in cfg.get("tests", []) if test.get("name") == args.target), None)
            if args.start and start and args.start != start:
                raise SystemExit(f"test {args.target} starts on {start}, and --start can't move that. Leave it out, or use --end for the last day")
            rows, notes, listing, label, sql, spans, plan = pages.page_test(cfg, engine, args.target, args.end, search_type, excluded, bool(args.search_type))
            search_type = plan["search_type"]
            period = {"current": [str(day) for day in spans["after"]], "comparison": [str(day) for day in spans["before"]]}
    except ValueError as error:
        raise SystemExit(str(error))
    if excluded:
        label += f"; excluded days {', '.join(excluded)}"
    res = {"report": args.action, "label": label, "rows": rows, "notes": notes, "sql": sql, "windows": [dict(period, label="")], "bytes_processed": None, "search_type": search_type, "excluded_days": list(excluded), "site_url": cfg["site_url"]}
    res["notes"] += break_notes(cfg, res)
    saved_folder = save(res, args.out, args.action + ("_" + re.sub(r"\W+", "-", args.target) if args.target and args.action == "test" else ""), {"engine": engine, **({"test_sha256": hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()} if plan else {})})
    if plan:                                               # what was analysed, because the config can change later
        write_json(os.path.join(saved_folder, "test.json"), plan)
    if listing:
        with open(os.path.join(saved_folder, "pages.csv"), "w", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(listing[0]))
            writer.writeheader()
            writer.writerows(listing)
    show(res, saved_folder, args.json)


def run_sql_file(job):
    """A standard report from queries/, for this site and engine."""
    args, cfg, engine = job.args, job.cfg, job.engine
    if not args.target or not os.path.isfile(args.target):
        job.error("sqlfile needs a path to a .sql report")
    text = read_text(args.target)
    for pair in args.set:
        old, equals, _new = pair.partition("=")
        if old and equals and old not in strip_comments(text):
            raise SystemExit(f"--set {pair!r}: the file doesn't have {old!r}, so nothing would change")
    sql = translate(text, cfg, engine, args.set)
    types, leaves_out = search_types_in(sql)
    usual = (cfg.get("default_search_type") or "WEB").upper()
    notes = ["dates and url patterns are the file's own unless replaced with --set"]
    if types:
        notes.append(f"the file is about {'every search type except ' if leaves_out else ''}{' and '.join(types)}")
        if (usual in types) == leaves_out:
            notes.append(f"CHECK: your config is about {usual} and the file isn't")
    if job.excluded:
        notes.append("CHECK: the days in exclude_days in your config are counted here, because the file doesn't leave them out")
    rows, bytes_processed = runner_for(engine)(sql, cfg)
    res = {"report": os.path.basename(args.target), "label": f"{args.target}; engine {engine}" + (f"; search type {types[0]}" if len(types) == 1 and not leaves_out else "") + f"; replacements {args.set or 'none'}",
           "rows": rows, "notes": notes, "sql": sql,
           "bytes_processed": bytes_processed, "site_url": cfg["site_url"]}
    show(res, save(res, args.out, "sqlfile_" + os.path.basename(args.target)[:-4], {"engine": engine}), args.json)


def record_period(job):
    """Puts the totals of a period in the config, for check to hold the data against later."""
    args, cfg, engine, search_type = job.args, job.cfg, job.engine, job.search_type
    if not (args.start and args.end):
        job.error("record needs --start and --end")
    check_dates(cfg, engine, args.start, args.end, search_type)
    totals, days = period_totals(cfg, engine, args.start, args.end, search_type)
    length = (dt.date.fromisoformat(args.end) - dt.date.fromisoformat(args.start)).days + 1
    if not any(days.values()):
        raise SystemExit(f"nothing was recorded: there's no {search_type} data for {cfg['site_url']} from {args.start} to {args.end}, so a later check would have nothing to compare")
    cfg.setdefault("known_periods", []).append({"label": args.label or f"{args.start}..{args.end}", "site_url": cfg["site_url"], "start": args.start, "end": args.end,
                                                "search_type": search_type, "engine": engine, "totals": totals, "days": days,
                                                "recorded": dt.date.today().isoformat()})
    write_config(cfg, args.config)
    print(f"recorded {args.start}..{args.end} ({search_type}): {totals}")
    for table, count in days.items():
        if not count:
            print(f"CHECK: {table} has no rows for these dates, so only the other table is checked")
        elif count < length:
            print(f"CHECK: {table} has data on {count} of these {length} days")


def held_against(known, cfg, totals, days):
    """(ok, changed or not measured, why) for one recorded period. Days with data are only in records from 1.5 on. A day whose rows are all
    zero has data, and a day without rows hasn't."""
    if known.get("site_url", cfg["site_url"]) != cfg["site_url"]:
        return "not measured", f"it was recorded for {known['site_url']} and the config is for {cfg['site_url']}"
    if totals != known["totals"]:
        return "changed", "" if any(days.values()) else "there's no data for these dates now"
    if known.get("days", days) != days:
        return "changed", f"the totals are the same and the days with data aren't: recorded {known['days']} now {days}"
    if not any(days.values()):
        return "not measured", "there's no data for these dates, so there's nothing to compare. Take it out of known_periods and record a period with data"
    return "ok", ""


SHOWN = {"ok": "ok     ", "changed": "CHANGED", "not measured": "NOT MEASURED"}


def check_periods(job):
    """Whether the recorded periods still have the same totals. A changed one ends with code 3, and one that proves nothing with code 1."""
    args, cfg, engine = job.args, job.cfg, job.engine
    known_periods = cfg.get("known_periods", [])
    if not known_periods:
        raise SystemExit("no known_periods in the config: add one with `record`")
    found = []
    for known in known_periods:
        totals, days = period_totals(cfg, engine, known["start"], known["end"], known["search_type"])
        status, why = held_against(known, cfg, totals, days)
        found.append({"label": known["label"], "start": known["start"], "end": known["end"], "search_type": known["search_type"], "status": status, "why": why,
                      "recorded": known["totals"], "now": totals, "days_recorded": known.get("days"), "days_now": days})
        if not args.json:
            print(f"{SHOWN[status]} {known['label']} ({known['search_type']}): recorded {known['totals']} now {totals}" + (f" [{why}]" if why else "")
                  + ("" if known.get("engine", engine) == engine else f" [recorded on {known.get('engine')}, checked on {engine}: a difference may be the copy, not the data]"))
    count = {status: sum(one["status"] == status for one in found) for status in SHOWN}
    if args.json:
        print(json.dumps({"status": next((status for status in ("changed", "not measured") if count[status]), "ok"), "periods": found}))
    unmeasured = f"{count['not measured']} known period(s) not measured, so they say nothing about the data" if count["not measured"] else ""
    if count["changed"]:
        print(f"{count['changed']} known period(s) changed: find out why before reporting new numbers" + (f". {unmeasured}" if unmeasured else ""), file=sys.stderr)
        raise SystemExit(3)
    if unmeasured:
        raise SystemExit(unmeasured)


def refresh(job):
    """The standard set for the latest days, with what changed since the last one."""
    args, cfg, engine, search_type, excluded = job.args, job.cfg, job.engine, job.search_type, job.excluded
    if args.start or args.end:
        raise SystemExit("refresh always uses the latest day with data: leave out --start and --end, or use `alerts --end`")
    needs_whole_site(cfg, engine, search_type, "refresh")
    end = latest_day(cfg, engine, search_type)
    start = (dt.date.fromisoformat(end) - dt.timedelta(days=args.days - 1)).isoformat()
    # Only refreshes of this property, search type and length say anything about this one. Several properties can share a folder.
    scope = {"site_url": cfg["site_url"], "search_type": search_type, "days": args.days}
    groups_now = hashlib.sha256(json.dumps([cfg["segments"], cfg.get("host")], sort_keys=True).encode()).hexdigest()
    made, unknown = refreshes(args.out, scope, end)
    earlier = [one for one in made if one["end"] < end]
    # The figures of an earlier refresh are only comparable when they come from the same engine and leave out the same of its days.
    left_out_of = lambda days, one: {day for day in days if one["start"] <= day <= one["end"]}
    # A refresh that stopped early has no overview.
    whole = lambda one: any(name.endswith("_overview") and os.path.exists(os.path.join(one["folder"], name, "result.csv")) for name in os.listdir(one["folder"]))
    comparable = [one for one in earlier if whole(one) and one["engine"] == engine and left_out_of(one["excluded_days"], one) == left_out_of(excluded, one)]
    name = f"refresh-{end}-{search_type}-{args.days}d-{property_name(cfg['site_url'])}"
    # A second refresh on the same day gets the time added.
    output_folder = new_folder(args.out, name + (dt.datetime.now().strftime("-%H%M%S") if os.path.exists(os.path.join(args.out, name)) else ""))
    write_json(os.path.join(output_folder, REFRESH), {**scope, "start": start, "end": end, "made": dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds"), "engine": engine, "excluded_days": excluded, "page_groups_sha256": groups_now})
    summary = [f"# Refresh {start}..{end} (search type {search_type}), compared with the previous {args.days} days", "", f"Property: {cfg['site_url']}", ""]
    if unknown and not made:
        summary += [f"- note: {unknown} earlier refresh{' in this folder doesn' if unknown == 1 else 'es in this folder don'}'t say which property {'it is' if unknown == 1 else 'they are'} for, so nothing was compared with {'it' if unknown == 1 else 'them'}"]
    alert_lines, unchecked, told = [], None, []
    for name in STANDARD_SET:
        res = run_report(name, cfg, engine, start, end, "previous", search_type, excluded)
        breaks = break_notes(cfg, res)
        saved_folder = save(dict(res, notes=res["notes"] + breaks), output_folder, name, {"engine": engine, "start": start, "end": end})
        summary.append(f"- {name}: {len(res['rows'])} rows ({os.path.basename(saved_folder)})" + "".join(f"\n  - note: {note}" for note in res["notes"] + [note for note in breaks if note not in told]))
        told += breaks                                         # the same break touches most of these reports, and the summary says it once
    if args.alert_drop is not None:
        fetch, queries = segments_by_day(job)
        try:
            alert_rows, alert_notes = monitor.alerts(fetch, cfg, end, args.recent_days, args.baseline_weeks, args.alert_drop, args.alert_min_clicks)
        except ValueError as error:
            # The reports are still worth keeping, so the summary says it instead of stopping here.
            alert_rows, alert_notes, unchecked = [], [str(error)], str(error)
        save({"report": "alerts", "label": "alerts", "rows": alert_rows, "notes": alert_notes, "sql": "\n;\n".join(queries), "bytes_processed": None, "site_url": cfg["site_url"]},
             output_folder, "alerts", {"engine": engine})
        alert_breaks = [note for note in alert_notes if note.startswith("CHECK: known break") and note not in told]
        # An alert is only new the first time, also when there's no newer data since the last refresh.
        alerted_before = last_alerts_of(made, groups_now)
        alert_lines = [(f"ONGOING (also alerted in {alerted_before[row['segment']]}) " if row["segment"] in alerted_before else "NEW ")
                       + f"{row['segment']}: {row['recent_clicks']} clicks in the last {args.recent_days} days against {row['expected_clicks']} expected "
                       f"({row['deviation_pct']}%, p={row['p']}; seasonal adjustment {row['seasonal_adjustment']})"
                       + (f"; events near: {row['events_near']}" if row["events_near"] else "") for row in alert_rows if row["alert"]]
    if comparable:
        summary += ["", f"## Changes since {comparable[-1]['name']} (same property, search type and length)", ""] + _diff_overview(comparable[-1]["folder"], output_folder)
    elif earlier:
        summary += ["", f"- note: nothing was compared with {earlier[-1]['name']}, because it {'used another engine or left out other days' if whole(earlier[-1]) else 'stopped before it was done'}"]
    if args.alert_drop is not None:
        summary += ["", f"## Alerts (threshold: a fall of {abs(args.alert_drop):g}% or more, set by you)", ""] + ([f"- ALERT {line}" for line in alert_lines] or [f"- {unchecked or 'none'}"]) + [f"- {note}" for note in alert_breaks]
    more = []
    if args.also:
        more, told = more_checks(job, end, dt.date.today())
        # Each check is held against the last refresh that made it, because --also can differ from one to the next.
        seen, known = set(), set()
        for one in reversed(made):
            path = os.path.join(one["folder"], "also.json")
            last = read_json(path) if os.path.exists(path) else {"checks": [], "found": []}
            seen |= {(row["check"], row["subject"]) for row in last["found"] if row["check"] not in known}
            known |= set(last["checks"])
        checked = [name for name in watching.chosen(args.also) if not any(note.startswith(f"CHECK: {name} ") for note in told)]
        write_json(os.path.join(output_folder, "also.json"), {"checks": checked, "found": more})
        summary += ["", "## Pulls, index and lasting falls", ""] + [f"- ALERT {'ONGOING' if (row['check'], row['subject']) in seen else 'NEW'} {row['check']}: {row['subject']}: {row['detail']}" for row in more] + [f"- {note}" for note in told]
        unchecked = unchecked or next((note for note in told if note.startswith("CHECK")), None)
    write_text(os.path.join(output_folder, "SUMMARY.md"), "\n".join(summary) + "\n")
    print("\n".join(summary))
    print(f"\nsaved: {os.path.relpath(output_folder, ROOT)}")
    groups, whole = fallen(alert_rows if args.alert_drop is not None else [])
    tell(job, groups, more, whole, bool(unchecked))
    if alert_lines or more:
        # A non-zero exit tells a scheduler there are alerts. Everything is saved before it.
        raise SystemExit(3)
    if unchecked:
        raise SystemExit(unchecked)


def clear_old(root, keep=86400):
    """Builds left behind by a served dashboard that was stopped a day ago or more."""
    for name in os.listdir(root) if os.path.isdir(root) else ():
        path = os.path.join(root, name)
        if re.fullmatch(r"\d+|\d{8}-\d{6}_dashboard(-\d+)?", name) and os.path.isdir(path) and time.time() - os.path.getmtime(path) > keep:
            shutil.rmtree(path, ignore_errors=True)


def make_dashboard(job):
    """The dashboard, as a file or served on this machine."""
    page = build_dashboard(job)
    if page:
        print(page)


def build_dashboard(job):
    """The path of a dashboard. With --serve it serves one until it's stopped and returns nothing."""
    args, cfg, engine, search_type, excluded, opts = job.args, job.cfg, job.engine, job.search_type, job.excluded, job.opts
    # The dashboard runs its own fixed set of reports, so every panel has data whatever a playbook would decide.
    if bool(args.start) != bool(args.end):
        job.error("dashboard needs both --start and --end, or neither for the latest 28 days")
    if not (args.page or args.group):
        needs_whole_site(cfg, engine, search_type, "the dashboard")
    if args.page and args.query:
        job.error("dashboard opens a page or a search and not both")
    first = {"period": "own" if args.start else "28", "start": args.start, "end": args.end, "compare": args.compare, **{name: getattr(args, name) for name in FILTERS}}
    first = {name: value for name, value in first.items() if value}
    countries = []

    live_folder = os.path.join(args.out, "dashboard_live", f"{os.getpid()}")       # one for each dashboard, because each clears out its own old builds
    if args.serve:
        clear_old(os.path.dirname(live_folder))

    def build(view, token=None):
        # Without dates, every build looks for the latest day again, so a served page follows new data.
        for name in ("start", "end"):
            if view.get(name):
                check_date(view[name], f"--{name}")
        if view["period"] == "own" and not (view.get("start") and view.get("end")):
            raise SystemExit("choose both dates")
        end = view.get("end") or latest_day(cfg, engine, search_type)
        start = view.get("start") or (dt.date.fromisoformat(end) - dt.timedelta(days=int(view["period"]) - 1)).isoformat()
        compare, wanted = view["compare"], {name: view[name] for name in FILTERS if view.get(name)}
        try:
            check_filters(cfg, wanted)
            periods(start, end, compare, cfg)
        except ValueError as error:
            raise SystemExit(str(error))
        if wanted.get("page"):
            wanted.pop("group", None)                    # a page is in one group already
        if wanted.get("query"):
            wanted.pop("brand", None)                    # and a search is brand or it isn't
        long_ago = (dt.date.fromisoformat(end) - dt.timedelta(days=363)).isoformat()
        # A served page rebuilds often, so it keeps only its latest build, under runs/dashboard_live.
        root = live_folder if args.serve else args.out
        output_folder = new_folder(root, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "_dashboard")
        for report in reports_for(wanted):
            since = min(start, long_ago) if report in LONG else start
            # Some panels can't say anything about every page or search. They give the reason, and only the first one has to work.
            filters = {name: wanted[name] for name in wanted if not REPORTS[report].local or name == REPORTS[report].needs}
            if REPORTS[report].local and engine != "sqlite":
                continue
            try:
                result = run_report(report, cfg, engine, since, end, compare, search_type, excluded, {**opts, **dict.fromkeys(FILTERS), **filters})
            except (SystemExit, ValueError) as error:
                if report == "daily_both" or reports_for(wanted) is REPORTS_USED:
                    raise
                result = {"report": report, "label": report, "rows": [], "notes": [], "sql": "", "windows": [], "bytes_processed": None}
                filters = {**filters, "failed": str(error)}
            why = filters.pop("failed", None)
            save(result, output_folder, report, {"engine": engine, "start": since, "end": end, "compare": compare, "filters": filters, **({"failed": why} if why else {})})
            if report == "countries" and "country" not in wanted:
                countries[:] = [str(row["country"]).lower() for row in result["rows"] if re.fullmatch("[A-Za-z]{3}", str(row["country"]))][:60] or countries
        live = None if token is None else {"token": token, "view": view, "groups": [*cfg["segments"]["order"], cfg["segments"].get("other", "other")],
                                           "brand": bool(cfg.get("query_classes", {}).get("brand_regex")), "countries": sorted(countries), "events": True}
        page = dashboard(output_folder, cfg, live)
        if args.serve:
            for name in os.listdir(root):
                if re.search(r"_dashboard(-\d+)?$", name) and os.path.join(root, name) != output_folder:
                    shutil.rmtree(os.path.join(root, name), ignore_errors=True)
        return page
    def add(date, what):
        """An event from the form. The config is read again first, so that a change somebody made in the file stays."""
        check_date(date, "the date")
        latest = load_config(args.config)
        new = events.add_event(latest, args.config, date, what)
        cfg["site_events"] = latest["site_events"]
        return new
    if args.serve:
        on_bigquery = engine == "bigquery"
        return serve(build, add=add, first=first, port=args.port, max_age_minutes=args.max_age if args.max_age is not None else (60 if on_bigquery else 0),
                     min_refresh_minutes=5 if on_bigquery else 0)
    return build(first)


def ask(job):
    """Runs a playbook and saves what it found."""
    args, cfg, engine, search_type, excluded, opts = job.args, job.cfg, job.engine, job.search_type, job.excluded, job.opts
    if not args.target:
        job.error("ask needs a playbook; see `playbooks`")
    if args.target not in PLAYBOOKS:
        job.error(f"{args.target!r} is a report, not a playbook: use `run {args.target}`" if args.target in REPORTS
                  else f"unknown playbook {args.target!r}{did_you_mean(args.target, PLAYBOOKS)}; see `playbooks`")
    if args.month:
        first = f"{args.month}-01"
        check_date(first, "--month as YYYY-MM, and its first day")
        if args.start or args.end:
            job.error("--month takes the place of --start and --end")
        args.start = first
        args.end = min((dt.date.fromisoformat(first).replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1), max(dt.date.fromisoformat(first), dt.date.fromisoformat(latest_day(cfg, engine, search_type)))).isoformat()
    if not (args.start and args.end):
        job.error("ask needs --start and --end")
    if args.estimate:
        return estimate(args.target, cfg, engine, args.start, args.end, args.compare, search_type, excluded, opts)
    check_dates(cfg, engine, args.start, args.end, search_type)
    # Only some playbooks use --compare. The others set the periods of each report themselves.
    uses_compare = any(step_compare is None for _report, step_compare in STEPS[args.target])
    try:
        periods(args.start, args.end, "yoy" if args.target == "yoy_health" else args.compare if uses_compare else "previous", cfg)
    except ValueError as error:
        raise SystemExit(str(error))
    output_folder = new_folder(args.out, dt.datetime.now().strftime("%Y%m%d-%H%M%S") + f"_ask-{args.target}")

    def run(report, start, end, compare="previous", exclude=(), **report_opts):
        res = run_report(report, cfg, engine, start, end, compare, search_type, sorted(set(excluded) | set(exclude)), dict(opts, **report_opts))
        res["folder"] = os.path.relpath(save(res, output_folder, report, {"engine": engine, "start": start, "end": end, "compare": compare}), ROOT)
        return res

    def table(name, rows, notes, start, end):
        """Saves a table that a playbook made itself, next to the reports it came from."""
        res = {"report": name, "label": f"{name}; search type {search_type}; {start}..{end}", "rows": rows, "notes": notes, "sql": "-- made from the other reports in this run", "bytes_processed": None,
               "windows": [{"label": "", "current": [start, end], "comparison": [start, end], "days_with_data": {}, "error": None}], "search_type": search_type, "excluded_days": excluded, "site_url": cfg["site_url"]}
        return os.path.relpath(save(res, output_folder, name, {"engine": engine, "start": start, "end": end}), ROOT)
    if args.file:
        cfg = dict(cfg, _file=args.file)
    findings = run_playbook(args.target, {"run": run, "table": table, "start": args.start, "end": args.end, "compare": args.compare, "search_type": search_type,
                                          "cfg": cfg, "exclude": excluded, "engine": engine})
    write_text(os.path.join(output_folder, "FINDINGS.md"), findings.markdown())
    write_json(os.path.join(output_folder, "findings.json"),
               {"playbook": args.target, "title": findings.title, "summary": findings.summary(), "findings": findings.as_data(),
                "limits": findings.limits, "runs": findings.sources})
    print(json.dumps({"title": findings.title, "summary": findings.summary(), "findings": findings.items, "data": findings.data, "limits": findings.limits, "saved": output_folder}) if args.json else findings.markdown())
    if not args.json:
        page = render(output_folder, cfg)
        print(f"the same with charts, to open in a browser: {page}")
        print(f"saved: {os.path.relpath(output_folder, ROOT)}")


def print_sql(job):
    """Prints the SQL of a report and runs nothing. With --json it's exactly what run sends to the database. Without it, a pattern that ignores
    case is written for the sqlite3 shell, which doesn't know (?i)."""
    args, cfg, engine, search_type, excluded, opts = job.args, job.cfg, job.engine, job.search_type, job.excluded, job.opts
    if not (args.target and args.start and args.end):
        job.error("report, --start and --end are required")
    queries = []
    for label, sql, days_query, current, comparison in windows(args.target, cfg, engine, args.start, args.end, args.compare, search_type, excluded, opts, shell=not args.json):
        every_day = every_day_sql(args.target, cfg, engine, current, comparison, excluded, search_type, opts)
        queries.append({"window": label, "sql": strip_comments(sql), "days_sql": strip_comments(days_query), **({"every_day_sql": every_day} if every_day else {})})
        if args.json:
            continue
        print((f"-- {label}\n" if label else "") + "-- the report: sums for each period\n" + strip_comments(sql) + ";\n\n"
              "-- days with data in each period and table: divide the sums by these for per-day values\n" + strip_comments(days_query) + ";\n"
              + (f"\n-- the days or weeks with data on the whole site: one without a row above had nothing\n{every_day};\n" if every_day else ""))
    if args.json:
        asked = {name: value for name, value in known_options(opts).items() if value and (name != "days" or args.target == "forecast")}
        label = f"{args.target}; {cfg['site_url']}; search type {search_type}; {args.start}..{args.end} ({args.compare})" + "".join(f"; {name.replace('_', ' ')} {value}" for name, value in asked.items())
        in_python = any("(?i)" in query["sql"] for query in queries) and (engine == "sqlite" or REPORTS[args.target].local)
        print(json.dumps({"label": label + (f"; excluded days {', '.join(excluded)}" if excluded else ""), "queries": queries,
                          "notes": [f"the sqlite3 shell doesn't know (?i): `python3 -m toolkit.run sql {args.target}` without --json writes it another way"] if in_python else []}))


def one_report(job):
    """Runs one report."""
    args, cfg, engine, search_type, excluded, opts = job.args, job.cfg, job.engine, job.search_type, job.excluded, job.opts
    if not (args.target and args.start and args.end):
        job.error("report, --start and --end are required")
    started = time.time()
    if args.target in REPORTS:
        check_dates(cfg, "sqlite" if REPORTS[args.target].local else engine, args.start, args.end, search_type)
    res = run_report(args.target, cfg, engine, args.start, args.end, args.compare, search_type, excluded, opts)
    res["notes"] += break_notes(cfg, res)
    saved_folder = save(res, args.out, args.target, {"engine": "sqlite" if REPORTS[args.target].local else engine, "start": args.start, "end": args.end, "compare": args.compare,
                                                     "search_type": search_type, "excluded_days": excluded, "options": known_options(opts),
                                                     "seconds": round(time.time() - started, 2)})
    show(res, saved_folder, args.json)


def last_alerts_of(made, groups_now):
    """{segment: the refresh that alerted on it}, from the last refresh that checked it. One that couldn't check has no rows. With other
    page groups in the config a name can be another set of pages, so for the groups it's the last refresh that had the same ones."""
    whole, groups = None, None
    for one in reversed(made):
        same = one.get("page_groups_sha256") == groups_now
        if whole is not None and not same:
            continue
        for entry in sorted(os.listdir(one["folder"]), reverse=True):
            path = os.path.join(one["folder"], entry, "result.csv")
            if entry.endswith("_alerts") and os.path.exists(path) and os.path.getsize(path):
                alerted = {row["segment"]: one["name"] for row in read_csv(path) if row["alert"] == "True"}
                whole = {name: folder for name, folder in alerted.items() if name == "(all)"} if whole is None else whole
                groups = {name: folder for name, folder in alerted.items() if name != "(all)"} if same else None
                break
        if groups is not None:
            break
    return {**(whole or {}), **(groups or {})}


def _diff_overview(old_root, new_root):
    def load(root):
        # The newest overview in the folder comes first.
        for folder in sorted(os.listdir(root), reverse=True):
            if folder.endswith("_overview"):
                return {row["source_table"]: row for row in read_csv(os.path.join(root, folder, "result.csv"))}
        return {}
    old, new = load(old_root), load(new_root)
    lines = []
    for table, row in new.items():
        if table in old:
            lines.append(f"- {table}: clicks/day {old[table]['clicks_per_day_now']} -> {row['clicks_per_day_now']}; "
                         f"impressions/day {old[table]['impressions_per_day_now']} -> {row['impressions_per_day_now']}; "
                         f"position {old[table]['position_now']} -> {row['position_now']}")
    return lines or ["- no overview in the previous refresh to compare"]


def main(argv=None):
    try:
        return command(argv)
    except OverflowError:
        raise SystemExit("a date or a number of days or years in this command or in the config is too far away to work with")
    except json.JSONDecodeError as error:
        raise SystemExit(f"a file that this needs isn't whole, so it can't be read as JSON ({error}). Make the run again")


def command(argv):
    parser = argparse.ArgumentParser(prog="toolkit.run", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["list", "playbooks", "ask", "sql", "run", "sqlfile", "check", "record", "refresh", "render", "dashboard", "pack",
                                           "portfolio", "event", "events", "alerts", "impact", "pages", "test", "sites"])
    parser.add_argument("target", nargs="?", help="report name, .sql file, or run folder")
    parser.add_argument("more", nargs="?", help="test close: the name of the test")
    parser.add_argument("--name", help="test: the name of a test, also when it's called new or close")
    parser.add_argument("--config", default=os.path.join(HERE, "config.json"))
    parser.add_argument("--engine")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--compare", default="previous", choices=["previous", "yoy"])
    parser.add_argument("--search-type")
    parser.add_argument("--day")
    parser.add_argument("--years", type=int)
    parser.add_argument("--segment", help="segment_drill: the segment to look inside")
    parser.add_argument("--device", help="reports and dashboard: only MOBILE, DESKTOP or TABLET")
    parser.add_argument("--country", help="reports and dashboard: only one country, by its three letter code such as gbr")
    parser.add_argument("--brand", choices=BRANDS, help="reports and dashboard: only brand or only non-brand searches")
    parser.add_argument("--group", help="reports and dashboard: only one page group, which is a name in segments in the config")
    parser.add_argument("--page", help="reports: only this page, by its whole address. dashboard: everything about it")
    parser.add_argument("--query", help="reports: only this search. dashboard: everything about it")
    parser.add_argument("--grouping", help="a named URL grouping from the config's groupings (default: segments)")
    parser.add_argument("--query-grouping", help="a named query grouping from the config's query_groups (default: the first)")
    parser.add_argument("--file", help="a file of yours: a sitemap or list of pages (page_list, content_audit), a crawler's list of links (internal_links, orphan_pages), old and new addresses (moved_pages, moved_index, migration), a GA4 export (analytics_compare), the page you want for each search (wrong_page), cost and revenue (page_value), or a GA4 export or server log (ai_visits)")
    parser.add_argument("--days", type=int, default=28, help="refresh: length of the latest period; forecast: days ahead")
    parser.add_argument("--exclude", default="", help="comma-separated YYYY-MM-DD days to leave out (named and justified)")
    parser.add_argument("--set", action="append", default=[], help="sqlfile: replace text OLD=NEW (dates, url pattern)")
    parser.add_argument("--label", default="", help="record: a name for the known period")
    parser.add_argument("--json", action="store_true", help="print the result as JSON (for agents)")
    parser.add_argument("--configs", help="portfolio and sites: comma-separated config files, or a folder of *.json configs")
    parser.add_argument("--date")
    parser.add_argument("--what")
    parser.add_argument("--kind", default="site", help="event add: release, test, migration, content, tracking, algo ... or 'break' for a known break. test new: titles, links, refresh, schema or templates")
    parser.add_argument("--month", help="ask: a whole month as YYYY-MM, in place of --start and --end")
    parser.add_argument("--pairs", type=int, help="test new: the most pairs of pages, one changed and one not")
    parser.add_argument("--also", help="alerts and refresh: pulls, index, falls or all, for alerts that aren't about a page group")
    parser.add_argument("--notify", action="store_true", help="alerts and refresh: send the counts to the webhook in the config, when there are alerts")
    parser.add_argument("--confidence", default="reported")
    parser.add_argument("--serve", action="store_true", help="dashboard: serve it on 127.0.0.1, rebuilt from the data when opened")
    parser.add_argument("--port", type=int, default=8765, help="dashboard --serve: the port (0 picks a free one)")
    parser.add_argument("--max-age", type=float, help="dashboard --serve: minutes before a rebuild (default 0 on SQLite, 60 on BigQuery)")
    parser.add_argument("--redact-queries", action="store_true", help="pack: replace query text with labels and leave the SQL out")
    parser.add_argument("--write", action="store_true", help="events sync: write the dashboard dates into the config")
    parser.add_argument("--alert-drop", type=float, help="refresh: alert when a segment's clicks per day fall by at least this %% (your threshold)")
    parser.add_argument("--estimate", action="store_true", help="ask: dry-run the playbook's queries and report the total size first")
    parser.add_argument("--recent-days", type=int, default=7, help="alerts: the recent days checked")
    parser.add_argument("--baseline-weeks", type=int, default=8, help="alerts: weeks of same-weekday baseline before them")
    parser.add_argument("--by", help="pages: group by a column, such as segment, test.NAME or a page_data column")
    parser.add_argument("--impact-days", type=int, default=14, help="impact: days after each event against the same number before")
    parser.add_argument("--alert-min-clicks", type=float, default=0, help="refresh: only alert on segments with at least this many clicks per day before (your floor)")
    parser.add_argument("--out", default=os.path.join(ROOT, "runs"))
    args = parser.parse_args(argv)
    defaults = vars(parser.parse_args([args.action]))
    for option in parser._actions:                         # read once more without the defaults, for the options that were typed
        option.default = argparse.SUPPRESS
    given = parser.parse_args(argv)
    for option in ("days", "years", "recent_days", "baseline_weeks", "impact_days"):
        if getattr(args, option) is not None and getattr(args, option) < 1:
            raise SystemExit(f"--{option.replace('_', '-')} needs to be 1 or more")

    for option in FILTERS:
        if getattr(args, option) is not None and not getattr(args, option).strip():
            raise SystemExit(f"--{option} is empty")
        if getattr(args, option) and args.action not in ("run", "sql", "portfolio", "dashboard") and not (option == "group" and args.action == "test" and args.target == "new"):
            raise SystemExit(f"{args.action} has no --{option}: use it with run, sql, portfolio or dashboard")

    if args.more and not (args.action == "test" and args.target == "close"):
        parser.error(f"unrecognized arguments: {args.more}")
    if args.name and args.action != "test":
        raise SystemExit(f"{args.action} has no --name: it's for test")

    # These work on a saved run or on several configs, so they come before the config is read.
    before_config = {"list": list_reports, "playbooks": list_playbooks, "pack": make_pack, "render": make_page, "portfolio": portfolio, "sites": several_sites}
    refuse_unused(args, given, defaults, parser.error)
    job = Job(args, parser.error, defaults)
    if args.action in before_config:
        return before_config[args.action](job)
    if args.action == "dashboard" and args.target:
        if not os.path.isdir(args.target):
            raise SystemExit(f"no folder {args.target}")
        typed = next((option for option in (*FILTERS, "start", "end", "grouping", "search_type", "exclude", "compare", "serve") if getattr(args, option) != defaults[option]), None)
        if typed:
            raise SystemExit(f"a saved run keeps the dates and filters it was made with: leave out the folder to use --{typed.replace('_', '-')}")
        print(dashboard(args.target, config_for(args)))
        return
    job.read_config()
    actions = {"event": add_event, "events": sync_events, "alerts": watch, "impact": watch, "pages": page_reports, "test": page_reports, "sqlfile": run_sql_file,
               "check": check_periods, "record": record_period, "refresh": refresh, "dashboard": make_dashboard, "ask": ask, "sql": print_sql, "run": one_report}
    if args.action not in ("event", "events", "alerts", "impact"):
        for excluded_day in job.excluded:
            check_date(excluded_day, "excluded day")
    try:
        return actions[args.action](job)
    except sqlite3.Error as error:
        raise SystemExit(f"the local copy ({job.cfg.get('sqlite_db', 'GSC-setup/gsc.db')}) can't answer this: {error}")
    except (FileNotFoundError, NotADirectoryError, PermissionError) as error:
        raise SystemExit(f"{error.strerror}: {error.filename}")


if __name__ == "__main__":
    main()
