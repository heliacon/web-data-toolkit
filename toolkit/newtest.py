"""Sets up a page test: picks similar pages, puts one of each pair in the group to change at random, and says how small a change it could see.
`test new --kind titles --start 2026-12-07` prints the entry for the config and --write puts it in."""
import datetime as dt
import math
import random

from . import lists, pages
from .pages import METRICS

WEEKS = 4                                       # of data before the pages are picked
# what is changed: the metric to read first, the full weeks to wait and what to keep in mind
KINDS = {
    "titles": ("ctr", 4, "Google can show another title than yours, so search for a few of the pages and see which one it uses. Change nothing else on these pages"),
    "links": ("position", 8, "add the links to the pages in the group to change, from pages that are in neither group. A link from one group to the other changes both"),
    "refresh": ("clicks", 8, "change what the page says and not only its date. Do the same kind of work on every page, or you won't know which part of it helped"),
    "schema": ("ctr", 4, "markup can only change how a result looks, for the types Google shows, and not where it ranks. Check in Search Console that the pages are valid first"),
    "templates": ("clicks", 6, "the template has to be able to show both versions at the same time, one for each group"),
}
LEAST, MOST = pages.LEAST_PAGES, 200            # pairs


def pick(cfg, engine, kind, start, group, most, name, search_type, excluded):
    """(rows, notes, the entry for the config). The pairs have about the same clicks, so both groups start alike."""
    metric, weeks, advice = KINDS[kind]
    if name in pages.RESERVED:
        raise ValueError(f"{name!r} is a command and can't be the name of a test: add --label with another name")
    if any(test.get("name") == name for test in cfg.get("tests", [])):
        raise ValueError(f"there's a test called {name!r} in the config already: add --label with another name")
    names = [*cfg["segments"]["order"], cfg["segments"].get("other", "other")]
    if group and group not in names:
        raise ValueError(f"no page group {group!r} (groups: {', '.join(names)})")
    last = dt.date.fromisoformat(pages.latest_page_day(cfg, engine, search_type))
    first_day = dt.date.fromisoformat(start)
    if first_day <= last:
        raise ValueError(f"--start is the day the change goes live, and there's data up to {last} already. Pages have to be picked at random before they're changed, so choose a later day")
    ago = lambda days: last - dt.timedelta(days=days)
    windows = {"after": (ago(7 * WEEKS - 1), last), "before": (ago(14 * WEEKS - 1), ago(7 * WEEKS))}
    found, days, _ai, complete, sql = pages.fetch(cfg, engine, windows, search_type, excluded, said=(placed_only := []))
    found, _merged = pages.one_row_each(found, cfg)
    if not days.get("after"):
        raise ValueError(f"no page data for {windows['after'][0]}..{last}")
    sources, taken, home = pages.load_page_data(cfg), {}, lists.url_key("/", cfg.get("host", "")) if cfg.get("host") else None
    running = [pages.test_config(cfg, test["name"], sources) for test in cfg.get("tests", []) if test.get("name") and (not test.get("end") or test["end"] >= start)]
    free = []
    for url, by_window in found.items():
        if by_window["after"][1] <= 0 or lists.url_key(url, cfg.get("host", "")) == home or group and lists.segment_of(cfg, url) != group:
            continue
        holder = next((test["name"] for test in running if pages.group_of(test, url, pages.joined(url, cfg, sources))), None)
        if holder:
            taken[url] = holder
            continue
        free.append(url)
    free.sort(key=lambda url: (-found[url]["after"][0], -found[url]["after"][1], url))
    held = f"{len(taken)} more are in a test that hasn't ended: {', '.join(dict.fromkeys(taken.values()))}"
    pairs = [free[n:n + 2] for n in range(0, len(free) - 1, 2)][:min(most or MOST, MOST)]
    if len(pairs) < LEAST:
        raise ValueError(f"only {len(free)} pages can be in this test and it needs {2 * LEAST}, which is {LEAST} in each group" + (f". {held}. `test close NAME --end DATE` ends one and gives its pages back" if taken else ""))
    rng, change, control = random.Random(name), [], []
    for pair in pairs:
        rng.shuffle(pair)
        change.append(pair[0])
        control.append(pair[1])
    entry = {"name": name, "kind": kind, "start": start, "search_type": search_type, "control": "unchanged", "main_metric": metric, "weeks": weeks, "groups": {"unchanged": sorted(control), "changed": sorted(change)},
             "pairs": [[one, other] for one, other in zip(change, control)]}            # the result needs them: two pages of a pair move alike
    rows = [{"group": role, "url": url, **{key: value for key, value in pages.figures(found[url]["after"], days["after"]).items() if key != "ai_impression_share_pct"}}
            for role, chosen in (("changed", change), ("unchanged", control)) for url in chosen]
    ready = first_day + dt.timedelta(days=7 * weeks)
    notes = [f"{len(pairs)} pairs of pages with about the same clicks, and one of each pair is changed, picked at random. The figures are for {windows['after'][0]}..{last}",
             f"change only the pages in the group changed, all on {start}. Look at {metric} first and not before {ready}, which is {weeks} full weeks", advice, pages.source_note(complete, engine, search_type), *placed_only]
    # How much these pages move by themselves, on the same weekdays in both halves like in the test. The pages are picked on every day there is.
    have = pages.page_days(cfg, engine, windows["before"][0], last, search_type, excluded)
    both, gone = pages.matched_days(windows["before"][0], windows["after"][0], 7 * WEEKS, have)
    if both >= pages.ENOUGH * 7 * WEEKS:
        same, nothing = found, {"before": [0] * pages.FIELDS, "after": [0] * pages.FIELDS}
        if gone:
            left_out = sorted({*map(str, excluded), *(day for pair in gone for day in pair)})
            same = pages.one_row_each(pages.fetch(cfg, engine, windows, search_type, left_out, full=complete)[0], cfg)[0]
        vectors = lambda chosen: [same.get(url, nothing)["before"] + same.get(url, nothing)["after"] for url in chosen]
        _gap, low, high, _p = pages.compare(vectors(change), vectors(control), paired=True)[METRICS.index(metric)]
        if low is None or not math.isfinite(high - low):
            notes.append(f"too few of these pages have enough data to say how much {metric} moves by itself, so this test may not find much")
        else:
            half = (high - low) / 2
            size = f"{half:.1f} places" if metric == "position" else f"{100 * (math.exp(half) - 1):.0f}%"
            notes.append(f"the last {2 * WEEKS} weeks suggest a noise range of about {size} either way for {metric}" + (f", from the {both} of {7 * WEEKS} days that can be compared in both halves" if gone else "")
                         + ". Smaller changes can be hard to tell from chance. It's a rough guide and the test itself can come out narrower or wider")
    else:
        notes.append(f"there's too little data to say how much these pages move by themselves: {both} of {7 * WEEKS} days can be compared between the last {WEEKS} weeks and the {WEEKS} before")
    if taken:
        notes.append(f"{len(taken)} pages are left out because they're in a test that hasn't ended: {', '.join(dict.fromkeys(taken.values()))}")
    if home and any(lists.url_key(url, cfg.get("host", "")) == home for url in found):
        notes.append("your home page is left out, because no other page is like it")
    return rows, notes, entry, sql, windows
