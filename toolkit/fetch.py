"""Gets the rows of a report: checks the dates, builds the SQL and runs it on the local copy or on BigQuery. It prints and saves nothing."""
import csv
import datetime as dt
import io
import os
import re
import sqlite3
import subprocess
from contextlib import closing

from . import content, explore, filters, indexing, insights, moves, outside, rankings, trends
from .config import ROOT, check_patterns, did_you_mean
from .dialect import Dialect
from .events import affects, breaks_in
from .playbooks import PLAYBOOKS
from .reports import NO_QUERIES, AI, REPORTS, SITE, URL, days_sql, days_with_places, page_days


TEXT_COLUMNS = {"key", "query", "url", "page", "segment", "query_class", "site_url", "period", "source_table", "level",
                "week_start", "day", "last_day", "year_month", "year", "week", "country", "device", "search_type", "name",
                "bucket", "query_group", "query_type", "appearance", "value", "state", "band", "best_week", "first_seen", "last_seen", "data_start", "by_week", "top_3", "top_10"}


def check_date(text, what):
    # The pattern is strict because newer Pythons' fromisoformat also accepts 20261102.
    valid = re.fullmatch(r"\d{4}-\d{2}-\d{2}", text or "")
    try:
        valid = valid and 1990 < dt.date.fromisoformat(text).year < 2200           # sums with dates stop at the year 9999
    except ValueError:
        valid = None
    if not valid:
        raise SystemExit(f"{what} {text!r} is not a YYYY-MM-DD date")


# Clicks only, or no dates to compare, or they list the breaks themselves.
ONE_SEARCH_TYPE = "one search type per result (for example WEB); ALL would mix web, image, video, news and Discover"
ONE_PERIOD = ("brand_helper", "outlier_days", "weekly", "segment_helper", "ai_share", "conversational_share",
              "conversational_queries", "ai_signal_check") + insights.CURRENT_ONLY + rankings.CURRENT_ONLY + explore.CURRENT_ONLY + content.CURRENT_ONLY + indexing.CURRENT_ONLY + outside.CURRENT_ONLY + trends.CURRENT_ONLY + moves.CURRENT_ONLY
NO_BREAK_NOTE = ("forecast", "weekly", "index_status", "index_changes", "sitemap_gaps", "segment_helper", "brand_helper", "outlier_days", "outlier_drivers")


# The options that only some reports read, and the reports that set the dates they compare themselves.
ONLY_FOR = {"day": ("outlier_drivers",), "segment": ("segment_drill",), "years": ("seasonality",), "query_grouping": ("query_groups",), "days": ("forecast",),
            "file": ("page_list", "internal_links", "orphan_pages", "moved_pages", "moved_weeks", "moved_index", "analytics_compare", "wrong_page", "page_value", "ai_visits")}
GROUPED = ("contribution", "reach", "update_windows", "page_lifecycle", "segment_drill", "daily_segments", "segment_helper", "page_value", "update_recovery", "new_pages", "moved_pages", "moved_weeks", "ai_groups")
OWN_COMPARISON = ("outlier_drivers", "update_windows", "update_drivers", "yoy_monthly", "seasonality")
BOTH_PERIODS = ("daily_segments", "content_gaps")          # these read all the days there are, whatever the comparison


def refuse_options(report, asked):
    """Stops on an option that this report would accept and do nothing with. asked has the options that somebody gave."""
    for name, reports in ONLY_FOR.items():
        if name in asked and report not in reports:
            raise SystemExit(f"{report} doesn't use --{name.replace('_', '-')}: it's for {' and '.join([', '.join(reports[:-1]), reports[-1]] if reports[1:] else reports)}")
    if asked.get("grouping") and not asked.get("group") and report not in GROUPED:
        raise SystemExit(f"{report} doesn't use --grouping: it has no page groups, unless you choose one with --group")
    if asked.get("compare") == "yoy" and (report in ONE_PERIOD or report in OWN_COMPARISON or report in BOTH_PERIODS):
        raise SystemExit(f"{report} doesn't use --compare: it {'has its own dates to compare with' if report in OWN_COMPARISON else 'gives the same rows either way' if report in BOTH_PERIODS else 'is about one period'}")


def break_notes(cfg, result):
    """A CHECK note for each known break in Google's data that the report's dates touch. The playbooks list these as limits."""
    if result["report"] in NO_BREAK_NOTE:
        return []
    found = []
    for window in result["windows"]:
        for known_break in cfg.get("known_breaks", []):
            try:
                if known_break not in found and breaks_in({"known_breaks": [known_break]}, [window["current"]] + ([] if result["report"] in ONE_PERIOD else [window["comparison"]])):
                    found.append(known_break)
            except ValueError:
                continue                    # a date that cannot be read; the playbooks name it
    return [break_line(known_break) for known_break in found]


def break_line(known_break):
    """One known break as a note: its dates, what happened and the numbers it makes hard to compare, when that's known."""
    numbers = ["CTR" if name == "ctr" else name for name in affects(known_break) or ()]
    return (f"CHECK: known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}"
            + (f" [affects {' and '.join([', '.join(numbers[:-1]), numbers[-1]] if numbers[1:] else numbers)}]" if numbers else ""))


def click_breaks(cfg, pairs):
    """The same notes for figures that are only about clicks. pairs holds the (current, comparison) dates. A break that's known to leave
    clicks alone isn't one of them."""
    about_clicks = [known_break for known_break in cfg.get("known_breaks", []) if (lambda numbers: numbers is None or "clicks" in numbers)(affects(known_break))]
    windows = [{"current": [str(day) for day in current], "comparison": [str(day) for day in comparison]} for current, comparison in pairs]
    return break_notes({"known_breaks": about_clicks}, {"report": "clicks", "windows": windows})


def check_dates(cfg, engine, start, end, search_type):
    """Refuses dates with no data in the local copy and says which dates there are, because an empty report reads like a clean one."""
    check_date(start, "--start")
    check_date(end, "--end")
    if end < start:
        raise SystemExit("end is before start")
    path, search_type = os.path.join(ROOT, cfg.get("sqlite_db", "GSC-setup/gsc.db")), search_type.upper()
    if search_type == "ALL":
        raise SystemExit(ONE_SEARCH_TYPE)
    if engine != "sqlite" or not os.path.exists(path):
        return
    found, others, sites = [], set(), set()
    connection = sqlite3.connect(path)
    for table in ("searchdata_site_impression", "searchdata_url_impression", AI):
        try:
            first, last = connection.execute(f"SELECT MIN(data_date), MAX(data_date) FROM {table} WHERE site_url = ? AND search_type = ?", (cfg["site_url"], search_type)).fetchone()
            if not first:
                others |= {row[0] for row in connection.execute(f"SELECT DISTINCT search_type FROM {table} WHERE site_url = ?", (cfg["site_url"],))}
                sites |= {row[0] for row in connection.execute(f"SELECT DISTINCT site_url FROM {table}")}
        except sqlite3.OperationalError:
            continue
        found += [day for day in (first, last) if day]
    connection.close()
    if found and (end < min(found) or start > max(found)):
        raise SystemExit(f"no {search_type} data from {start} to {end}: the local copy has {min(found)} to {max(found)}")
    if others and not found:
        raise SystemExit(f"no {search_type} data in the local copy: it has {', '.join(sorted(others))}")
    if sites and not found and cfg["site_url"] not in sites:
        raise SystemExit(f"no data for {cfg['site_url']} in the local copy: it has {', '.join(sorted(sites))}. Check site_url in the config")


def known_report(report):
    """Refuses an unknown report. When the name is a playbook it says which command to use."""
    if report not in REPORTS:
        raise SystemExit(f"{report!r} is a playbook, not a report: use `ask {report}`" if report in PLAYBOOKS
                         else f"unknown report {report!r}{did_you_mean(report, REPORTS)}; see `list`")


def with_options(report, cfg, engine, search_type, opts=None):
    """The config with what somebody asked for in it. The report and the preview of its SQL both get it from here, so they read the same
    file and the same part of the site."""
    opts, grouping = opts or {}, (opts or {}).get("grouping")
    if grouping:
        if grouping.startswith("_") or grouping not in cfg.get("groupings", {}):
            raise SystemExit(f"no grouping {grouping!r} in the config (groupings: {', '.join(name for name in cfg.get('groupings', {}) if not name.startswith('_')) or 'none'})")
        cfg = dict(cfg, segments=cfg["groupings"][grouping])
    # Notes such as approximate counts describe the engine that ran. The BigQuery export doesn't have the local tables.
    return dict(cfg, engine="sqlite" if REPORTS[report].local else engine, _ahead=opts.get("days"), _search_type=search_type.upper(), _part=filters.chosen(opts),
                _file=opts.get("file") or cfg.get("_file"), _query_grouping=opts.get("query_grouping"), _segment=opts.get("segment"))


def windows(report, cfg, engine, start, end, compare, search_type, exclude, opts=None, shell=False):
    """Returns a list of (label, report sql, days sql, current, comparison). Ambiguous input is refused up front."""
    known_report(report)
    if search_type.upper() == "ALL":
        raise SystemExit(ONE_SEARCH_TYPE)
    if not re.fullmatch(r"[A-Z_]+", search_type.upper()):
        raise SystemExit(f"{search_type!r} isn't a search type: use WEB, IMAGE, VIDEO, NEWS, DISCOVER or GOOGLE_NEWS")
    check_date(start, "--start")
    check_date(end, "--end")
    for day in exclude:
        check_date(day, "excluded day")
    cfg = with_options(report, cfg, engine, search_type, opts)
    spec, dialect, search_type_upper = REPORTS[report], Dialect(cfg["engine"], cfg.get("project"), cfg.get("dataset"), shell), search_type.upper()
    wanted = cfg["_part"]
    others = {name: value for name, value in wanted.items() if name != spec.needs}
    if others and spec.local:
        raise SystemExit(f"{report} has no --{next(iter(others))}: its table doesn't have that")
    try:
        filters.check(cfg, wanted)
    except ValueError as error:
        raise SystemExit(str(error))
    if spec.needs and spec.needs not in wanted:
        raise SystemExit(f"{report} needs --{spec.needs}")
    try:
        plan = spec.plan(cfg, start, end, compare, dict(opts or {}, search_type=search_type_upper))
    except ValueError as error:
        raise SystemExit(str(error))
    part = filters.Part(dialect, cfg, others) if others else dialect
    return [(label, spec.build(cfg, part, current, comparison, exclude, search_type_upper),
             spec.days(cfg, filters.days_of(dialect, others), current, comparison, exclude, search_type_upper), current, comparison)
            for label, current, comparison in plan]


def build(report, cfg, engine, start, end, compare, search_type, exclude, opts=None):
    """The single-window form, kept for callers and tests. Returns (sql, days sql, current, comparison)."""
    _label, sql, days_query, current, comparison = windows(report, cfg, engine, start, end, compare, search_type, exclude, opts)[0]
    return sql, days_query, current, comparison


def every_day_sql(report, cfg, engine, current, comparison, exclude, search_type, opts=None):
    """With a filter, a report by day or week also asks which days have data for the whole site, because a day when nobody saw that part has
    no row of its own. Nothing for the other reports."""
    grain, wanted = REPORTS[report].grain, filters.chosen(opts)
    if not grain or not wanted:
        return None
    return filters.days_sql(cfg, filters.days_of(Dialect(engine, cfg.get("project"), cfg.get("dataset")), wanted), current, comparison, exclude, search_type.upper(), grain)


def strip_comments(sql):
    return "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))


def translate(sql, cfg, engine, sets=()):
    """A standard queries/*.sql report for this config and engine. It fills in the property and the table names and
    turns SQLite date functions into BigQuery ones."""
    dialect = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    sql = strip_comments(sql)
    swaps = {}
    for pair in sets:
        old, equals, new = pair.partition("=")
        if not old or not equals:
            raise SystemExit(f"--set {pair!r} needs the form OLD=NEW")
        swaps.setdefault(old, new)
    if swaps:                                              # all at once, so a new date that is also an old one isn't replaced again
        sql = re.sub("|".join(re.escape(old) for old in sorted(swaps, key=len, reverse=True)), lambda match: swaps[match.group(0)], sql)
    sql = sql.replace("'sc-domain:example.com'", dialect.string(cfg["site_url"]))
    # Table names with a project and dataset in front, then bare table names.
    sql = re.sub(r"`?[\w-]+\.[\w-]+\.(searchdata_(?:site|url)_impression)`?", lambda match: dialect.table(match.group(1)), sql)
    sql = re.sub(r"(?<![.`\w])(searchdata_(?:site|url)_impression)\b(?!`)", lambda match: dialect.table(match.group(1)), sql)
    if engine == "bigquery":
        sql = re.sub(r"DATE\(\s*data_date\s*,\s*'-6 days'\s*,\s*'weekday 1'\s*\)", "DATE_TRUNC(data_date, WEEK(MONDAY))", sql)
        sql = re.sub(r"strftime\(\s*'([^']+)'\s*,\s*data_date\s*\)", r"FORMAT_DATE('\1', data_date)", sql)
        sql = re.sub(r"\bis_anonymized_query\s*=\s*0\b", "is_anonymized_query = FALSE", sql)
        sql = re.sub(r"\bis_anonymized_query\s*=\s*1\b", "is_anonymized_query = TRUE", sql)
        leftover = re.findall(r"strftime|'weekday \d'|julianday|date\(\s*'now'", sql, re.I)
        if leftover:
            raise SystemExit(f"SQLite date functions left after translation: {leftover}")
    return sql


def search_types_in(sql):
    """The search types that a query names, and whether it's a list of the ones to leave out."""
    named = re.search(r"\bsearch_type\s*(=|IN|NOT\s+IN)\s*\(?\s*('\w+'(?:\s*,\s*'\w+')*)", strip_comments(sql), re.I)
    return (re.findall(r"\w+", named.group(2)), named.group(1).upper().startswith("NOT")) if named else ([], False)


def instead(sql, start=None, end=None, search_type=None):
    """The --set options that do for this file what --start, --end and --search-type do for a report."""
    sql, out = strip_comments(sql), []
    days = sorted(set(re.findall(r"'(\d{4}-\d{2}-\d{2})'", sql)))
    if start or end:
        if len(days) == 2:
            out += [f"--set {old}={new}" for old, new in zip(days, (start, end)) if new and new != old]
        elif days:
            out += [f"--set {day}=YYYY-MM-DD" for day in days]
    types, leaves_out = search_types_in(sql)
    if search_type and len(types) == 1 and not leaves_out:
        out.append(f"--set \"'{types[0]}'='{search_type.upper()}'\"")
    return out


def run_sqlite(sql, cfg):
    path = os.path.join(ROOT, cfg.get("sqlite_db", "GSC-setup/gsc.db"))
    if not os.path.exists(path):
        raise SystemExit(f"no database at {path}: run a pull first, or fix sqlite_db in the config")
    with closing(sqlite3.connect(path)) as connection:
        connection.create_function("REGEXP", 2, lambda pattern, text: text is not None and re.search(pattern, text) is not None, deterministic=True)
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(sql)], None


def run_bigquery(sql, cfg):
    limit_bytes = int(float(cfg.get("cost_limit_gb", 20)) * 1e9)
    command = ["bq", "--quiet", f"--project_id={cfg['project']}", "query", "--use_legacy_sql=false"]
    dry_run = subprocess.run(command + ["--dry_run"], input=sql, capture_output=True, text=True)
    match = re.search(r"process (\d+) bytes", dry_run.stdout + dry_run.stderr)
    if dry_run.returncode != 0 or not match:
        raise SystemExit("dry run failed:\n" + (dry_run.stderr or dry_run.stdout)[-1500:])
    estimated_bytes = int(match.group(1))
    if estimated_bytes > limit_bytes:
        raise SystemExit(f"dry run: {estimated_bytes / 1e9:.1f} GB is above cost_limit_gb ({limit_bytes / 1e9:g} GB). Narrow the dates or raise the limit.")
    result = subprocess.run(command + ["--format=csv", "--max_rows=1000000", f"--maximum_bytes_billed={limit_bytes}"],
                            input=sql, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit("query failed:\n" + result.stderr[-1500:])
    return coerce(list(csv.DictReader(io.StringIO(result.stdout)))), estimated_bytes


def coerce(rows):
    """bq --format=csv returns text. Numbers become numbers again, except in text columns such as "007" and for nan
    or inf. An empty cell outside a text column was NULL, as the position is on every Discover row."""
    for row in rows:
        for column, value in row.items():
            if column not in TEXT_COLUMNS and value == "":
                row[column] = None
            elif column in TEXT_COLUMNS or not re.fullmatch(r"-?\d+(\.\d+)?([eE][+-]?\d+)?", value or ""):
                continue
            else:
                row[column] = int(value) if re.fullmatch(r"-?\d+", value) else float(value)
    return rows


def in_order(rows, sql):
    """The rows in the order of their text columns, which start with the day or week when there is one. A database can
    return them in any order. Without this, rows with an equal change could swap places, or drop out of a top 25, from one
    run to the next. A query with a LIMIT has sorted its rows itself."""
    if re.search(r"\bLIMIT \d+$", sql.strip()):
        return rows
    return sorted(rows, key=lambda row: [value for value in row.values() if isinstance(value, str)])


def engine_of(cfg, engine):
    engine = engine or cfg.get("engine", "sqlite")
    if engine not in ("sqlite", "bigquery"):
        raise SystemExit(f"no engine {engine!r}: it is sqlite or bigquery")
    if engine == "sqlite":
        check_patterns(cfg)
    return engine


def runner_for(engine):
    return run_bigquery if engine == "bigquery" else run_sqlite


def page_gaps(report, sql, ndays, current, comparison, exclude):
    """What to say first about days without page data. A report with days of its own that aren't the page table's says it itself."""
    if URL not in sql or REPORTS[report].days not in (days_sql, days_with_places) and "now" not in ndays.get(URL, {}):
        return []
    return page_days(ndays, current, None if report in ONE_PERIOD or comparison == current else comparison, exclude)


def run_report(report, cfg, engine, start, end, compare="previous", search_type="WEB", exclude=(), opts=None):
    """Returns a dict of label, rows, notes, sql, windows and bytes. Multi-window reports get a 'window' column."""
    known_report(report)
    exclude = list(exclude)
    spec = REPORTS[report]
    engine = "sqlite" if spec.local else engine
    runner = runner_for(engine)
    cfg = with_options(report, cfg, engine, search_type, opts)
    by_window, all_rows, notes, queries, window_records, bytes_processed = [], [], [], [], [], 0
    for label, sql, days_query, current, comparison in windows(report, cfg, engine, start, end, compare, search_type, exclude, opts):
        sql, days_query = strip_comments(sql), strip_comments(days_query)
        try:
            raw, report_bytes = runner(sql, cfg)
        except sqlite3.OperationalError as error:
            if f"no such table: {AI}" in str(error):
                raise SystemExit("no AI search data in the local database: run GSC-setup/basic_ai_pull.py first")
            missing = next((script for table, script in insights.LOCAL_SCRIPTS.items() if f"no such table: {table}" in str(error)), None)
            if missing:
                raise SystemExit(f"{report} needs data that isn't in the local database: run {missing} first")
            if spec.local and "no such table" in str(error):
                raise SystemExit(f"{report} also needs your queries in the local database: run GSC-setup/basic_gsc_pull.py first")
            raise
        raw = in_order(raw, sql)
        every_day = every_day_sql(report, cfg, engine, current, comparison, exclude, search_type, opts)
        if every_day:
            on_days, more = runner(every_day, cfg)
            raw, report_bytes = filters.with_empty_days(raw, on_days, spec.grain), None if report_bytes is None else report_bytes + (more or 0)
        days_rows, days_bytes = runner(days_query, cfg)
        bytes_processed = None if report_bytes is None else bytes_processed + report_bytes + (days_bytes or 0)
        ndays = {}
        for row in days_rows:
            ndays.setdefault(row["source_table"], {})[row["period"]] = int(row["days"])
        error_text, gaps = None, page_gaps(report, sql, ndays, current, comparison, exclude)
        nothing = bool(gaps) and not ndays.get(URL, {}).get("now") or not any(count for periods in ndays.values() for count in periods.values())
        if not raw and filters.chosen(opts) and not spec.local and not nothing:
            gaps.append("nothing in the data matches these filters. Check that a page or a search is written exactly as in Search Console")
        try:
            rows, window_notes = spec.derive(raw, cfg, current, comparison, exclude, ndays)
            said = [note for note in window_notes if note.startswith(f"{URL}: ")]            # by the report itself, for its figures per day
            gaps = said + [note for note in gaps if not said or not note.startswith("CHECK: page data")]
            window_notes = gaps + [note for note in window_notes if note not in said] if spec.table == URL or not said else gaps[len(said):] + window_notes          # overview is about both tables and says it after how they compare
        except ValueError as error:
            if not label:
                raise SystemExit(f"{error}{'. ' + gaps[0][len('CHECK: '):].split(', so clicks')[0].capitalize() if nothing and gaps and 'no days with' not in str(error) else ''}")
            rows, window_notes, error_text = [], [f"not measured: {error}"], str(error)
        if label:
            rows = [dict(window=label, **row) for row in rows]
            by_window.append((label, window_notes))
        else:
            notes += window_notes
        all_rows += rows
        queries.append(sql)
        window_records.append({"label": label, "current": [str(current[0]), str(current[1])],
                               "comparison": [str(comparison[0]), str(comparison[1])],
                               "days_with_data": ndays, "error": error_text})
    # A note that every window has is said once, and the others say which window they're about.
    measured = [told for _label, told in by_window if not (told and told[0].startswith("not measured"))]
    everywhere = [note for note in measured[0] if all(note in told for told in measured)] if len(measured) > 1 else []
    notes += everywhere + [f"{label}: {note}" for label, told in by_window for note in told if note not in everywhere]
    notes += filters.notes({name: value for name, value in filters.chosen(opts).items() if name != spec.needs})
    first_window = window_records[0]
    # These reports read the current period only.
    current_only = report in ONE_PERIOD
    label = f"{report}; search type {search_type.upper()}; " + (
        f"{first_window['current'][0]}..{first_window['current'][1]}" if current_only and len(window_records) == 1 else
        f"current {first_window['current'][0]}..{first_window['current'][1]}; compared with {first_window['comparison'][0]}..{first_window['comparison'][1]} ({compare})"
        if len(window_records) == 1 else f"{len(window_records)} windows in {start}..{end}")
    label += "".join(f"; {name} {value}" for name, value in filters.chosen(opts).items())
    if report == "forecast" and all_rows:                    # it starts after the last day with data, which can be long before --end
        first = dt.date.fromisoformat(all_rows[0]["from"])
        label += f"; forecast for {first}..{all_rows[-2]['to']} from data up to {first - dt.timedelta(days=1)}"
    if exclude:
        label += f"; excluded days {', '.join(exclude)}"
    return {"report": report, "label": label, "rows": all_rows, "notes": notes, "sql": "\n;\n".join(queries),
            "windows": window_records, "bytes_processed": bytes_processed, "search_type": search_type.upper(), "excluded_days": exclude, "filters": filters.chosen(opts), "site_url": cfg["site_url"]}


def period_totals(cfg, engine, start, end, st):
    """(raw clicks and impressions, days with data) in both tables, not per day, for the known-period checks. Without the days, a period
    with no data looks like one with no clicks."""
    dialect = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    sql = "\n UNION ALL \n".join(
        f"SELECT '{table}' AS source_table, SUM(clicks) AS clicks, SUM(impressions) AS impressions, COUNT(DISTINCT data_date) AS days FROM {dialect.table(table)} "
        f"WHERE site_url = {dialect.string(cfg['site_url'])} AND search_type = {dialect.string(st)} "
        f"AND data_date BETWEEN {dialect.date(start)} AND {dialect.date(end)}" for table in (SITE, URL))
    rows, _ = runner_for(engine)(sql, cfg)
    rows = sorted(rows, key=lambda row: row["source_table"])
    return {row["source_table"]: {"clicks": row["clicks"] or 0, "impressions": row["impressions"] or 0} for row in rows}, {row["source_table"]: int(row["days"] or 0) for row in rows}


def only_pages(cfg, engine, search_type):
    """Whether this search type is only in the page table. The API gives Discover and Google News by page, so a local copy has no rows for the whole site."""
    if search_type not in NO_QUERIES or engine != "sqlite":
        return False
    d = Dialect(engine)
    has = lambda table: bool(run_sqlite(f"SELECT 1 AS found FROM {d.table(table)} WHERE site_url = {d.string(cfg['site_url'])} AND search_type = {d.string(search_type)} LIMIT 1", cfg)[0])
    return has(URL) and not has(SITE)


def needs_whole_site(cfg, engine, search_type, what):
    """Stops before a report says that there's no data."""
    if only_pages(cfg, engine, search_type):
        raise SystemExit(f"{what} doesn't work with {search_type} here, because the local copy only has it by page. Use `run movers`, `alerts` or `ask monthly_report` with --search-type {search_type}")


def latest_day(cfg, engine, st):
    dialect = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    rows, _ = runner_for(engine)(f"SELECT {dialect.day_text('MAX(data_date)')} AS last_day FROM {dialect.table(URL if st in NO_QUERIES else SITE)} "
                                 f"WHERE site_url = {dialect.string(cfg['site_url'])} AND search_type = {dialect.string(st)}", cfg)
    if not rows or not rows[0]["last_day"]:
        raise SystemExit("no data for this property and search type")
    return str(rows[0]["last_day"])[:10]


def dry_run_bytes(sql, cfg):
    dry_run = subprocess.run(["bq", "--quiet", f"--project_id={cfg['project']}", "query", "--use_legacy_sql=false", "--dry_run"],
                             input=sql, capture_output=True, text=True)
    match = re.search(r"process (\d+) bytes", dry_run.stdout + dry_run.stderr)
    if dry_run.returncode != 0 or not match:
        raise SystemExit("dry run failed:\n" + (dry_run.stderr or dry_run.stdout)[-800:])
    return int(match.group(1))
