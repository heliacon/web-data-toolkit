"""One Markdown file from a run folder, for an agent or chat app that cannot reach your data. Upload the file and
ask your question about it.

  python3 -m toolkit.run pack runs/<folder> [--redact-queries]

The pack holds what the run produced and nothing else: the findings and limits, each report's label, notes, result
rows up to ROWS per report and SQL, the reporting rules from AGENTS.md and the glossary. It never holds the database
or credentials. Results can hold your search queries and page URLs. --redact-queries replaces each query with a
stable label such as query-001 in the rows, the findings and the notes. It also leaves the SQL out, because brand
patterns and query groups can hold query words. Names you wrote in the config, such as those of query groups, are
kept. Page URLs are kept, because they are your own pages. One case cannot
be told apart. In the findings' free text a page URL that is exactly the text of a search query is labelled as the
query. The tables keep every page URL whole."""
import os
import re

from .files import read_csv, read_json, read_text, write_text
from .reports import typed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROWS = 50


def _runs(folder):
    if os.path.exists(os.path.join(folder, "manifest.json")):
        return [folder]
    return [os.path.join(folder, name) for name in sorted(os.listdir(folder))
            if os.path.exists(os.path.join(folder, name, "manifest.json"))]


def _rows(run):
    result_path = os.path.join(run, "result.csv")
    if not os.path.exists(result_path) or not os.path.getsize(result_path):
        return []
    return read_csv(result_path)


# The columns that hold query text, or words taken from queries by brand_helper and topics. examples holds several queries.
QUERY_COLS = ("query", "word", "close_to", "topic", "examples", "biggest_search")
QUERY_LEVELS = ("query", "top query", "move up")        # the levels whose key is a query
TOPIC_ROWS = ("(brand)", "(no topic)")     # the toolkit's own names in the topic column


def _is_query_cell(row, col):
    return (col in QUERY_COLS and not (col == "topic" and row[col] in TOPIC_ROWS)) or (col == "key" and row.get("level") in QUERY_LEVELS)


def _is_page_cell(row, col):
    """Page URLs are the site's own pages. They stay as they are, also when a search query is the same text."""
    return col in ("url", "page") or (col == "key" and row.get("level") == "page")


def _queries(rows):
    """Query text in a result: the QUERY_COLS columns, or 'key' on rows whose level is in QUERY_LEVELS."""
    return [query for row in rows for column, value in row.items() if value and _is_query_cell(row, column) for query in _split(column, value)]


def _split(column, value):
    return value.split(" | ") if column == "examples" else [value]


def _md_table(rows, limit=ROWS):
    if not rows:
        return "No rows.\n"
    columns = list(dict.fromkeys(name for row in rows for name in row))
    cell = lambda value: str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")
    out = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    out += ["| " + " | ".join(cell(row.get(column)) for column in columns) + " |" for row in rows[:limit]]
    if len(rows) > limit:
        out.append(f"\n{len(rows) - limit} more rows not included (the run folder has all {len(rows)}).")
    return "\n".join(out) + "\n"


def _section(text, start, end):
    section_start = text.index(start)
    section_end = text.index(end, section_start)
    return text[section_start:section_end].strip()


def pack(folder, redact=False):
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        raise SystemExit(f"no folder {folder}")
    runs = _runs(folder)
    if not runs:
        raise SystemExit(f"no run folders in {folder}")
    data = [(run, read_json(os.path.join(run, "manifest.json")), _rows(run)) for run in runs]
    findings_path = os.path.join(folder, "findings.json")
    findings = read_json(findings_path) if os.path.exists(findings_path) else None

    labels = {}
    if redact:
        for _run, manifest, rows in data:
            asked = (manifest.get("filters") or {}).get("query") or (manifest.get("options") or {}).get("query")            # also in the label, and written as somebody typed it
            for query in [*([asked, asked.strip(), typed(asked), typed(asked).lower()] if asked else []), *_queries(rows)]:
                if query and query not in labels:
                    labels[query] = f"query-{len(labels) + 1:03d}"
    # Longest first, so "red shoes" is replaced before "shoes".
    order = sorted(labels, key=len, reverse=True)
    query_pattern = re.compile("|".join(r"(?<![\w-])" + re.escape(query) + r"(?![\w-])" for query in order)) if order else None
    url_pattern = re.compile(r"https?://\S+")

    # A navigational query can itself be a URL. In free text it is replaced only as a whole token, never when a path
    # character follows. So the query https://example.com/a does not touch the page https://example.com/a/deep.
    url_query_pattern = (re.compile("|".join(r"(?<![^\s('\"\[])" + re.escape(query) + r"(?=$|[\s;,:)'\"\]]|\.(?:\s|$))"
                                             for query in order if "://" in query))
                         if any("://" in query for query in order) else None)

    def hide(text):
        """Replace query text with its label. A query shaped like a URL is replaced wherever it appears. Other queries
        are replaced everywhere except inside URLs, because a query can also be a word in a page's path."""
        if not redact or not isinstance(text, str):
            return text
        if url_query_pattern:
            text = url_query_pattern.sub(lambda match: labels[match.group(0)], text)
        text = re.sub(r"(brand words found: )[^;]*", r"\1(left out)", text)
        if not query_pattern:
            return text
        parts, last = [], 0
        for url_match in url_pattern.finditer(text):
            parts += [query_pattern.sub(lambda match: labels[match.group(0)], text[last:url_match.start()]), url_match.group(0)]
            last = url_match.end()
        return "".join(parts) + query_pattern.sub(lambda match: labels[match.group(0)], text[last:])

    agents = read_text(os.path.join(ROOT, "AGENTS.md"))
    title = findings["title"] if findings else os.path.basename(folder)
    out = [f"# {hide(title)}", "",
           "Packed by the Web Data Toolkit from the run folder `" + os.path.basename(folder) + "`. It holds the results of "
           "the run, not the data: per-period aggregates from Google Search Console for one property.",
           "Query text is replaced by labels (query-001 ...)." if redact else
           "It contains search queries and page URLs from the property. Share it only where you would share those.", ""]
    out += ["## How to read this", "",
            "You are reading the output of fixed, tested reports. Answer from these numbers only: do not compute new "
            "percentages, shares or differences, and do not state a cause the findings do not support. If the answer "
            "needs a number that is not here, say which report would give it (the toolkit's `python3 -m toolkit.run list`).", ""]
    if findings:
        if findings.get("summary"):
            out += ["## In short", ""] + [f"- {hide(line)}" for line in findings["summary"]] + [""]
        out += ["## Findings", ""] + [f"{number}. {hide(finding['text'])} _(source: {finding['source']})_"
                                      for number, finding in enumerate(findings["findings"], 1)]
        out += ["", "## Limits", ""] + [f"- {hide(limit)}" for limit in findings["limits"]] + [""]
    out += ["## Reports", ""]
    for run, manifest, rows in data:
        out += [f"### {manifest.get('report', os.path.basename(run))}", "", hide(manifest.get("label", "")), ""]
        out += [f"- {hide(note)}" for note in manifest.get("notes", [])]
        if manifest.get("notes"):
            out.append("")
        cell = lambda row, column, value: (value if _is_page_cell(row, column)
                                           else " | ".join(labels.get(query, query) for query in _split(column, value)) if redact and value and _is_query_cell(row, column)
                                           else hide(value))
        out += [_md_table([{column: cell(row, column, value) for column, value in row.items()} for row in rows])]
        sql_path = os.path.join(run, "query.sql")
        sql = read_text(sql_path).strip() if os.path.exists(sql_path) else ""
        if sql and not redact:
            out += ["<details><summary>SQL</summary>", "", "```sql", sql, "```", "", "</details>", ""]
    out += ["## Rules for reporting these results", "",
            _section(agents, "### Read and report the results", "### Rules that stop wrong conclusions").split("\n", 1)[1].strip(), "",
            _section(agents, "### Rules that stop wrong conclusions", "## Step 6").split("\n", 1)[1].strip(), ""]
    out += ["## Glossary", "", read_text(os.path.join(ROOT, "kb", "glossary.md")).split("\n", 1)[1].strip(), ""]
    path = os.path.join(folder, "PACK.md" if not redact else "PACK-redacted.md")
    write_text(path, "\n".join(out))
    return path
