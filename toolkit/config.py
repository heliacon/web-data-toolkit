"""The config file: where it is, reading it with clear errors and writing it safely."""
import difflib
import json
import os

from .files import read_json


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load_config(path):
    if not os.path.exists(path):
        raise SystemExit(f"no config at {path}: copy toolkit/config.example.json to toolkit/config.json and fill it in")
    try:
        cfg = read_json(path)
    except json.JSONDecodeError as error:
        raise SystemExit(f"{path} is not valid JSON: {error.msg} at line {error.lineno}, character {error.colno}. Look there and on the line before for a missing or extra comma, "
                         "quote or bracket. In a pattern each backslash is written twice, such as \\\\b")
    for required_key in ("site_url", "segments"):
        if required_key not in cfg:
            raise SystemExit(f"config is missing {required_key!r}")
    if str(cfg["site_url"]).startswith("<"):
        raise SystemExit("config site_url is still a placeholder: copy toolkit/config.example.json to toolkit/config.json and fill it in")
    uses_host = any("{host}" in pattern for pattern in cfg["segments"].get("patterns", {}).values())
    if uses_host and (not cfg.get("host") or str(cfg["host"]).startswith("<")):
        raise SystemExit("config host is missing or a placeholder, and the segment patterns use {host}")
    if cfg.get("engine") == "bigquery" and str(cfg.get("project", "<")).startswith("<"):
        raise SystemExit("config engine is bigquery but project is a placeholder")
    return cfg


def did_you_mean(name, known):
    close = difflib.get_close_matches(name, known, 1)
    return f", did you mean {close[0]}?" if close else ""


def write_config(cfg, path):
    """Writes the config to a temporary file and moves it into place, so a crash part way through never leaves a
    broken config."""
    temporary_path = path + ".tmp"
    with open(temporary_path, "w") as file:
        json.dump(cfg, file, indent=2)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary_path, path)
