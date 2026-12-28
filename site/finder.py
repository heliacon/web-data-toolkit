"""The report finder on /reports/ and the index behind the search box.

finder.json says, for each report, the question it answers, what it's about, what it gives you and what it needs."""
import html
import json
import pathlib
import re

import layout

HERE = pathlib.Path(__file__).resolve().parent
esc = lambda text: html.escape(str(text), quote=True)
INPUTS_ONLY = {"daily_both", "daily_segments"}          # these only feed other reports
BOTH, LOCAL, BIGQUERY = "Local database or BigQuery", "Local database", "BigQuery"
KINDS = {"playbooks": "Playbook", "reports": "Report", "commands": "Command", "sql": "SQL report"}


def runs_on(name, needs=""):
    """The extra pulls go into tables that only the local database has. Search appearance is only in the bulk export."""
    if name in ("appearance", "url_appearance_breakdown"):
        return BIGQUERY
    return LOCAL if needs == "An extra pull" else BOTH


def entries(url_of, report_slug, sql_files, names):
    """One dict for each thing you can run: question, about, gives, needs, on, kind, command, url and the title of its page or guide."""
    data, out = json.loads((HERE / "finder.json").read_text(encoding="utf-8")), []
    paths = {pathlib.Path(path).stem: path for path in sql_files}
    for group, items in data.items():
        for name, (question, about, gives, *rest) in items.items():
            needs, page = (*rest, "", "")[:2]
            command, address = {"playbooks": (f"ask {name}", url_of("playbooks/" + name.replace("_", "-"))),
                                "reports": (f"run {name}" + {"segment_drill": " --segment <name>", "outlier_drivers": " --day <date>"}.get(name, ""), url_of(page)), "commands": (name, url_of(page)),
                                "sql": (paths.get(name, ""), url_of(report_slug(paths[name])) if name in paths else "")}[group]
            out.append({"name": name, "question": question, "about": about, "gives": gives, "needs": needs or "Just your data",
                        "on": runs_on(name, needs), "kind": KINDS[group], "command": command, "url": address,
                        "title": names.get(report_slug(paths[name]) if name in paths else page if page.startswith("guides/") else "", "")})
    return out


def table(rows):
    """Every report as a plain table. find.js adds the filters, so it works the same without JavaScript."""
    body = "".join(
        f'<tr data-about="{esc(r["about"])}" data-gives="{esc(r["gives"])}" data-on="{esc(r["on"])}" data-needs="{esc(r["needs"])}" data-title="{esc(r["title"])}">'
        f'<td><a href="{r["url"]}">{esc(r["question"])}</a></td><td>{r["kind"]}<br><code>{esc(r["command"].rpartition("/")[2])}</code></td><td>{esc(r["gives"])}</td>'
        f'<td>{"Local or BigQuery" if r["on"] == BOTH else esc(r["on"])}</td><td>{esc(r["needs"])}</td></tr>' for r in rows)
    made = ("<table><thead><tr><th>Question</th><th>Run</th><th>Gives you</th><th>Runs on</th><th>Needs</th></tr></thead>"
            f"<tbody>{body}</tbody></table>")
    return f'<div class="scroll finder">{layout.labelled(made)}</div>'


def facts(entry):
    """The line at the top of a report's own page."""
    return (f'<p class="facts"><span><b>Runs on</b> {esc(entry["on"])}</span> <span><b>Gives you</b> {esc(entry["gives"].lower())}</span> '
            f'<span><b>Needs</b> {esc(entry["needs"].lower())}</span></p>')


def commands(rows):
    """The reports and commands that have no page of their own, so a search for a question or a report's name finds them."""
    return [{"u": r["url"], "k": r["kind"], "t": r["question"], "d": "python3 -m toolkit.run " + r["command"], "h": [], "w": r["about"].lower(),
             "n": r["name"].split()[0]} for r in rows if r["kind"] in ("Report", "Command")]


def index_entry(url, kind, title, description, content):
    """What the search box knows about a page: its title, headings with their addresses and each different word once."""
    text = re.sub(r"<(style|script|svg).*?</\1>", " ", content, flags=re.S)
    plain = html.unescape(re.sub(r"<[^>]+>", " ", text)).lower()
    words = sorted({word for word in re.findall(r"[a-z][a-z0-9_]+|\b\d{2,4}\b", plain)} | {part for word in re.findall(r"[a-z0-9_]+_[a-z0-9_]+", plain) for part in word.split("_") if len(part) > 2})
    heads = [[anchor, layout.plain(head)] for anchor, head in re.findall(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', content, re.S)
             if not anchor.startswith("related")]           # a list of links is never the answer
    return {"u": url, "k": kind, "t": title, "d": description, "h": heads, "w": " ".join(words)}
