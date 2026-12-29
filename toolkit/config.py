"""The config file: where it is, reading it with clear errors and writing it safely."""
import datetime as dt
import difflib
import json
import os
import re

from .files import read_json


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FILES = ("pages", "links", "moves", "analytics", "targets", "value", "visits", "outcomes")          # what "files" can name
SECTIONS = ("events", "query_classes", "groupings", "query_groups", "periods", "stats", "checks", "notify")          # each one is an object


def load_config(path):
    if not os.path.exists(path):
        raise SystemExit(f"no config at {path}: copy toolkit/config.example.json to toolkit/config.json and fill it in")
    try:
        cfg = read_json(path)
    except json.JSONDecodeError as error:
        raise SystemExit(f"{path} is not valid JSON: {error.msg} at line {error.lineno}, character {error.colno}. Look there and on the line before for a missing or extra comma, "
                         "quote or bracket. In a pattern each backslash is written twice, such as \\\\b")
    if not isinstance(cfg, dict):
        raise SystemExit(f"{path} must hold one JSON object, in {{ }}")
    # null means the entry isn't used, in a section too
    cfg = {key: {name: entry for name, entry in value.items() if entry is not None} if key in SECTIONS and isinstance(value, dict) else value
           for key, value in cfg.items() if value is not None}
    for required_key in ("site_url", "segments"):
        if required_key not in cfg:
            raise SystemExit(f"config is missing {required_key!r}")
    check_config(cfg)
    if str(cfg["site_url"]).startswith("<"):
        raise SystemExit("config site_url is still a placeholder: copy toolkit/config.example.json to toolkit/config.json and fill it in")
    uses_host = any("{host}" in pattern for pattern in cfg["segments"].get("patterns", {}).values())
    if uses_host and (not cfg.get("host") or str(cfg["host"]).startswith("<")):
        raise SystemExit("config host is missing or a placeholder, and the segment patterns use {host}")
    if cfg.get("engine") == "bigquery" and str(cfg.get("project", "<")).startswith("<"):
        raise SystemExit("config engine is bigquery but project is a placeholder")
    return cfg


def is_day(text, month_is_enough=False):
    """True for a real YYYY-MM-DD date, and for YYYY-MM when a month is enough."""
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?" if month_is_enough else r"\d{4}-\d{2}-\d{2}", text):
        return False
    try:
        return bool(dt.date.fromisoformat(text if len(text) == 10 else text + "-01"))
    except ValueError:
        return False


def check_config(cfg):
    """Stops with the name of the first entry that no report could use. People edit this file by hand."""
    def need(right, entry, what):
        if not right:
            raise SystemExit(f"config {entry} {what}")

    def check_groups(entry, groups):
        need(isinstance(groups, dict), entry, "must be an object with order and patterns")
        order, patterns = groups.get("order", []), groups.get("patterns", {})
        need(isinstance(order, list), f"{entry}.order", "must be a list of names")
        need(isinstance(patterns, dict), f"{entry}.patterns", "must be an object of name: pattern")
        for name in order:
            need(isinstance(name, str) and name in patterns, f"{entry}.order", f"has {name!r}, which has no pattern in {entry}.patterns")
        for name, pattern in patterns.items():
            need(name.startswith("_") or isinstance(pattern, str), f"{entry}.patterns.{name}", "must be a pattern in quotes")

    for key in ("site_url", "host", "project", "dataset", "sqlite_db", "default_search_type"):
        need(isinstance(cfg.get(key, ""), str), key, "must be text in quotes")
    need(cfg.get("engine", "sqlite") in ("sqlite", "bigquery"), "engine", "must be sqlite or bigquery")
    for key in SECTIONS:
        need(isinstance(cfg.get(key, {}), dict), key, "must be an object, in { }")
    for key in ("exclude_days", "site_events", "known_breaks", "page_data", "tests", "known_periods", "watchlist"):
        need(isinstance(cfg.get(key, []), list), key, "must be a list, in [ ]")

    check_groups("segments", cfg["segments"])
    need("order" in cfg["segments"], "segments", "needs an order: the list of segment names")
    for key in ("groupings", "query_groups"):
        for name, groups in cfg.get(key, {}).items():
            if not name.startswith("_"):
                check_groups(f"{key}.{name}", groups)
    check_groups("query_types", cfg.get("query_types", {}))
    need(isinstance(cfg.get("query_classes", {}).get("brand_regex", ""), str), "query_classes.brand_regex", "must be a pattern in quotes")

    google = cfg.get("events", {}).get("google", [])
    need(isinstance(google, list), "events.google", "must be a list, in [ ]")
    for key, entries, first_day, text, month_is_enough in (
            ("events.google", google, "start", "type", False), ("site_events", cfg.get("site_events", []), "date", None, False),
            ("known_breaks", cfg.get("known_breaks", []), "date", "what", True)):
        for number, entry in enumerate(entries, 1):
            place = f"{key}, entry {number},"
            need(isinstance(entry, dict), place, "must be an object, in { }")
            placeholder = str(entry.get("date", "")).startswith("<")         # the reports leave it out
            form = "YYYY-MM-DD or YYYY-MM" if month_is_enough else "YYYY-MM-DD"
            need(placeholder or is_day(entry.get(first_day), month_is_enough), place, f"needs a {first_day} as {form}")
            need(not entry.get("end") or is_day(entry["end"], month_is_enough), place, f"has an end that is not {form}")
            need(text is None or isinstance(entry.get(text), str), place, f"needs a {text}")
    for number, entry in enumerate(cfg.get("known_breaks", []), 1):
        affects = entry.get("affects", [])
        need(isinstance(affects, list) and all(one in ("clicks", "impressions", "ctr", "position") for one in affects), f"known_breaks, entry {number},", "has an affects that isn't a list of clicks, impressions, ctr or position")
    need(all(isinstance(query, str) for query in cfg.get("watchlist", [])), "watchlist", "must be a list of searches in quotes")
    files = cfg.get("files", {})
    need(isinstance(files, dict) and all(name.startswith("_") or name in FILES and isinstance(path, str) for name, path in files.items()), "files", f"can have {', '.join(FILES)}, each with the name of a file")
    notify = cfg.get("notify", {})
    need(isinstance(notify, dict) and all(isinstance(value, str) for value in notify.values()), "notify", 'must be an object with a webhook and a name, such as {"webhook": "https://..."}')
    for number, day in enumerate(cfg.get("exclude_days", []), 1):
        need(is_day(day), f"exclude_days, entry {number},", "must be a day as YYYY-MM-DD")
    for key in ("page_data", "tests"):
        for number, entry in enumerate(cfg.get(key, []), 1):
            need(isinstance(entry, dict), f"{key}, entry {number},", "must be an object, in { }")
    for key, name in (("periods", "yoy_alignment_days"), ("periods", "seasonality_years")):
        value = cfg.get(key, {}).get(name, 1)
        need(type(value) is int and value > 0, f"{key}.{name}", "must be a whole number above 0")
    tolerance = cfg.get("checks", {}).get("clicks_site_vs_url_tolerance_pct", 1)
    need(type(tolerance) in (int, float), "checks.clicks_site_vs_url_tolerance_pct", "must be a number")
    alpha = cfg.get("stats", {}).get("alpha", .05)
    need(type(alpha) in (int, float) and 0 < alpha < 1, "stats.alpha", "must be a number between 0 and 1, such as 0.05")


def check_patterns(cfg):
    """Stops with the name of a pattern that Python can't read. For the local copy only: BigQuery has its own pattern
    rules and checks them itself."""
    groups = {"segments": cfg["segments"], "query_types": cfg.get("query_types", {})}
    for key in ("groupings", "query_groups"):
        groups.update({f"{key}.{name}": entry for name, entry in cfg.get(key, {}).items() if not name.startswith("_")})
    patterns = {f"{place}.patterns.{name}": pattern for place, entry in groups.items() for name, pattern in entry.get("patterns", {}).items() if not name.startswith("_")}
    patterns["query_classes.brand_regex"] = cfg.get("query_classes", {}).get("brand_regex", "")
    for entry, pattern in patterns.items():
        try:
            re.compile(pattern)
        except re.error as error:
            raise SystemExit(f"config {entry} is not a valid pattern: {error}")


def did_you_mean(name, known):
    close = difflib.get_close_matches(name, known, 1)
    return f", did you mean {close[0]}?" if close else ""


def write_config(cfg, path):
    """Writes the config to a temporary file and moves it into place, so a crash part way through never leaves a
    broken config. The file keeps who can read it, because it can have a webhook in it, and its entries that are null."""
    path = os.path.realpath(path)                          # a link stays a link
    temporary_path, mode = path + ".tmp", None
    if os.path.exists(path):
        mode, before = os.stat(path).st_mode & 0o777, read_json(path)
        cfg = {**cfg, **{key: None for key, value in before.items() if value is None and key not in cfg}}
        for key in SECTIONS:
            if isinstance(before.get(key), dict) and isinstance(cfg.get(key), dict):
                cfg[key] = {**cfg[key], **{name: None for name, value in before[key].items() if value is None and name not in cfg[key]}}
    if os.path.exists(temporary_path):
        os.remove(temporary_path)                          # left by a crash, perhaps with other permissions
    with open(temporary_path, "w", opener=lambda name, flags: os.open(name, flags, 0o666 if mode is None else mode)) as file:
        if mode is not None:
            os.chmod(temporary_path, mode)
        json.dump(cfg, file, indent=2)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary_path, path)
