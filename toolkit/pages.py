"""The page table and page tests. The URL is the join between Search Console and any other data about your pages.

  python3 -m toolkit.run pages --start D1 --end D2                 one row for each page, with every joined column
  python3 -m toolkit.run pages --start D1 --end D2 --by COLUMN     the same figures grouped by any of those columns
  python3 -m toolkit.run test                                      the tests in the config
  python3 -m toolkit.run test NAME [--end D]                       groups of pages before and after the test's start

Google, a crawler and a CMS write the same address in different ways, so every join uses url_key and never the raw URL.
"page_data" in the config lists CSV files with a URL column. Their columns become NAME.COLUMN. "tests" puts pages into
groups by a pattern, by a list or by one of those columns, and the group becomes the column test.NAME.

How a test is measured: each group's change from before to after, against the control group's change over the same days.
The unit is the page. The p-value is how often a random split of the same pages gives a gap at least as big, and the
interval comes from resampling pages. A test with "pairs", as `test new` makes them, swaps the two pages of a pair instead and resamples
whole pairs, because that's how its pages were picked. The same comparison one period earlier shows if the groups were already moving
apart before the start."""
import csv
import itertools
import datetime as dt
import math
import os
import random
import re
import sqlite3

from . import lists, outside, stats
from .config import ROOT
from .dialect import Dialect
from .fetch import check_date, run_sqlite, runner_for
from .lists import segment_of, url_key
from .reports import AI, URL, ai_error_days, pct

METRICS = ("clicks", "impressions", "ctr", "position", "ai_impression_share")
LEAST_PAGES = 10         # in each group: with fewer, a random split of pages has too few outcomes to test against
OUTCOMES = ("conversions", "revenue")          # only in a test with a file that has them for each page and day
FIELDS = 6               # clicks, impressions, position sum, impressions behind the position, AI impressions, impressions behind the AI share


def some(items, most=3):
    items = sorted(items)
    return ", ".join(items[:most]) + (f" and {len(items) - most} more" if len(items) > most else "")


def load_page_data(cfg):
    """[{name, columns, rows: {url_key: {column: value}}}] from the CSV files in page_data."""
    sources = []
    for entry in cfg.get("page_data", []):
        name, path = entry.get("name", ""), entry.get("file", "")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name == "test" or name in {source["name"] for source in sources}:
            raise ValueError(f"page_data: {name!r} must be its own name in lower-case letters, digits and _, and not 'test'")
        full = os.path.join(ROOT, os.path.expanduser(path))
        if not path or not os.path.isfile(full):
            raise ValueError(f"page_data {name}: no file at {full}")
        with open(full, newline="", encoding="utf-8-sig") as file:
            # A GA4 export has notes that start with # above its header. Below the header a # is just text.
            column, top = entry.get("url", "url"), ""
            for top in file:
                if top.strip() and (not top.startswith("#") or column in next(csv.reader([top]))):
                    break
            else:
                top = ""
            reader = csv.DictReader(itertools.chain([top] if top else [], file))
            header = reader.fieldnames or []
            if column not in header:
                raise ValueError(f"page_data {name}: no column {column!r} in {path} (it has {', '.join(header)})")
            columns = entry.get("columns") or [other for other in header if other != column]
            missing = [wanted for wanted in columns if wanted not in header]
            if missing:
                raise ValueError(f"page_data {name}: no column {', '.join(missing)} in {path}")
            rows, clash = {}, set()
            for row in reader:
                if not (row[column] or "").strip():
                    continue
                key, values = url_key(row[column], cfg.get("host", "")), {wanted: (row[wanted] or "").strip() for wanted in columns}
                if rows.setdefault(key, values) != values:
                    clash.add(key)
        if clash:
            raise ValueError(f"page_data {name}: {len(clash)} pages have more than one row with different values, so the join is not clear: {some(clash)}")
        sources.append({"name": name, "columns": columns, "rows": rows})
    return sources


def joined(url, cfg, sources):
    key = url_key(url, cfg.get("host", ""))
    return {f"{source['name']}.{column}": source["rows"].get(key, {}).get(column, "") for source in sources for column in source["columns"]}


def test_config(cfg, name, sources):
    """One test from the config, checked: {name, start, end, control, groups: {group: rule(url, columns)}}."""
    found = [test for test in cfg.get("tests", []) if test.get("name") == name]
    if len(found) != 1:
        raise ValueError(f"{'no' if not found else 'more than one'} test {name!r} in the config (tests: {', '.join(test.get('name', '?') for test in cfg.get('tests', [])) or 'none'})")
    test, host = found[0], cfg.get("host", "")
    check_date(test.get("start"), f"test {name}: start")
    if test.get("end"):
        check_date(test["end"], f"test {name}: end")
    groups = {group: rule for group, rule in (test.get("groups") or {}).items() if not group.startswith("_")}
    if len(groups) < 2:
        raise ValueError(f"test {name}: it needs two groups or more")
    control = test.get("control") or next(iter(groups))
    if control not in groups:
        raise ValueError(f"test {name}: the control {control!r} is not one of its groups")
    known, rules = {f"{source['name']}.{column}" for source in sources for column in source["columns"]}, {}
    for group, rule in groups.items():
        if isinstance(rule, str) and rule.strip():
            try:
                pattern = re.compile(rule.replace("{host}", re.escape(host)))
            except re.error as error:
                raise ValueError(f"test {name}, group {group}: not a valid pattern: {error}")
            rules[group] = lambda url, columns, pattern=pattern: bool(pattern.search(url))
        elif isinstance(rule, list) and rule:
            keys = {url_key(url, host) for url in rule}
            rules[group] = lambda url, columns, keys=keys: url_key(url, host) in keys
        elif isinstance(rule, dict) and rule.get("column") in known and "equals" in rule:
            rules[group] = lambda url, columns, column=rule["column"], value=str(rule["equals"]): columns[column] == value
        else:
            raise ValueError(f'test {name}, group {group}: use a pattern, a list of URLs, or {{"column": "NAME.COLUMN", "equals": "value"}} '
                             f"with a column from page_data (columns: {', '.join(sorted(known)) or 'none'})")
    return {"name": name, "start": test["start"], "end": test.get("end"), "control": control, "groups": rules, "kind": test.get("kind"), **pairs_of(test, name, groups, control, host)}


def pairs_of(test, name, groups, control, host):
    """{"pairs": [(changed, unchanged)] as url_keys, "unused": why the pairs in the config can't be used}. A test that somebody edited still
    works without its pairs, and one that can't use them mustn't stop the reports that read every test."""
    written, unused = test.get("pairs"), lambda why: {"pairs": [], "unused": why}
    if not written:
        return unused("")
    if len(groups) != 2 or not all(isinstance(rule, list) for rule in groups.values()):
        return unused("they need two groups that are both a list of URLs")
    if not isinstance(written, list) or not all(isinstance(pair, list) and len(pair) == 2 and all(isinstance(url, str) and url.strip() for url in pair) for pair in written):
        return unused('they have to look like [["/changed-page/", "/unchanged-page/"]]')
    left, changed = ({url_key(url, host) for url in groups[group]} for group in (control, next(group for group in groups if group != control)))
    pairs = [tuple(url_key(url, host) for url in pair) for pair in written]
    pairs = [(two, one) if one in left and two in changed else (one, two) for one, two in pairs]          # either order is clear from the groups
    paired = [url for pair in pairs for url in pair]
    if len(set(paired)) < len(paired):
        return unused("a page is in them twice")
    apart = len((left | changed) ^ set(paired))
    if apart:
        return unused(f"{apart} page{' is' if apart == 1 else 's are'} in a group or in a pair and not in both")
    mixed = sum(one not in changed or two not in left for one, two in pairs)
    return unused(f"{mixed} of them {'has' if mixed == 1 else 'have'} both pages in one group") if mixed else {"pairs": pairs, "unused": ""}


def group_of(test, url, columns):
    groups = [group for group, rule in test["groups"].items() if rule(url, columns)]
    if len(groups) > 1:
        raise ValueError(f"test {test['name']}: {url} is in more than one group ({', '.join(groups)}), so it cannot be compared")
    return groups[0] if groups else ""


def fetch(cfg, engine, windows, search_type, excluded):
    """({url: {window: [the six FIELDS]}}, {window: days}, {window: days with AI figures}, complete, sql). windows is {name: (start, end)}.

    The API gives no row for a query that Google does not name, so page clicks from an API pull are too low. The AI
    table has Google's full figure for each page. When it covers the same days, clicks and impressions come from it."""
    def query(table, columns, dialect, extra=""):
        period = "CASE " + " ".join(f"WHEN data_date BETWEEN {dialect.date(str(a))} AND {dialect.date(str(b))} THEN '{name}'" for name, (a, b) in windows.items()) + " END"
        where = (f"site_url = {dialect.string(cfg['site_url'])} AND search_type = {dialect.string(search_type)}{extra} AND ("
                 + " OR ".join(f"data_date BETWEEN {dialect.date(str(a))} AND {dialect.date(str(b))}" for a, b in windows.values()) + ")"
                 + (f" AND data_date NOT IN ({', '.join(dialect.date(day) for day in excluded)})" if excluded else ""))
        source = f"FROM {dialect.table(table)} WHERE {where}"
        return f"SELECT {columns}, {period} AS period {source} GROUP BY 1, period", f"SELECT {period} AS period, COUNT(DISTINCT data_date) AS days {source} GROUP BY 1"

    sql, days_sql = query(URL, "url, SUM(clicks) AS clicks, SUM(impressions) AS impressions, SUM(sum_position) AS position_sum", Dialect(engine, cfg.get("project"), cfg.get("dataset")))
    runner = runner_for(engine)
    rows, days = runner(sql, cfg)[0], {row["period"]: row["days"] for row in runner(days_sql, cfg)[0]}
    ai_sql, ai_days_sql = query(AI, "value AS url, SUM(all_clicks) AS clicks, SUM(all_impressions) AS impressions, SUM(ai_impressions) AS ai", Dialect("sqlite"),
                                " AND dimension = 'page' AND all_impressions IS NOT NULL")
    try:
        ai_rows, ai_days = run_sqlite(ai_sql, cfg)[0], {row["period"]: row["days"] for row in run_sqlite(ai_days_sql, cfg)[0]}
    except (sqlite3.OperationalError, SystemExit):         # no AI pull, or no local database at all
        ai_rows, ai_days = [], {}
    complete = engine == "sqlite" and bool(days) and all(ai_days.get(name, 0) == days.get(name, 0) for name in windows)
    pages, blank = {}, lambda: {name: [0, 0, 0.0, 0, 0, 0] for name in windows}
    for row in rows:
        if not row["url"]:                 # Google names no page for some Discover rows
            continue
        values = pages.setdefault(row["url"], blank())[row["period"]]
        if row["position_sum"] is not None:
            values[2], values[3] = row["position_sum"], row["impressions"]
        if not complete:
            values[0], values[1] = row["clicks"], row["impressions"]
    for row in ai_rows:
        if not complete and row["url"] not in pages:
            continue
        values = pages.setdefault(row["url"], blank())[row["period"]]
        values[4], values[5] = row["ai"], row["impressions"]
        if complete:
            values[0], values[1] = row["clicks"], row["impressions"]
    return pages, days, ai_days, complete, sql + "\n;\n" + ai_sql


def one_row_each(pages, cfg):
    """{url: figures} with one entry for each url_key, and how many addresses were put together. Google can list a page
    under http and https or with a #fragment. The url is the address with the most impressions."""
    by_key = {}
    for url, windows in pages.items():
        by_key.setdefault(url_key(url, cfg.get("host", "")), []).append((url, windows))
    out = {}
    for found in by_key.values():
        main = max(found, key=lambda item: (sum(values[1] for values in item[1].values()), item[0]))[0]
        out[main] = {window: total(windows[window] for _url, windows in found) for window in found[0][1]}
    return out, len(pages) - len(out)


def total(vectors, width=FIELDS):
    return [sum(column) for column in zip(*vectors)] or [0] * width


def figures(values, days):
    """What a reader sees for one page or one group."""
    clicks, impressions, position_sum, position_impressions, ai, ai_of = values if days else (None, None, 0, 0, 0, 0)            # no day with data isn't the same as no clicks
    return {"clicks": clicks, "impressions": impressions, "clicks_per_day": round(clicks / days, 2) if days else None,
            "impressions_per_day": round(impressions / days, 1) if days else None, "ctr": round(clicks / impressions, 4) if impressions else None,
            "position": round(position_sum / position_impressions + 1, 2) if position_impressions else None, "ai_impression_share_pct": pct(ai, ai_of)}


def source_note(complete, engine, search_type="WEB"):
    if search_type in ("DISCOVER", "GOOGLE_NEWS") and not complete:          # these have no queries
        return "clicks and impressions are for each page; clicks that Google names no page for are left out"
    if engine == "bigquery":
        return "clicks and impressions are from the BigQuery export, with the queries that Google does not name"
    return ("clicks and impressions are Google's full figures for each page (from basic_ai_pull.py); position is from the queries that Google names" if complete else
            "clicks and impressions are from the queries that Google names, so they can be well below Search Console's page figures; GSC-setup/basic_ai_pull.py for the same days gives the full ones (from 18 May 2026)")


def page_table(cfg, engine, current, previous, search_type, excluded, by=None):
    """(rows, notes, sql). One row for each page, or for each value of the column by."""
    sources = load_page_data(cfg)
    tests = [test_config(cfg, test.get("name"), sources) for test in cfg.get("tests", [])]
    pages, days, ai_days, complete, sql = fetch(cfg, engine, {"now": current, "prev": previous}, search_type, excluded)
    pages, merged = one_row_each(pages, cfg)
    if not days.get("now"):
        raise ValueError(f"no data for {current[0]}..{current[1]}")
    notes, table = [], []
    for name, window in (("now", current), ("prev", previous)):
        expected = (window[1] - window[0]).days + 1 - sum(str(window[0]) <= day <= str(window[1]) for day in excluded)
        if days.get(name, 0) < expected:
            notes.append(f"{window[0]}..{window[1]} has data on {days.get(name, 0)} of {expected} days; " + ("compare the per-day columns" if days.get(name) else "its columns are empty and there's nothing to compare with"))
        if ai_days and ai_days.get(name, 0) < days.get(name, 0):
            notes.append(f"{window[0]}..{window[1]} has AI figures on {ai_days.get(name, 0)} of {days.get(name, 0)} days, and the AI share is for those days")
    notes.append(source_note(complete, engine, search_type))
    keys = {url_key(url, cfg.get("host", "")) for url in pages}
    for url, windows in pages.items():
        columns = joined(url, cfg, sources)
        tags = {"segment": segment_of(cfg, url), **columns, **{f"test.{test['name']}": group_of(test, url, columns) for test in tests}}
        table.append((url, windows, tags))
    for source in sources:
        matched = len(keys & source["rows"].keys())
        notes.append(f"{source['name']}: {matched} of its {len(source['rows'])} pages are in this Search Console data; {len(keys) - matched} of {len(keys)} Search Console pages have no row in it")
    if merged:
        notes.append(f"{merged} other addresses of the same pages, such as http or a #fragment, are added to the page they belong to")

    def out(front, now, prev, tags):
        now, prev = figures(now, days["now"]), figures(prev, days.get("prev", 0))
        return {**front, **now, **{f"{name}_prev": prev[name] for name in prev}, "days_with_data": days["now"], "days_with_data_prev": days.get("prev", 0), **tags}

    if not by:
        rows = [out({"url": url, "url_key": url_key(url, cfg.get("host", ""))}, windows["now"], windows["prev"], tags) for url, windows, tags in table]
        return sorted(rows, key=lambda row: (-row["clicks"], -row["impressions"], row["url"])), notes, sql
    names = list(table[0][2]) if table else []
    if by not in names:
        raise ValueError(f"no column {by!r} to group by (columns: {', '.join(names)})")
    label, order = bands([tags[by] for _url, _windows, tags in table])
    groups = {}
    for _url, windows, tags in table:
        groups.setdefault(label(tags[by]), []).append(windows)
    rows = [out({by: value, "pages": len(members)}, total(member["now"] for member in members), total(member["prev"] for member in members), {}) for value, members in groups.items()]
    if order:
        notes.append(f"{by} is a number, so its pages are in four bands with about the same number of pages")
    return sorted(rows, key=lambda row: (order.get(row[by], 9), -row["clicks"], str(row[by]))), notes, sql


def bands(values):
    """A function from a value to its label. A column of numbers with more than 10 values gets four bands, and order puts them in a row."""
    none, filled = "(no value)", [value for value in values if value != ""]
    try:
        numbers = sorted(float(value) for value in filled)
        numeric = len(set(numbers)) > 10 and all(math.isfinite(number) for number in numbers)
    except ValueError:
        numeric = False
    if not numeric:
        return (lambda value: value if value != "" else none), {}
    cuts = [numbers[len(numbers) * quarter // 4] for quarter in (1, 2, 3)]
    first, second, third = (f"{cut:.15g}" for cut in cuts)
    labels = [f"under {first}", f"{first} to under {second}", f"{second} to under {third}", f"{third} or more"]
    return (lambda value: none if value == "" else labels[sum(float(value) >= cut for cut in cuts)]), {name: index for index, name in enumerate(labels)}


def gaps(test, control):
    """The group's change against the control's change, for each metric. Each side is one vector: the fields before, then the same ones
    after. Clicks, impressions and CTR are log ratios, so a doubling and a halving are the same size. Position and AI share are differences."""
    def side(values):
        clicks, impressions, position_sum, position_impressions, ai, ai_of, *more = values
        ratio = lambda part, whole: part / whole if whole else None
        return clicks, impressions, ratio(clicks, impressions), ratio(position_sum, position_impressions), ratio(100 * ai, ai_of), *more
    half = len(test) // 2
    sides, out = [side(vector[start:start + half]) for vector in (test, control) for start in (0, half)], []
    for index, name in enumerate(METRICS + OUTCOMES[:half - FIELDS]):
        before, after, control_before, control_after = (values[index] for values in sides)
        if name in ("position", "ai_impression_share"):
            out.append(None if None in (before, after, control_before, control_after) else (after - before) - (control_after - control_before))
        else:
            out.append(math.log(after / before) - math.log(control_after / control_before) if all((before, after, control_before, control_after)) else None)
    return out


def compare(test, control, n=1000, seed=23, paired=False):
    """[(gap, low, high, p)] for each metric. test and control are lists of page vectors. With paired, the pages at the same place in both
    are a pair and one of them was picked at random, so a page with no data has zeros and keeps its place."""
    width = len((test or control or [[0] * 2 * FIELDS])[0])
    observed, rng = gaps(total(test, width), total(control, width)), random.Random(seed)
    if min(sum(map(any, side)) if paired else len(side) for side in (test, control)) < LEAST_PAGES:
        return [(gap, None, None, None) for gap in observed]
    pairs = [pair for pair in zip(test, control) if any(map(any, pair))]
    pool, everything, small = test + control, total(test + control, width), min(len(test), len(control))
    hits, tried, resampled = [0] * len(observed), [0] * len(observed), [[] for _ in observed]
    for _ in range(n):
        part = total([pair[rng.random() < .5] for pair in pairs] if paired else rng.sample(pool, small))
        split = gaps(part, [whole - one for whole, one in zip(everything, part)])       # the sign does not matter: the test is two-sided
        drawn = zip(*rng.choices(pairs, k=len(pairs))) if paired else (rng.choices(side, k=len(side)) for side in (test, control))
        again = gaps(*(total(side) for side in drawn))
        for index, gap in enumerate(observed):
            if gap is not None and split[index] is not None:
                tried[index] += 1
                hits[index] += abs(split[index]) >= abs(gap) - 1e-12
            if again[index] is not None:
                resampled[index].append(again[index])
    out = []
    for index, gap in enumerate(observed):
        enough, ordered = min(tried[index], len(resampled[index])) >= .9 * n, sorted(resampled[index])
        out.append((gap, ordered[int(.025 * len(ordered))], ordered[int(.975 * len(ordered))], (hits[index] + 1) / (tried[index] + 1))
                   if gap is not None and enough else (gap, None, None, None))
    return out


def outcomes(cfg, windows, excluded):
    """({url_key: {window: [conversions, revenue]}}, the columns in the file, {window: whether the file has all of it}), or None without a file."""
    path = (cfg.get("files") or {}).get("outcomes")
    if not path:
        return None
    heads, rows = lists.table(path)
    where, when = lists.column(heads, lists.ADDRESS, path, "the address"), lists.column(heads, ("date", "day"), path, "the day")
    columns = [next((name for name in names if name in heads), None) for names in (outside.EVENTS, outside.REVENUE)]
    if not any(columns):
        raise ValueError(f"{path} needs a column called conversions or revenue (it has {', '.join(heads)})")
    found, days = {}, set()
    for row in rows:
        written = re.sub(r"\D", "", row.get(when) or "")[:8]
        if not lists.is_address(row.get(where)) or len(written) != 8:
            continue
        try:
            day = dt.date(int(written[:4]), int(written[4:6]), int(written[6:]))
        except ValueError:
            raise ValueError(f"{path}: {row[when]!r} isn't a date like 2026-11-30")
        days.add(day)
        window = next((name for name, (first, last) in windows.items() if first <= day <= last), None)
        if window and str(day) not in excluded:
            cell = found.setdefault(url_key(row[where], cfg.get("host", "")), {name: [0, 0] for name in windows})[window]
            for index, column in enumerate(columns):
                cell[index] += (outside.number(row.get(column), path, column) or 0) if column else 0           # an empty cell on a day is no sale
    if not days:
        raise ValueError(f"{path} has no rows with an address and a date")
    return found, columns, {name: min(days) <= first and max(days) >= last for name, (first, last) in windows.items()}


def latest_page_day(cfg, engine, search_type):
    dialect = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    found = runner_for(engine)(f"SELECT MAX({dialect.day_text()}) AS day FROM {dialect.table(URL)} WHERE site_url = {dialect.string(cfg['site_url'])} "
                                 f"AND search_type = {dialect.string(search_type)} AND data_date >= {dialect.date('2000-01-01')}", cfg)[0][0]["day"]
    if not found:
        raise ValueError(f"no page data for {cfg['site_url']} and search type {search_type}")
    return str(found)[:10]


def page_test(cfg, engine, name, end, search_type, excluded):
    """(rows, notes, pages, label, sql, windows) for one test, up to end or the last day with page data."""
    sources = load_page_data(cfg)
    test, alpha = test_config(cfg, name, sources), cfg.get("stats", {}).get("alpha", .05)
    start = dt.date.fromisoformat(test["start"])
    last = dt.date.fromisoformat(min(day for day in (end, test["end"], None if end else latest_page_day(cfg, engine, search_type)) if day))
    length = (last - start).days + 1
    if length < 7:
        raise ValueError(f"test {name}: {max(length, 0)} days from {start} to {last}, and it needs a full week or more")
    length -= length % 7                                    # full weeks, so each side has the same weekdays
    ago = lambda days: start - dt.timedelta(days=days)
    windows = {"after": (start, start + dt.timedelta(days=length - 1)), "before": (ago(length), ago(1)), "earlier": (ago(2 * length), ago(length + 1))}
    pages, days, ai_days, complete, sql = fetch(cfg, engine, windows, search_type, excluded)
    pages, _merged = one_row_each(pages, cfg)
    for window in ("before", "after"):
        if not days.get(window):
            raise ValueError(f"test {name}: no data for {windows[window][0]}..{windows[window][1]}")
    notes, members, listing = [source_note(complete, engine, search_type)], {group: [] for group in test["groups"]}, []
    at = {}                                                 # {url_key: (its group, its place in the group)}
    for url, by_window in sorted(pages.items()):
        group = group_of(test, url, joined(url, cfg, sources))
        if group and (by_window["before"][1] or by_window["after"][1]):
            at[url_key(url, cfg.get("host", ""))] = group, len(members[group])
            members[group].append(by_window)
            listing.append({"url": url, "url_key": url_key(url, cfg.get("host", "")), "test": name, "group": group,
                            **{f"{key}_{window}": value for window in ("before", "after") for key, value in figures(by_window[window], days[window]).items()}})
    empty = [group for group, found in members.items() if not found]
    if empty:
        raise ValueError(f"test {name}: no page with impressions in group {', '.join(empty)}. Check its rule in the config against your URLs, or against the values in the column if it uses one")
    for window in ("before", "after"):
        if days[window] < length:
            notes.append(f"the {window} period has data on {days[window]} of {length} days; both groups lose the same days")
        errors = ai_error_days(windows[window], excluded, search_type)
        if errors and ai_days:
            notes.append(f"AI impressions are too low on {', '.join(errors)} (Google logging error); --exclude {','.join(errors)} leaves the days out")
    ai_ok = all(ai_days.get(window, 0) == days[window] for window in ("before", "after"))
    if not ai_ok:
        notes.append("AI share not measured: it needs basic_ai_pull.py for every day of both periods")
    earlier_ok = days.get("earlier", 0) == length
    if not earlier_ok:
        notes.append(f"not checked if the groups were already moving apart: {windows['earlier'][0]}..{windows['earlier'][1]} has data on {days.get('earlier', 0)} of {length} days")
    sold = outcomes(cfg, windows, excluded)
    metrics = METRICS
    if sold:
        found, columns, whole = sold
        if whole["before"] and whole["after"]:
            metrics += OUTCOMES
            for one in listing:
                for window in ("before", "after"):
                    cell = found.get(one["url_key"], {}).get(window, [0, 0])
                    one.update({f"{name}_{window}": round(value, 2) for name, value, column in zip(OUTCOMES, cell, columns) if column})
            keys, matched = {id(page): url_key(url, cfg.get("host", "")) for url, page in pages.items()}, 0
            for group in members:
                matched += sum(keys[id(page)] in found for page in members[group])
                members[group] = [{window: values + found.get(keys[id(page)], {}).get(window, [0, 0]) for window, values in page.items()} for page in members[group]]
            notes.append(f"conversions and revenue are from your file, which has rows for {matched} of the {len(listing)} pages in the test. If it isn't only for Google's free results, sales from everywhere else are in it")
        else:
            notes.append(f"CHECK: conversions aren't compared, because the file with them doesn't go from {windows['before'][0]} to {windows['after'][1]}")
    vectors = lambda group, first, second: [page[first] + page[second] for page in members[group] if page[first][1] or page[second][1]]
    treated, results = [group for group in members if group != test["control"]], {}

    def against(group, first, second):
        if not test["pairs"]:
            return compare(vectors(group, first, second), vectors(test["control"], first, second))
        nothing = [0] * 2 * len(next(iter(members[group]))[first])
        page = lambda key: members[at[key][0]][at[key][1]] if key in at else None
        side = lambda place: [found[first] + found[second] if (found := page(pair[place])) else nothing for pair in test["pairs"]]
        return compare(side(0), side(1), paired=True)
    for group in treated:
        results[group] = against(group, "before", "after")
        results[group, "earlier"] = against(group, "earlier", "before") if earlier_ok else [(None,) * 4] * len(metrics)
    adjusted = {}
    for index in range(len(metrics)):                      # several groups against one control: more chances to be wrong
        tested = [group for group in treated if results[group][index][3] is not None]
        adjusted.update({(group, index): p for group, p in zip(tested, stats.holm([results[group][index][3] for group in tested]))})
    size = lambda metric, gap: None if gap is None else round(gap, 2) + 0.0 if metric in ("position", "ai_impression_share") else round(100 * (math.exp(gap) - 1), 1) + 0.0
    rows, moving = [], []
    for group in [test["control"], *treated]:
        sums = {window: total(page[window] for page in members[group]) for window in ("before", "after")}
        before, after = ({**figures(values[:FIELDS], days[window]), **{name: round(value / days[window], 2) for name, value in zip(OUTCOMES, values[FIELDS:])}} for window, values in sums.items())
        for index, metric in enumerate(metrics):
            if metric in OUTCOMES and not sold[1][OUTCOMES.index(metric)]:
                continue
            column = {"clicks": "clicks_per_day", "impressions": "impressions_per_day", "ai_impression_share": "ai_impression_share_pct"}.get(metric, metric)
            if metric == "ai_impression_share" and not ai_ok:
                continue
            gap, low, high, p = results[group][index] if group in results else (None,) * 4
            earlier_gap, _low, _high, earlier_p = results[group, "earlier"][index] if group in results else (None,) * 4
            p = adjusted.get((group, index))
            if metric == "ai_impression_share" and ai_days.get("earlier", 0) < length or metric in OUTCOMES and not sold[2]["earlier"]:
                earlier_gap = earlier_p = None
            if earlier_p is not None and earlier_p < alpha:
                moving.append(f"{group} {metric}")
            rows.append({"group": group, "role": "control" if group == test["control"] else "test", "pages": len(members[group]), "metric": metric,
                         "before": before[column], "after": after[column], "against_control": size(metric, gap),
                         "unit": "" if group == test["control"] else {"position": "places", "ai_impression_share": "points"}.get(metric, "%"),
                         "interval_95": "" if low is None else f"{size(metric, low)}..{size(metric, high)}", "p": None if p is None else round(p, 4),
                         "beyond_chance": "" if p is None else p < alpha and low * high > 0,
                         "earlier_gap": size(metric, earlier_gap), "earlier_p": None if earlier_p is None else round(earlier_p, 4)})
    if moving:
        notes.insert(0, f"CHECK: before the start the groups were already moving apart on {', '.join(moving)}, so a gap after the start is not clearly from the test")
    small = [f"{group} ({len(found)})" for group, found in members.items() if len(found) < LEAST_PAGES]
    if small:
        notes.insert(0, f"no p-value for a group with fewer than {LEAST_PAGES} pages: {', '.join(small)}")
    for group, found in members.items():
        new = sum(not page["before"][1] for page in found)
        if new:
            notes.append(f"{group}: {new} of {len(found)} pages had no impressions before the start, so part of its change can be new pages")
        top = max(page["before"][0] + page["after"][0] for page in found)
        clicks = sum(page["before"][0] + page["after"][0] for page in found)
        if clicks and top / clicks > .3:
            notes.append(f"{group}: one page has {100 * top / clicks:.0f}% of the clicks, so that page decides most of the result")
    if test["pairs"]:
        halves = sum((one in at) != (two in at) for one, two in test["pairs"])
        notes.append(f"the pages are in {len(test['pairs'])} pairs, so each page is compared with the one it was paired with" + (f". In {halves} of them only one page has impressions" if halves else ""))
    elif test["unused"]:
        notes.insert(0, f"CHECK: the pairs in the config aren't used, because {test['unused']}. A real effect can be harder to see without them")
    elif test["kind"]:
        notes.append("this test has no pairs in the config, because the toolkit didn't save them before v1.4.7. The pages are compared as two groups, and a real effect can be harder to see that way")
    notes += ["against_control is the group's change next to the control's change over the same days; for position a minus is better",
              f"p is how often {'swapping the pages of a pair at random' if test['pairs'] else 'a random split of the same pages'} gives a gap this big; beyond_chance needs p below {alpha} and an interval that does not include zero; it is about these pages and not proof of what caused the gap, most of all when the groups are different kinds of page"]
    if len(treated) > 1:
        notes.append(f"p is adjusted for {len(treated)} groups against one control (Holm)")
    label = f"test {name}; search type {search_type}; after {windows['after'][0]}..{windows['after'][1]}, before {windows['before'][0]}..{windows['before'][1]}; control {test['control']}"
    return rows, notes, listing, label, sql, windows
