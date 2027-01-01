"""The page table and page tests. The URL is the join between Search Console and any other data about your pages.

  python3 -m toolkit.run pages --start D1 --end D2                 one row for each page, with every joined column
  python3 -m toolkit.run pages --start D1 --end D2 --by COLUMN     the same figures grouped by any of those columns
  python3 -m toolkit.run test                                      the tests in the config
  python3 -m toolkit.run test NAME [--end D]                       groups of pages before and after the test's start

Google, a crawler and a CMS write the same address in different ways, so every join uses url_key and never the raw URL.
"page_data" in the config lists CSV files with a URL column. Their columns become NAME.COLUMN. "tests" puts pages into
groups by a pattern, by a list or by one of those columns, and the group becomes the column test.NAME.

How a test is measured: each group's change from before to after, against the control group's change over the same days.
The unit is the page. A day without data in one period is left out of both, so both keep the same weekdays. The p-value is how often a random split of the same pages gives a gap at least as big for its spread, and the
interval is every effect that the same splits don't rule out at 5%. A test with "pairs", as `test new` makes them, swaps the two pages of a pair
instead, because that's how its pages were picked. The same comparison one period earlier shows if the groups were already moving
apart before the start."""
import csv
import itertools
import datetime as dt
import math
import os
import random
import re
import shlex
import sqlite3

from . import lists, outside, stats
from .config import ROOT
from .dialect import Dialect
from .fetch import check_date, run_sqlite, runner_for
from .lists import segment_of, url_key
from .mcp_server import VERSION
from .reports import AI, URL, ai_error_days, pct, place_note, placed, positions

METRICS = ("clicks", "impressions", "ctr", "position", "ai_impression_share")
SEED, DRAWS, MORE_DRAWS = 23, 1000, 10000        # more when the first draws come close to the limit
EXACT_PAIRS = 12         # up to this many pairs every way to swap them is counted
ENOUGH = .8              # of the days in a period: with fewer there's no verdict
RESERVED = ("new", "close")                    # words after `test`, so a test can't have them as its name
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
            twice = [wanted for wanted in dict.fromkeys([column, *columns]) if header.count(wanted) > 1]
            if twice:
                raise ValueError(f"page_data {name}: {path} has more than one column called {', '.join(twice)}, so it isn't clear which one to use. Rename or delete the ones you don't need")
            rows, clash, left = {}, set(), 0
            for row in reader:
                if not (row[column] or "").strip():
                    left += any((row[wanted] or "").strip() for wanted in columns)
                    continue
                key, values = url_key(row[column], cfg.get("host", "")), {wanted: (row[wanted] or "").strip() for wanted in columns}
                if rows.setdefault(key, values) != values:
                    clash.add(key)
        if clash:
            raise ValueError(f"page_data {name}: {len(clash)} pages have more than one row with different values, so the join is not clear: {some(clash)}")
        sources.append({"name": name, "columns": columns, "rows": rows, "left": left})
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


def fetch(cfg, engine, windows, search_type, excluded, full=True, said=None):
    """({url: {window: [the six FIELDS]}}, {window: days}, {window: how many of those have AI figures}, complete, sql). windows is {name: (start, end)}.

    The API gives no row for a query that Google does not name, so page clicks from an API pull are too low. The AI
    table has Google's full figure for each page. When it covers the same days, clicks and impressions come from it, unless full is False."""
    def query(table, columns, dialect, extra=""):
        period = "CASE " + " ".join(f"WHEN data_date BETWEEN {dialect.date(str(a))} AND {dialect.date(str(b))} THEN '{name}'" for name, (a, b) in windows.items()) + " END"
        where = (f"site_url = {dialect.string(cfg['site_url'])} AND search_type = {dialect.string(search_type)}{extra} AND ("
                 + " OR ".join(f"data_date BETWEEN {dialect.date(str(a))} AND {dialect.date(str(b))}" for a, b in windows.values()) + ")"
                 + (f" AND data_date NOT IN ({', '.join(dialect.date(day) for day in excluded)})" if excluded else ""))
        source = f"FROM {dialect.table(table)} WHERE {where}"
        return f"SELECT {columns}, {period} AS period {source} GROUP BY 1, period", f"SELECT DISTINCT {period} AS period, {dialect.day_text()} AS day {source}"

    def days_in(rows):
        found = {}
        for row in rows:
            found.setdefault(row["period"], set()).add(str(row["day"])[:10])
        return found

    sql, days_sql = query(URL, "url, SUM(clicks) AS clicks, SUM(impressions) AS impressions, " + positions("sum_position"), Dialect(engine, cfg.get("project"), cfg.get("dataset")))
    runner = runner_for(engine)
    rows, dates = runner(sql, cfg)[0], days_in(runner(days_sql, cfg)[0])
    if said is not None:                                   # a list that gets a note when some impressions have no position
        said += place_note(rows)
    ai_sql, ai_days_sql = query(AI, "value AS url, SUM(all_clicks) AS clicks, SUM(all_impressions) AS impressions, SUM(ai_impressions) AS ai", Dialect("sqlite"),
                                " AND dimension = 'page' AND all_impressions IS NOT NULL")
    try:
        ai_rows, ai_dates = run_sqlite(ai_sql, cfg)[0], days_in(run_sqlite(ai_days_sql, cfg)[0])
    except (sqlite3.OperationalError, SystemExit):         # no AI pull, or no local database at all
        ai_rows, ai_dates = [], {}
    # The same number of days isn't enough: each table can miss another one.
    complete = full and engine == "sqlite" and bool(dates) and all(ai_dates.get(name) == dates.get(name) for name in windows)
    days, ai_days = {name: len(found) for name, found in dates.items()}, {name: len(found & dates.get(name, set())) for name, found in ai_dates.items()}
    pages, blank = {}, lambda: {name: [0, 0, 0.0, 0, 0, 0] for name in windows}
    for row in rows:
        if not row["url"]:                 # Google names no page for some Discover rows
            continue
        values = pages.setdefault(row["url"], blank())[row["period"]]
        if row["position_sum"] is not None:
            values[2], values[3] = row["position_sum"], placed(row)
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
    pages, days, ai_days, complete, sql = fetch(cfg, engine, {"now": current, "prev": previous}, search_type, excluded, said=(placed_only := []))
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
    notes += [source_note(complete, engine, search_type), *placed_only]
    keys = {url_key(url, cfg.get("host", "")) for url in pages}
    for url, windows in pages.items():
        columns = joined(url, cfg, sources)
        tags = {"segment": segment_of(cfg, url), **columns, **{f"test.{test['name']}": group_of(test, url, columns) for test in tests}}
        table.append((url, windows, tags))
    for source in sources:
        matched = len(keys & source["rows"].keys())
        if source["left"]:
            notes.append(f"CHECK: {source['name']}: {source['left']} row{' has' if source['left'] == 1 else 's have'} no address, so {'it is' if source['left'] == 1 else 'they are'} on no page")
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
            whole = (before, after, control_before, control_after)                # refunds can take revenue to zero or below, and that has no percentage
            out.append(math.log(after / before) - math.log(control_after / control_before) if all(value and value > 0 for value in whole) else None)
    return out


SAME = 1e-9                               # two gaps closer than this are the same, and the rest is rounding
CARRIERS = (0, 1, 0, 3, 5, 6, 7)          # for each metric, the field that an effect on it goes through


PARTS = ((0, None), (1, None), (0, 1), (2, 3), (4, 5), (6, None), (7, None))          # for each metric, the field and what it's divided by


def products(metrics, half):
    """The pairs of fields whose products `spread` needs, as {pair: its place}. A page's fields are before and then after the start."""
    out = {}
    for index in metrics:
        fields = [field + move for field in PARTS[index] if field is not None for move in (0, half)]
        out.update({pair: 0 for pair in itertools.combinations_with_replacement(sorted(fields), 2)})
    return {pair: place for place, pair in enumerate(out)}


def spread(index, side, whole, group, half, add):
    """How much the pages of one side differ from each other in a metric, as numbers for `variance`. The change of a group is close to a sum with
    one term for each page, and the variance is the sum of their squares. side is the totals of the fields, whole and group give the total of the
    product of two fields over all pages of the side and over the changed ones."""
    field, base = PARTS[index]
    after = field + half
    if add:
        times, last, first = 100 if index == 4 else 1, base + half, base
        value, value_before = side[after] / side[last], side[field] / side[first]
        weights = {after: times / side[last], last: -times * value / side[last], field: -times / side[first], first: times * value_before / side[first]}
        share, scale = side[2 * half + base] / side[last], 1 / side[last]
        moved = sum(weight * group(one, last) for one, weight in weights.items()) - share * sum(weight * whole(one, last) for one, weight in weights.items())
        return square(weights, whole), -2 * scale * moved, scale * scale * (group(last, last) * (1 - 2 * share) + share * share * whole(last, last))
    weights = {field: -1 / side[field], **({} if base is None else {base: 1 / side[base], base + half: -1 / side[base + half]})}
    top = side[after]
    return (whole(after, after) / top ** 2, group(after, after) / top ** 2, sum(weight * whole(one, after) for one, weight in weights.items()) / top,
            sum(weight * group(one, after) for one, weight in weights.items()) / top, square(weights, whole))


def square(weights, whole):
    return sum(one * other * whole(field, second) for field, one in weights.items() for second, other in weights.items())


def variance(numbers, effect, times, left):
    """The variance of one side when an effect is taken off the changed pages. left is what's left of the side's figure then, as a part."""
    if len(numbers) == 3:
        return numbers[0] + effect * numbers[1] + effect * effect * numbers[2]
    whole, group, line, group_line, rest = numbers
    return (whole + (times * times - 1) * group) / left ** 2 + 2 * (line + (times - 1) * group_line) / left + rest


def surprise(gap, spreads, effect=0, times=1, left=(1, 1)):
    """How far a gap is from zero for how much the pages differ. The gap is divided by its spread, as in Welch's t-test. A spread from a few pages, or
    from a few that carry most of the total, is uncertain itself. So the result is turned into the normal value that's as rare (Wallace, 1959)."""
    if abs(gap) < SAME:
        return 0
    one, other = (variance(numbers, effect, times, part) for (numbers, _free), part in zip(spreads, left))
    if one + other < 1e-14:
        return math.inf
    free = (one + other) ** 2 / (one * one / spreads[0][1] + other * other / spreads[1][1])
    return math.sqrt(free * math.log1p(gap * gap / (one + other) / free)) * (8 * free + 1) / (8 * free + 3)


def ruled_out(splits, gap, effect, add, few, own=None):
    """True when a change of this size doesn't fit: with it taken off the group's pages, few or fewer of the splits give a gap as big as
    the one that's left. A split is (its gap, the part of each side's figures after the start that comes from the group's pages, and for groups
    without pairs the spread of each side). own has the spreads of the real groups, and then `surprise` says how big a gap is."""
    left, times, hits = abs(gap - effect), 1 if add else math.exp(-effect), 0
    real = left - SAME if own is None else surprise(left, own) * (1 - SAME)
    for split, one, other, *spreads in splits:
        top = bottom = 1
        if add:
            split -= effect * (one - other)
        else:
            top, bottom = 1 - one + one * times, 1 - other + other * times
            split = split + math.log(top / bottom) if top > 0 and bottom > 0 else math.inf          # after refunds there may be no percentage, so it can't rule anything out
        hits += (abs(split) if own is None or split == math.inf else surprise(split, spreads, effect, times, (top, bottom))) >= real
        if hits > few:
            return False
    return True


def matches(splits, gap, own):
    """How many of the splits give a gap as big as the real one."""
    if own is None:
        return sum(abs(split[0]) >= abs(gap) - SAME for split in splits)
    real = surprise(gap, own) * (1 - SAME)
    return sum(surprise(split[0], split[3:]) >= real for split in splits)


def edge(splits, gap, way, add, few, near=None, own=None):
    """The last effect on one side (way is -1 or 1) that isn't ruled out. It's infinite when the pages can't rule out any on that side, such
    as a bigger fall when most of the pages have no clicks left."""
    out = lambda effect: ruled_out(splits, gap, effect, add, few, own)
    inside, step = gap if near is None else near, .01
    while near is not None and out(inside):                            # near is from fewer splits, so it can be on either side of the edge
        inside, step = inside - way * step, 2 * step
        if way * (inside - gap) <= 0:
            inside, near = gap, None
    step = .01
    while True:
        beyond = inside + way * step
        if inside * beyond < 0:
            beyond = 0                                                 # always look at no change at all, because that's what p is about
        if out(beyond):
            break
        inside, step = beyond, 2 * step
        if abs(inside) > (1000 if add else 7):                         # 7 is a thousand times as much, and nobody can use a limit past that
            return way * math.inf
    while abs(beyond - inside) > 1e-6:
        middle = (inside + beyond) / 2
        inside, beyond = (inside, middle) if out(middle) else (middle, beyond)
    return inside


def compare(test, control, n=DRAWS, seed=SEED, paired=False, alpha=.05, groups=1):
    """[(gap, low, high, p)] for each metric. test and control are lists of page vectors. With paired, the pages at the same place in both
    are a pair and one of them was picked at random, so a page with no data has zeros and keeps its place. With few pairs p comes from
    every way to swap them. Otherwise it comes from n random draws, and from more of them when one is close to alpha.
    Without pairs `surprise` says how big a gap is, from how much the pages differ. Otherwise a small group whose pages go up and down a lot looks like an effect
    next to a big steady one (BUG-1359). In a pair one page can be set against the other, so that isn't needed there.
    With several groups p is multiplied by up to that number afterwards, so close starts lower.
    low and high are the smallest and the biggest effect that the same splits don't rule out at 5%, so the range has no zero when p is
    under 0.05. One is infinite when nothing on its side can be ruled out, and both are None when that goes for both."""
    width = len((test or control or [[0] * 2 * FIELDS])[0])
    half, observed, rng = width // 2, gaps(total(test, width), total(control, width)), random.Random(seed)
    if min(sum(map(any, side)) if paired else len(side) for side in (test, control)) < LEAST_PAGES:
        return [(gap, None, None, None) for gap in observed]
    # Each page also carries what the group has after the start, so a split says how much of each side is the group's.
    test, control = [[*page, *page[half:]] for page in test], [[*page, *[0] * half] for page in control]
    pairs = [pair for pair in zip(test, control) if any(map(any, pair))]
    measured = [index for index, gap in enumerate(observed) if gap is not None]
    adds = [name in ("position", "ai_impression_share") for name in METRICS + OUTCOMES]
    places, size = {} if paired else products(measured, half), width + half
    if places:                                             # the products of the fields, and then the same ones for the group's pages only
        for page, mine in [*((page, 1) for page in test), *((page, 0) for page in control)]:
            found = [page[one] * page[other] for one, other in places]
            page += found + [value * mine for value in found]
    pool, everything, small = test + control, total(test + control, size + 2 * len(places)), min(len(test), len(control))
    splits = [[] for _ in observed]

    def spreads(index, side, pages):
        product = lambda start: lambda one, other: side[start + places[min(one, other), max(one, other)]]
        numbers, by = spread(index, side, product(size), product(size + len(places)), half, adds[index]), PARTS[index][1 if adds[index] else 0]
        worth = side[by] ** 2 / product(size)(by, by)              # as many pages of one size would say as much: 1 / the sum of the squared shares
        return tuple(number * pages / (pages - 1) for number in numbers), max(.5, worth - 1)

    def count(part):
        rest = [whole - one for whole, one in zip(everything, part)]
        found = gaps(part[:width], rest[:width])           # the sign does not matter: the test is two-sided
        for index in measured:
            if found[index] is not None:
                field, both = CARRIERS[index], ((part, small), (rest, len(pool) - small))
                splits[index].append((found[index], *(round(side[width + field] / side[half + field], 12) for side in (part, rest)),
                                      *(() if paired else (spreads(index, *side) for side in both))))

    exact = paired and len(pairs) <= EXACT_PAIRS
    own = [None] * len(observed)
    if not paired:                                         # the real groups are a split too, and taking an effect off all pages of one doesn't change its spread
        count(total(test if len(test) == small else control, size + 2 * len(places)))
        own, splits = [found[0][3:] if found else None for found in splits], [[] for _ in observed]
    reached = lambda index: matches(splits[index], observed[index], own[index])
    if exact:                                              # the first pair stays as it is, because swapping all of them only turns the sign
        draws = 2 ** (len(pairs) - 1)
        for swaps in itertools.product((0, 1), repeat=len(pairs) - 1):
            count(total([pair[swap] for pair, swap in zip(pairs, (0, *swaps))]))
        chance = lambda index: reached(index) / len(splits[index])
    else:
        draws, chance = 0, lambda index: (reached(index) + 1) / (len(splits[index]) + 1)
        for more in (n, max(n, MORE_DRAWS) - n):
            for _ in range(more):
                count(total([pair[rng.random() < .5] for pair in pairs] if paired else rng.sample(pool, small)))
            draws += more
            if not any(splits[index] and alpha / 4 / groups < chance(index) < 2 * alpha for index in range(len(observed))):
                break
    out = []
    for index, gap in enumerate(observed):
        some = splits[index]
        if gap is None or len(some) < .9 * draws:
            out.append((gap, None, None, None))
            continue
        add, ends = adds[index], []
        most = lambda size: math.ceil(.05 * size) - 1 if exact else math.ceil(.05 * (size + 1)) - 2          # the most splits that still give p under 0.05
        for way in (-1, 1):
            end = edge(some[:n], gap, way, add, most(len(some[:n])), own=own[index]) if len(some) > n and not exact else None
            ends.append(edge(some, gap, way, add, most(len(some)), end if end is not None and math.isfinite(end) else None, own[index]))
        p = chance(index)
        if all(map(math.isinf, ends)):
            ends = [None, None]
        elif p >= .05:                                      # with a handful of orders p can jump, and no change isn't ruled out here
            ends = [min(ends[0], 0), max(ends[1], 0)]
        out.append((gap, *ends, p))
    return out


def shown_p(p, alpha):
    """A p with four decimals, or with more when four would say something else about the limit than the verdict does."""
    digits = 4
    while p is not None and digits < 12 and (round(p, digits) < alpha, round(p, digits) == alpha) != (p < alpha, p == alpha):
        digits += 1
    return None if p is None else round(p, digits)


class Unusable(ValueError):
    """Rows of the file with conversions that can't be used. What was sold isn't known then, and the figures from search still are. columns are the ones the file has."""
    def __init__(self, text, columns):
        super().__init__(text)
        self.columns = columns


def amounts_of(sums, columns):
    """12 conversions and 340.5 revenue, for the columns that the file has."""
    return " and ".join(f"{round(value, 2):,g} {name}" for name, column, value in zip(OUTCOMES, columns, sums) if column)


SURPLUS = re.compile(r"\d+([.,]\d+)?\s*[^\W\d_]{0,3}[^\w\s]?")


def split_amounts(rows, heads, where, when):
    """The numbers of the rows with a cell too many because an amount in them has a comma, as in 1,234 or 12,50 without quotes.
    A number past the last heading in every row can also be a column without a name. It's one when the numbers don't fit behind a comma."""
    over = {row.place: next((cell for cell in row.get(None, ()) if SURPLUS.fullmatch(cell)), None) for row in rows if row.get(when) or row.get(where)}
    fits = lambda row: re.fullmatch(r"\D*([1-9]\d{0,2},\d{3}([.,]\d+)?|\d+,\d{2})\D*", f"{row.get(heads[-1]) or ''},{over[row.place]}")
    if over and all(over.values()) and not all(fits(row) for row in rows if row.place in over):
        return set()
    return {place for place, cell in over.items() if cell}


def outcomes(cfg, periods=()):
    """(the columns for conversions and revenue, [(day, url_key, conversions, revenue)], what to say about the file) from the file in the config, or None without one.
    A row that's left out looks like a day without a sale. So each one is checked before anything is added up, and a row with an amount and no day or address that can be read
    stops here, unless its day is in none of the periods that are compared. The rows that are used and the ones that aren't add up to the file."""
    path = (cfg.get("files") or {}).get("outcomes")
    if not path:
        return None
    heads, rows = lists.table(path)
    where, when = lists.column(heads, lists.ADDRESS, path, "the address"), lists.column(heads, ("date", "day"), path, "the day")
    columns = [next((name for name in names if name in heads), None) for names in (outside.EVENTS, outside.REVENUE)]
    if not any(columns):
        raise ValueError(f"{path} needs a column called conversions or revenue (it has {', '.join(heads)})")
    rows = outside.first_table(rows)
    outside.thousands_or_not(rows, columns, path)
    split = split_amounts(rows, heads, where, when)
    out, money, comma = [], None, outside.with_commas(rows, columns)              # 1.234 is 1,234 in a file that writes 0,5 for a half
    wrong, lost, nothing, stated, bare, unread, elsewhere, garbled, outlying = [], [0, 0], 0, None, [], 0, [0, 0, 0], 0, 0
    for row in rows:
        place, cells, text = row.place, [0, 0], ""
        for index, column in enumerate(columns):
            try:
                cells[index] = (outside.number(row.get(column), path, column, comma=comma) or 0) if column else 0           # an empty cell on a day is no sale
            except ValueError:
                text = f"an amount that can't be read ({row[column]!r} for {column})"
        try:
            day, why = outside.day_in(row[when], path) if row.get(when) else None, "" if row.get(when) else "no date"
        except ValueError:
            day, why = None, f"a date that can't be read ({row[when]!r})"
        if outside.total_line(row, where, when):
            stated = stated if day or text else cells                       # with a date it's the total of one day
            continue
        if not text and place in split:
            text = "more cells than there are headings, so an amount with a comma in it needs quotes, or the last column needs a heading"
        if not lists.is_address(row.get(where)):
            why = (f"{why} and " if why else "") + (f"an address that can't be read ({row[where]!r})" if row.get(where) else "no address")
        why = " and ".join(filter(None, (why, text)))
        if why and not any(cells) and not text or text and not any(cells) and not row.get(when) and not row.get(where):           # nothing was sold, or it's a line of text under the table
            nothing += 1
            garbled += bool(text)
            continue
        if why and day and periods and not any(first <= day <= last for first, last in periods):           # not in a day that's compared, so it changes nothing
            elsewhere = [elsewhere[0] + 1, *(one + cell for one, cell in zip(elsewhere[1:], cells))]
            outlying += bool(text)
            continue
        if why:
            wrong.append((place, f"row {place} has {why}"))
            unread += bool(text)
            if not row.get(when) and not row.get(where):
                bare.append((place, cells))
            lost = [one + cell for one, cell in zip(lost, cells)]
            continue
        if columns[0] and outside.currency(row.get(columns[0])):
            raise ValueError(f"{path}, row {place}: {columns[0]} is {row[columns[0]]!r}, and that's money and not a count. See whether the columns have shifted")
        if cells[0] < 0:
            raise ValueError(f"{path}, row {place}: {columns[0]} is below zero ({row[columns[0]]}). It's a count, so take cancelled ones off it or leave the row out")
        unit = outside.currency(row.get(columns[1])) if columns[1] else None
        if unit and money and unit != money:
            raise ValueError(f"{path}, row {place}: {columns[1]} is {row[columns[1]]!r} in {unit}, and the rows before it are in {money}. Change them to one currency first, because the amounts are added up")
        money = money or unit
        out.append((day, url_key(row[where], cfg.get("host", "")), *cells))
    used = [sum(record[index] for record in out) for index in (2, 3)]
    for place, cells in bare:
        rest = [one - cell for one, cell in zip(lost, cells)]
        if all(abs(one + two + three - cell) < .01 for one, two, three, cell in zip(used, rest, elsewhere[1:], cells)):           # the line with the total, without its name
            wrong, lost, stated = [one for one in wrong if one[0] != place], rest, cells
            break
    whole = [sum(parts) for parts in zip(used, lost, elsewhere[1:])]
    if wrong:
        raise Unusable(f"{path}: {len(wrong)} of its {len(out) + len(wrong) + nothing + elsewhere[0]} rows can't be used. They have {amounts_of(lost, columns)}" + (f" and {unread} amount{'' if unread == 1 else 's'} that can't be read" if unread else f", and the whole file has {amounts_of(whole, columns)}") + ": "
                       + "; ".join(text for _place, text in wrong[:3]) + (f"; and {len(wrong) - 3} more" if len(wrong) > 3 else "") + ". Write each date as 2026-11-30 and each address as it is on your site, or take out a row that belongs to no page", columns)
    if not out:
        raise ValueError(f"{path} has no rows with an address and a date")
    told = [f"all {len(out):,} rows of your file with a date and an address are used, with {amounts_of(used, columns)} over all its days and pages" + (f". Another {nothing} {'has' if nothing == 1 else 'have'} no date or no address and no amount{' that can be read' if garbled else ''}" if nothing else "")]
    if elsewhere[0]:
        unreadable = f" and {outlying} amount{'' if outlying == 1 else 's'} that can't be read" if outlying else ""
        told.append(f"{elsewhere[0]} row{'' if elsewhere[0] == 1 else 's'} can't be used, with {amounts_of(elsewhere[1:], columns)}{unreadable}. {'Its day is' if elsewhere[0] == 1 else 'Their days are'} outside the dates of the test, so nothing in it changes")
    if stated and any(abs(one - other) > max(.01, .001 * abs(one)) for one, other, column in zip(stated, whole, columns) if column):
        told.append(f"CHECK: the line with the total in your file says {amounts_of(stated, columns)} and its rows add up to {amounts_of(whole, columns)}, so see whether the file has every row")
    return columns, out, told


def sales(records, windows, excluded):
    """{url_key: {window: [conversions, revenue]}} without the days in excluded."""
    found = {}
    for day, key, *cells in records:
        window = next((name for name, (first, last) in windows.items() if first <= day <= last), None)
        if window and str(day) not in excluded:
            cell = found.setdefault(key, {name: [0, 0] for name in windows})[window]
            cell[0] += cells[0]; cell[1] += cells[1]
    return found


def latest_page_day(cfg, engine, search_type):
    dialect = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    found = runner_for(engine)(f"SELECT MAX({dialect.day_text()}) AS day FROM {dialect.table(URL)} WHERE site_url = {dialect.string(cfg['site_url'])} "
                                 f"AND search_type = {dialect.string(search_type)} AND data_date >= {dialect.date('2000-01-01')}", cfg)[0][0]["day"]
    if not found:
        raise ValueError(f"no page data for {cfg['site_url']} and search type {search_type}")
    return str(found)[:10]


def page_days(cfg, engine, first, last, search_type, excluded):
    """The days with page data, as text and without the ones in excluded."""
    dialect = Dialect(engine, cfg.get("project"), cfg.get("dataset"))
    rows = runner_for(engine)(f"SELECT DISTINCT {dialect.day_text()} AS day FROM {dialect.table(URL)} WHERE site_url = {dialect.string(cfg['site_url'])} "
                              f"AND search_type = {dialect.string(search_type)} AND data_date BETWEEN {dialect.date(str(first))} AND {dialect.date(str(last))}", cfg)[0]
    return {str(row["day"])[:10] for row in rows} - set(map(str, excluded))


def matched_days(one, other, length, have):
    """(how many days are in both periods, [(day, day)] that are left out). The periods have full weeks, so the days at the same place are
    the same weekday. When one of them has no data the other goes too, or a Monday would be in one period and not in the other."""
    places = [(str(one + dt.timedelta(days=n)), str(other + dt.timedelta(days=n))) for n in range(length)]
    gone = [pair for pair in places if not have.issuperset(pair)]
    return length - len(gone), gone


def raw_test(cfg, name):
    return next((test for test in cfg.get("tests", []) if test.get("name") == name), {})


def plan_of(test):
    """(weeks, the last day of the plan, the metric to read first) as they are in the config. A test you wrote yourself can do without."""
    weeks, metric = test.get("weeks"), test.get("main_metric")
    if weeks is not None and (isinstance(weeks, bool) or not isinstance(weeks, int) or weeks < 1):
        raise ValueError(f"test {test.get('name')}: weeks has to be a whole number from 1, and it's {weeks!r}")
    if metric is not None and metric not in METRICS + OUTCOMES:
        raise ValueError(f"test {test.get('name')}: main_metric has to be one of {', '.join(METRICS + OUTCOMES)}, and it's {metric!r}")
    return weeks, dt.date.fromisoformat(test["start"]) + dt.timedelta(days=7 * weeks - 1) if weeks else None, metric


def state_of(test, today):
    """How a test stands on a day, for the list of tests."""
    start, end, weeks = str(test.get("start") or ""), str(test.get("end") or ""), test.get("weeks")
    if start > today:
        return "planned"
    if end and end < today:
        return f"closed on {end}"
    try:
        over = str(plan_of(test)[1] or "")
    except (KeyError, TypeError, ValueError):
        over = ""
    return f"running, and its {weeks} week{'s were' if weeks != 1 else ' was'} over on {over}" if over and over < today else "running"


def one_page_each(test, pages, cfg, sources):
    """({url_key: (group, url, windows)}) for the pages of a test that are in the search data, in a fixed order."""
    out = {}
    for url, windows in sorted(pages.items()):
        group = group_of(test, url, joined(url, cfg, sources))
        if group:
            out[url_key(url, cfg.get("host", ""))] = group, url, windows
    return out


def page_test(cfg, engine, name, end, search_type, excluded, asked=False):
    """(rows, notes, pages, label, sql, windows, the plan as it was used) for one test. It ends on the last day of its plan, on end or on
    the last day with page data, whichever comes first. asked says that somebody chose the search type for this run."""
    sources = load_page_data(cfg)
    test, alpha, written = test_config(cfg, name, sources), cfg.get("stats", {}).get("alpha", .05), raw_test(cfg, name)
    weeks, planned_end, main = plan_of(written)
    picked_on, notes = str(written.get("search_type") or "").upper(), []
    if picked_on and not asked:
        search_type = picked_on
    another = bool(picked_on) and picked_on != search_type
    start, latest = dt.date.fromisoformat(test["start"]), latest_page_day(cfg, engine, search_type)
    last = dt.date.fromisoformat(min(day for day in (end or (planned_end and str(planned_end)), test["end"], latest) if day))
    length = (last - start).days + 1
    if length < 7:
        raise ValueError(f"test {name}: {max(length, 0)} days from {start} to {last}, and it needs a full week or more")
    length -= length % 7                                    # full weeks, so each side has the same weekdays
    ago = lambda days: start - dt.timedelta(days=days)
    windows = {"after": (start, start + dt.timedelta(days=length - 1)), "before": (ago(length), ago(1))}
    early = {"before": windows["before"], "earlier": (ago(2 * length), ago(length + 1))}
    have = page_days(cfg, engine, early["earlier"][0], windows["after"][1], search_type, excluded)
    for window, (first, final) in windows.items():
        if not any(str(first) <= day <= str(final) for day in have):
            raise ValueError(f"test {name}: no data for {first}..{final}")
    used, gone = matched_days(windows["before"][0], start, length, have)
    if not used:
        raise ValueError(f"test {name}: no day has data in both periods, {windows['before'][0]}..{windows['before'][1]} and {windows['after'][0]}..{windows['after'][1]}")
    left_out = sorted({*map(str, excluded), *(day for pair in gone for day in pair)})
    pages, days, ai_days, complete, sql = fetch(cfg, engine, windows, search_type, left_out, said=(placed_only := []))
    pages, _merged = one_row_each(pages, cfg)
    seen = {key: found for key, found in one_page_each(test, pages, cfg, sources).items() if found[2]["before"][1] or found[2]["after"][1]}
    empty = [group for group in test["groups"] if not any(found[0] == group for found in seen.values())]
    if empty:
        raise ValueError(f"test {name}: no page with impressions in group {', '.join(empty)}. Check its rule in the config against your URLs, or against the values in the column if it uses one")
    status = ("separate analysis" if another else "incomplete" if used < ENOUGH * length else "no plan" if not weeks else "ready" if length == 7 * weeks else "longer than planned" if length > 7 * weeks
              else "stopped early" if test["end"] and str(last) == test["end"] else "interim")
    decided = status in ("ready", "no plan")
    notes += [source_note(complete, engine, search_type), *placed_only]
    if gone:
        some = "; ".join(f"{one} and {other}" for one, other in gone[:5]) + (f" and {len(gone) - 5} more" if len(gone) > 5 else "")
        notes.append(f"{used} of {length} days are compared. A day without data in one period is left out of both, so that the weekdays stay the same: {some}")
    for window in ("before", "after"):
        errors = ai_error_days(windows[window], left_out, search_type)
        if errors and ai_days:
            notes.append(f"AI impressions are too low on {', '.join(errors)} (Google logging error); --exclude {','.join(errors)} leaves the days out")
    ai_ok = all(ai_days.get(window, 0) == days[window] for window in ("before", "after"))
    if not ai_ok:
        notes.append("AI share not measured: it needs basic_ai_pull.py for every day of both periods")

    # The groups before the start. It has its own days and the same source, and it can't change anything above.
    early_used, early_gone = matched_days(early["earlier"][0], early["before"][0], length, have)
    early_out = sorted({*map(str, excluded), *(day for pair in early_gone for day in pair)})
    earlier_ok, early_pages, early_ai = early_used >= ENOUGH * length, {}, {}
    if not earlier_ok:
        notes.append(f"not checked if the groups were already moving apart: {early['earlier'][0]}..{early['earlier'][1]} and the days after it have data on {early_used} of {length} days together")
    else:
        found, early_days, early_ai, early_complete, early_sql = fetch(cfg, engine, early, search_type, early_out, full=complete)
        sql += "\n;\n" + early_sql
        if early_complete != complete:
            earlier_ok = False
            notes.append("not checked if the groups were already moving apart: the earlier period has no full figures for each page, and two sources can't be compared")
        else:
            early_pages = {url_key(url, cfg.get("host", "")): values for url, values in one_row_each(found, cfg)[0].items()}
            if early_gone:
                notes.append(f"the check of the days before the start uses {early_used} of {length} days")

    # What was sold, for every page in the test and not only the ones that search shows.
    metrics, bought, early_bought, listed, unsold, withheld = METRICS, {}, {}, {}, None, ()
    try:
        sold = outcomes(cfg, [*windows.values(), *early.values()])
    except Unusable as error:
        sold, unsold, withheld = None, str(error), error.columns
        notes.append(f"CHECK: {' and '.join(name for name, column in zip(OUTCOMES, withheld) if column)} can't be compared. {error}. The figures from search don't use the file")
    for group, rule in ((group, rule) for group, rule in written["groups"].items() if group in test["groups"] and isinstance(rule, list)):
        for url in rule:
            if listed.setdefault(url_key(url, cfg.get("host", "")), (group, url))[0] != group:
                raise ValueError(f"test {name}: {url} is in more than one group ({listed[url_key(url, cfg.get('host', ''))][0]}, {group})")
    # A page that search doesn't show can only count for orders when every group is a list. Otherwise one group would have more of its pages than the other.
    all_listed = all(isinstance(written["groups"][group], list) for group in test["groups"])
    if sold:
        columns, records, told = sold
        notes += told
        first, final = min(record[0] for record in records), max(record[0] for record in records)
        if first <= windows["before"][0] and final >= windows["after"][1]:
            metrics += OUTCOMES
            bought = sales(records, windows, left_out)
            early_bought = sales(records, early, early_out) if first <= early["earlier"][0] else None
            matched = sum(key in bought for key in {**listed, **seen})
            notes.append(f"conversions and revenue are from your file, which has rows for {matched} of the {len({**listed, **seen})} pages in the test. If it isn't only for Google's free results, sales from everywhere else are in it")
            shown = {url_key(url, cfg.get("host", "")) for url in pages}
            others = {key: cells for key, cells in bought.items() if key not in shown}
            if others and not all_listed:
                amounts = [f"{round(sum(sum(cell[index] for cell in cells.values()) for cells in others.values()), 2):,g} {word}" for index, word in enumerate(OUTCOMES) if columns[index]]
                notes.append(f"{len(others)} page{'' if len(others) == 1 else 's'} in your file with {' and '.join(amounts)} {'has' if len(others) == 1 else 'have'} no impressions in these dates, so {'it is' if len(others) == 1 else 'they are'} in no group. A list of URLs for every group counts them")
        else:
            unsold, withheld = f"the file with them doesn't go from {windows['before'][0]} to {windows['after'][1]}", columns
            notes.append(f"CHECK: conversions aren't compared, because {unsold}")
    unseen = sum(key not in seen for key in listed)
    if unseen:
        notes.append(f"{len(listed) - unseen} of its {len(listed)} pages have impressions in these dates" + (". The others only count for conversions and revenue" if sold and all_listed else ""))

    nothing, cells = [0] * FIELDS, lambda found, key, window: (found or {}).get(key, {}).get(window, [0, 0])
    members = {group: [key for key, found in seen.items() if found[0] == group] for group in test["groups"]}
    # All the pages for what was sold: the ones in search and the ones in the lists that are in the file.
    with_sales = lambda money: {group: members[group] + sorted(key for key, found in listed.items() if all_listed and found[0] == group and key not in seen and key in (money or {})) for group in test["groups"]}
    sellers = with_sales(bought)
    in_search = lambda key, window: seen[key][2][window] if key in seen else nothing
    before_that = lambda key, window: early_pages.get(key, {}).get(window, nothing)
    pairs = sorted(test["pairs"])                           # in one order, so the order in the config can't change a draw
    number = {key: place for place, pair in enumerate(pairs, 1) for key in pair}

    def against(group, first, second, search, money):
        """The comparison for the search figures, then the one for what was sold, which can have more pages in it."""
        def sides(who, vector):
            if pairs:
                return [[vector(pair[place]) if pair[place] in who[side] else [0] * len(vector(pair[place])) for pair in pairs] for place, side in enumerate((group, test["control"]))]
            return [[found for found in map(vector, who[side]) if any(found)] for side in (group, test["control"])]
        out = compare(*sides(members, lambda key: search(key, first) + search(key, second)), paired=bool(pairs), alpha=alpha, groups=len(test["groups"]) - 1)
        if len(metrics) > len(METRICS):
            both = sides(with_sales(money), lambda key: search(key, first) + cells(money, key, first) + search(key, second) + cells(money, key, second))
            out = [*out[:len(METRICS)], *compare(*both, paired=bool(pairs), alpha=alpha, groups=len(test["groups"]) - 1)[len(METRICS):]]
        return out

    treated, results = [group for group in members if group != test["control"]], {}
    for group in treated:
        results[group] = against(group, "before", "after", in_search, bought)
        results[group, "earlier"] = against(group, "earlier", "before", before_that, early_bought) if earlier_ok else [(None,) * 4] * len(metrics)
    adjusted = {}
    for index in range(len(metrics)):                      # several groups against one control: more chances to be wrong
        tested = [group for group in treated if results[group][index][3] is not None]
        adjusted.update({(group, index): p for group, p in zip(tested, stats.holm([results[group][index][3] for group in tested]))})
    size = lambda metric, gap: None if gap is None else "no limit" if math.isinf(gap) and (gap > 0 or metric in ("position", "ai_impression_share")) else round(gap, 2) + 0.0 if metric in ("position", "ai_impression_share") else round(100 * (math.exp(gap) - 1), 1) + 0.0
    rows, moving = [], []
    for group in [test["control"], *treated]:
        sums = {window: total((in_search(key, window) for key in members[group]), FIELDS) for window in ("before", "after")}
        money = {window: total((cells(bought, key, window) for key in sellers[group]), 2) for window in ("before", "after")}
        before, after = ({**figures(sums[window], days[window]), **{name: round(value / days[window], 2) for name, value in zip(OUTCOMES, money[window])}} for window in ("before", "after"))
        for index, metric in enumerate(metrics):
            if metric in OUTCOMES and not sold[0][OUTCOMES.index(metric)]:
                continue
            column = {"clicks": "clicks_per_day", "impressions": "impressions_per_day", "ai_impression_share": "ai_impression_share_pct"}.get(metric, metric)
            if metric == "ai_impression_share" and not ai_ok:
                continue
            gap, low, high, p = results[group][index] if group in results else (None,) * 4
            earlier_gap, _low, _high, earlier_p = results[group, "earlier"][index] if group in results else (None,) * 4
            p = adjusted.get((group, index))
            if metric == "ai_impression_share" and early_ai.get("earlier", 0) < early_used or metric in OUTCOMES and early_bought is None:
                earlier_gap = earlier_p = None
            if earlier_p is not None and earlier_p < alpha:
                moving.append(f"{group} {metric}")
            if metric in OUTCOMES and group in results and p is None and len(sellers[group]) >= LEAST_PAGES <= len(sellers[test["control"]]):
                notes.append(f"{metric} isn't compared for {group}, because a total is zero or below" if gap is None else f"{metric} has no p-value for {group}, because refunds or a few large orders can take its total to zero or below")
            if p is not None and low is None:
                notes.append(f"{metric} has no range for {group}, because too few pages have enough data to say how big or small the effect could be")
            rows.append({"group": group, "role": "control" if group == test["control"] else "test", "pages": len((sellers if metric in OUTCOMES else members)[group]), "metric": metric,
                         "before": before[column], "after": after[column], "against_control": size(metric, gap),
                         "unit": "" if group == test["control"] else {"position": "places", "ai_impression_share": "points"}.get(metric, "%"),
                         "interval_95": "" if low is None else f"{size(metric, low)}..{size(metric, high)}", "p": shown_p(p, alpha),
                         "beyond_chance": "" if p is None or not decided else p < alpha and low is not None and low * high > 0,
                         "earlier_gap": size(metric, earlier_gap), "earlier_p": shown_p(earlier_p, alpha),
                         "status": status, "days": used, "read_as": "" if not main else "main metric" if metric == main else "exploratory"})
        # An empty row says that it was asked for and isn't known, which a missing one doesn't.
        rows += [{**dict.fromkeys(rows[-1]), "group": group, "role": rows[-1]["role"], "pages": len(members[group]), "metric": metric, "unit": "", "interval_95": "", "beyond_chance": "", "status": "not compared", "days": used, "read_as": "" if not main else "main metric" if metric == main else "exploratory"}
                 for metric, column in zip(OUTCOMES, withheld) if column]
    if moving:
        notes.insert(0, f"CHECK: before the start the groups were already moving apart on {', '.join(moving)}, so a gap after the start is not clearly from the test")
    small = [f"{group} ({len(found)})" for group, found in members.items() if len(found) < LEAST_PAGES]
    if small:
        notes.insert(0, f"no p-value for a group with fewer than {LEAST_PAGES} pages: {', '.join(small)}")
    for group, found in members.items():
        new = sum(not in_search(key, "before")[1] for key in found)
        if new:
            notes.append(f"{group}: {new} of {len(found)} pages had no impressions before the start, so part of its change can be new pages")
        clicks = [in_search(key, "before")[0] + in_search(key, "after")[0] for key in found]
        if sum(clicks) and max(clicks) / sum(clicks) > .3:
            notes.append(f"{group}: one page has {100 * max(clicks) / sum(clicks):.0f}% of the clicks, so that page decides most of the result")
    if pairs:
        halves, silent = (sum((one in seen) + (two in seen) == shown for one, two in pairs) for shown in (1, 0))
        partly = sum(all(key in seen for key in pair) and not all(in_search(key, window)[1] for key in pair for window in ("before", "after")) for pair in pairs)
        notes.append(f"the pages are in {len(pairs)} pairs, so each page is compared with the one it was paired with" + (f". In {halves} of them only one page has impressions" if halves else "") + (f". In {silent} of them neither page has impressions" if silent else "") + (f". In {partly} of them a page has impressions in only one of the periods" if partly else "") + ("" if halves or silent or partly else ", and every pair is complete"))
    elif test["unused"]:
        notes.insert(0, f"CHECK: the pairs in the config aren't used, because {test['unused']}. A real effect can be harder to see without them")
    elif test["kind"]:
        notes.append("no pairs are saved with this test, so the two groups are compared as they are. A real effect can be harder to see that way")
    if end and end > latest:
        notes.insert(0, f"you asked for days up to {end}, and the data ends on {latest}")
    told = {"interim": f"this is an interim look after {length // 7} of the {weeks} planned weeks, so there's no verdict yet. The plan ends on {planned_end}",
            "stopped early": f"the test ended on {test['end']}, before its {weeks} planned weeks were over, so there's no verdict",
            "longer than planned": f"this goes on after the {weeks} planned weeks, so it has no verdict. `test {shlex.quote(name)}` has the planned result, up to {planned_end}",
            "incomplete": f"there's no verdict, because only {used} of the {length} days have data in both periods",
            "separate analysis": f"CHECK: this test was picked on {picked_on} and this is {search_type}, so it's a separate analysis without a verdict"}.get(status)
    if told:
        notes.insert(0, told)
    if main in OUTCOMES and not any(row["metric"] == main and row["status"] != "not compared" for row in rows):
        notes.insert(0, f"CHECK: {main} is the metric to read and it couldn't be compared, so this test has no result yet. The others are exploratory")
    elif main:
        notes.append(f"{main} is the metric to read, and the others are exploratory")
    few = lambda who: bool(pairs) and sum(any(key in found for found in who.values() for key in pair) for pair in pairs) <= EXACT_PAIRS
    exact = few(members)
    exact_sales = few(sellers) if len(metrics) > len(METRICS) else None
    notes += ["against_control is the group's change next to the control's change over the same days; for position a minus is better",
              f"p is how often {'swapping the pages of a pair' if pairs else 'a random split of the same pages'} gives a gap this big{'' if pairs else ' next to how much the pages differ'}{', counted over every way to swap them' + (' (random swaps for conversions and revenue)' if exact_sales is False else '') if exact else ''}; beyond_chance needs p below {alpha} and an interval that does not include zero; it is about these pages and not proof of what caused the gap, most of all when the groups are different kinds of page"]
    if len(treated) > 1:
        notes.append(f"p is adjusted for {len(treated)} groups against one control (Holm)")
    listing = [{"url": url, "url_key": key, "test": name, "group": group, "pair": number.get(key, ""),
                **{f"{column}_{window}": value for window in ("before", "after") for column, value in figures(values[window], days[window]).items()},
                **({f"{column}_{window}": round(value, 2) for window in ("before", "after") for column, value, there in zip(OUTCOMES, cells(bought, key, window), sold[0]) if there} if len(metrics) > len(METRICS) else {})}
               for key, (group, url, values) in {**seen, **{key: (*listed[key], {window: nothing for window in windows}) for group in sellers for key in sellers[group] if key not in seen}}.items()]
    label = f"test {name}; {status}; search type {search_type}; after {windows['after'][0]}..{windows['after'][1]}, before {windows['before'][0]}..{windows['before'][1]}; control {test['control']}"
    span = lambda window: [str(day) for day in window]
    plan = {"name": name, "start": test["start"], "end": test["end"], "control": test["control"], "search_type": search_type, "picked_on": picked_on or None, "main_metric": main, "weeks": weeks,
            "planned_end": planned_end and str(planned_end), "status": status, "alpha": alpha, "source": "full page figures" if complete else "BigQuery export" if engine == "bigquery" else "named queries",
            "periods": {window: span(windows[window]) for window in ("before", "after")}, "earlier_period": span(early["earlier"]) if earlier_ok else None, "days_compared": used, "days_left_out": [list(pair) for pair in gone],
            "groups": {group: sellers[group] for group in members}, "pairs": [list(pair) for pair in pairs], "p_from": "every swap" if exact else "random draws", "p_from_sales": None if exact_sales is None else "every swap" if exact_sales else "random draws", "draws": DRAWS, "more_draws": MORE_DRAWS, "seed": SEED, "conversions_not_compared": unsold, "toolkit_version": VERSION}
    return rows, notes, listing, label, sql, {**windows, "earlier": early["earlier"]}, plan
