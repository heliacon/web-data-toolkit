"""A local MCP server for the Web Data Toolkit, standard library only (JSON-RPC over stdio).

  python3 /path/to/web-data-toolkit/toolkit/mcp_server.py --config /path/to/config.json

Claude Code:
  claude mcp add web-data-toolkit -- python3 /path/to/toolkit/mcp_server.py --config /path/to/config.json
Desktop apps:
  {"mcpServers": {"web-data-toolkit": {"command": "python3",
    "args": ["/path/to/toolkit/mcp_server.py", "--config", "/path/to/config.json"]}}}

Every tool runs the toolkit's own command line, python3 -m toolkit.run ... --json. So the checks, the refusals and
the error hints are the same as for an agent that runs commands. The tools read your data and write only run output:
the run folders, report.html and PACK.md. Nothing here records periods or edits the config. The
data is read where the config points: the local database, or BigQuery through your own `bq` sign-in. What a tool answers goes to the app
that asked, and to the provider of its model when that isn't a local one."""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = "1.5.1"                                         # the release this code belongs to
PROTOCOL = "2025-06-18"
SUPPORTED = ("2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = ("Search Console analysis with fixed, tested reports. For a question, call list_playbooks and ask the "
                "playbook that matches; use run_report for narrower questions. Lead with the short summary, then the findings in order with the "
                "numbers exactly as written: do not compute new percentages, shares or differences, give figures with "
                "and without outlier days when both are given, put the limits next to the headline, and treat a Google "
                "update in the window as timing, not cause. Dates are YYYY-MM-DD.")
DATES = {"start": {"type": "string", "description": "first day, YYYY-MM-DD"},
         "end": {"type": "string", "description": "last day, YYYY-MM-DD"},
         "compare": {"type": "string", "enum": ["previous", "yoy"], "description": "previous period (default) or the same weekdays last year"}}
# What run_report and get_sql both take, so the SQL is always for the same part of the site as the rows. A file of the user's own isn't in
# here: it goes in the config, under files.
REPORT = {"report": {"type": "string"}, **DATES,
          "search_type": {"type": "string", "description": "WEB, IMAGE, VIDEO, NEWS, DISCOVER or GOOGLE_NEWS. Without it, the one in the config"},
          "exclude": {"type": "string", "description": "days to leave out, YYYY-MM-DD with commas between them"},
          "device": {"type": "string", "description": "only MOBILE, DESKTOP or TABLET"},
          "country": {"type": "string", "description": "only one country, by its three letter code such as gbr"},
          "brand": {"type": "string", "description": "only brand or non-brand searches"},
          "group": {"type": "string", "description": "only one page group from the config's segments"},
          "page": {"type": "string", "description": "only this page, by its whole address"},
          "query": {"type": "string", "description": "only this search"},
          "grouping": {"type": "string", "description": "a named page grouping from the config's groupings"},
          "day": {"type": "string", "description": "only for outlier_drivers: the day, YYYY-MM-DD"},
          "segment": {"type": "string", "description": "only for segment_drill: the segment"},
          "query_grouping": {"type": "string", "description": "only for query_groups: one of the config's query_groups"},
          "years": {"type": "integer", "description": "only for seasonality: how many years"},
          "days": {"type": "integer", "description": "only for forecast: how many days ahead"}}
TOOLS = [
    {"name": "list_playbooks", "description": "The analysis playbooks and the questions each one answers.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "list_reports", "description": "The named reports and what each one gives.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "ask", "description": "Run a playbook. Returns a short summary, numbered findings with their sources, then the limits.",
     "inputSchema": {"type": "object", "required": ["playbook", "start", "end"],
                     "properties": {"playbook": {"type": "string"}, **DATES}}},
    {"name": "run_report", "description": "Run one named report. Returns its label, notes and rows (up to 200).",
     "inputSchema": {"type": "object", "required": ["report", "start", "end"],
                     "properties": REPORT}},
    {"name": "get_sql", "description": "The SQL that run_report runs for the same arguments, and the days-with-data query to divide by. It runs nothing.",
     "inputSchema": {"type": "object", "required": ["report", "start", "end"],
                     "properties": REPORT}},
    {"name": "check", "description": "Re-run the recorded known periods. CHANGED means the data moved: stop and say so. NOT MEASURED means there was nothing to compare, which isn't an ok.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "render", "description": "Make report.html (charts and tables) from a run folder. Returns its path.",
     "inputSchema": {"type": "object", "required": ["folder"], "properties": {"folder": {"type": "string"}}}},
    {"name": "dashboard", "description": "Make dashboard.html: stat tiles, the main chart, drivers, gains and losses, top pages and queries. "
                                         "Without dates, the latest 28 days against the 28 before. Returns its path.",
     "inputSchema": {"type": "object", "properties": {**DATES}}},
    {"name": "pack", "description": "Write PACK.md (results, rules, glossary) from a run folder. Returns its path. The user decides where it goes.",
     "inputSchema": {"type": "object", "required": ["folder"],
                     "properties": {"folder": {"type": "string"}, "redact_queries": {"type": "boolean"}}}},
]


class ToolError(Exception):
    pass


def cli(cfg, *args, json_out=True, everything=False):
    """What a command prints. everything keeps all its lines when it ends with an error, and otherwise only the last one is passed on."""
    command = [sys.executable, "-m", "toolkit.run", *args, "--config", cfg] + (["--json"] if json_out else [])
    process = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if process.returncode and everything and process.stdout.strip():
        raise ToolError(f"{process.stdout.strip()}\n{process.stderr.strip()}".strip())
    if process.returncode:
        message = ((process.stderr or process.stdout).strip().splitlines() or ["failed"])[-1].removeprefix("toolkit.run: error: ")
        message = message.replace("see `playbooks`", "see the list_playbooks tool").replace("see `list`", "see the list_reports tool")
        message = re.sub(r"use `run (\w+)`", r"use the run_report tool with report \1", message)
        raise ToolError(re.sub(r"use `ask (\w+)`", r"use the ask tool with playbook \1", message))
    return process.stdout


def _plain(tool, a):
    """Every argument is one the tool has, and its value is a plain value, never an option. The command line would read a value that starts with
    '-' as an option."""
    known = next((list(one["inputSchema"]["properties"]) for one in TOOLS if one["name"] == tool), None)
    for name, value in a.items():
        if known is not None and name not in known:
            raise ToolError(f"{tool} has no argument {name!r}; it takes {', '.join(known) or 'none'}")
        if isinstance(value, str) and value.startswith("-"):
            raise ToolError(f"{name}: a value cannot start with '-'")
        if name in ("years", "days") and type(value) is int:
            continue
        if name != "redact_queries" and (not isinstance(value, str) or "\0" in value):
            raise ToolError(f"{name}: the value must be plain text")


def _dates(a):
    out = ["--start", a.get("start") or "", "--end", a.get("end") or ""]
    if a.get("compare"):
        out += ["--compare", a["compare"]]
    return out


def _report(a):
    """The report, its dates and every option that was given, for run and for sql."""
    options = [name for name in REPORT if name not in ("report", *DATES)]
    return [str(a.get("report", "")), *_dates(a), *(part for name in options if a.get(name) not in (None, "") for part in (f"--{name.replace('_', '-')}", str(a[name])))]


def _sql(result):
    """What sql --json gives, as text: first which part of the site it's for."""
    lines = ["-- " + " ".join(result["label"].split()), *(f"-- {note}" for note in result["notes"])]
    for query in result.get("queries", []):
        lines += [f"-- {query['window']}"] if query["window"] else []
        lines += ["-- the report: sums for each period", query["sql"] + ";", "", "-- days with data in each period and table: divide the sums by these for per-day values", query["days_sql"] + ";", ""]
        if "every_day_sql" in query:
            lines += ["-- the days or weeks with data on the whole site: one without a row above had nothing", query["every_day_sql"] + ";", ""]
    return "\n".join(lines)


def call(cfg, name, a):
    a = {argument: value for argument, value in a.items() if value is not None}
    _plain(name, a)
    if name == "list_playbooks":
        return cli(cfg, "playbooks", json_out=False)
    if name == "list_reports":
        return cli(cfg, "list", json_out=False)
    if name == "ask":
        result = json.loads(cli(cfg, "ask", str(a.get("playbook", "")), *_dates(a)).strip().splitlines()[-1])
        short = ["In short:"] + [f"- {line}" for line in result["summary"]] + ["", "Findings:"] if result.get("summary") else []
        lines = [result["title"], ""] + short + [f"{number}. {text} (source: {source})"
                                         for number, (text, source) in enumerate(result["findings"], 1)]
        return "\n".join(lines + ["", "Limits:"] + [f"- {limit}" for limit in result["limits"]] + ["", f"Saved: {result['saved']} (findings.json in there has the main figures by name)"])
    if name == "run_report":
        result = json.loads(cli(cfg, "run", *_report(a)).strip().splitlines()[-1])
        return json.dumps({"label": result["label"], "notes": result["notes"], "rows": result["rows"][:200],
                           "rows_total": len(result["rows"]), "saved": result["saved"]}, default=str)
    if name == "get_sql":
        return _sql(json.loads(cli(cfg, "sql", *_report(a)).strip().splitlines()[-1]))
    if name == "check":
        return cli(cfg, "check", json_out=False, everything=True)
    if name == "dashboard":
        if bool(a.get("start")) != bool(a.get("end")):
            raise ToolError("give both start and end, or neither for the latest 28 days")
        dates = _dates(a) if a.get("start") else (["--compare", a["compare"]] if a.get("compare") else [])
        return cli(cfg, "dashboard", *dates, json_out=False).strip().splitlines()[-1]
    if name in ("render", "pack"):
        args = [name, str(a.get("folder", ""))] + (["--redact-queries"] if name == "pack" and a.get("redact_queries") else [])
        return cli(cfg, *args, json_out=False).strip().splitlines()[-1]
    raise ToolError(f"unknown tool {name!r}")


def handle(cfg, msg):
    """One JSON-RPC message to a response dict, or None for a notification."""
    # MCP sends single objects. A batch, a number or a string is an invalid request.
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request: send one JSON object"}}
    message_id, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    # A message with no method is a response from the client. The server never answers it.
    if method is None:
        return None
    # A message with no id is a notification, for example notifications/initialized.
    if message_id is None:
        return None
    if not isinstance(params, dict) or not isinstance(params.get("arguments", {}) or {}, dict):
        return {"jsonrpc": "2.0", "id": message_id, "error": {"code": -32602, "message": "invalid params: params and arguments are objects"}}
    if method == "initialize":
        requested_version = params.get("protocolVersion")
        result = {"protocolVersion": requested_version if requested_version in SUPPORTED else PROTOCOL, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "web-data-toolkit", "version": VERSION}, "instructions": INSTRUCTIONS}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            result = {"content": [{"type": "text", "text": call(cfg, params.get("name"), params.get("arguments") or {})}]}
        except ToolError as error:
            result = {"content": [{"type": "text", "text": str(error)}], "isError": True}
        # The server must outlive any one bad call.
        except Exception as error:
            result = {"content": [{"type": "text", "text": f"the tool failed: {type(error).__name__}: {error}"}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": message_id, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def main():
    parser = argparse.ArgumentParser(description="Web Data Toolkit MCP server (stdio)")
    parser.add_argument("--config", default=os.path.join(ROOT, "toolkit", "config.json"))
    cfg = os.path.abspath(parser.parse_args().config)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            response = handle(cfg, message)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
