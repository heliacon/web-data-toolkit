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
# What people type for a page or report that calls it something else. The key is a report's name or the end of an address.
ALSO = {"near_page_one": ["page 2", "page two", "second page", "low hanging fruit", "striking distance", "quick wins"],
        "guides/seo-quick-wins-search-console": ["low hanging fruit", "quick wins", "striking distance", "page 2", "second page"],
        "ctr_gap": ["low ctr"],
        "tools/search-console-csv-analyser": [*(NO_CLICKS := ["queries with no clicks", "searches keywords with zero clicks", "queries searches keywords without clicks", "impressions but no zero clicks"]),
                                             "low hanging fruit", "striking distance", "page 2", *(EXPORT := ["csv", "zip", "analyse a search console export", "upload a csv zip file"])],
        "movers": ["lost clicks", "queries searches keywords pages that lost clicks", "queries pages that gained clicks"],
        "reports/site-query-movers": ["lost clicks", "queries searches keywords that lost clicks", "queries that gained clicks"], "reports/url-page-movers": ["lost clicks", "pages that lost clicks", "pages that gained clicks"],
        "analytics_compare": [*(GA4 := ["search console vs ga4", "gsc vs ga4", "google analytics vs search console", "clicks vs sessions"])], "guides/search-console-vs-google-analytics": GA4,
        "reports/url-shared-queries": ["keyword cannibalisation"],
        "playbooks/diagnose": ["is this change real", "is the drop real", "when did it start"], "playbooks/traffic-change": ["why did clicks drop", "why did my organic search traffic drop", "why did clicks go up or down", "what happened last month"],
        "playbooks/update-impact": ["did a google update affect my site", "did the core update hit us"], "playbooks/yoy-health": ["is it seasonal", "against last year"],
        "playbooks/visibility": ["showing for fewer pages"], "playbooks/opportunities": ["quick wins", "most to gain"],
        "playbooks/explain-metrics": ["why do my numbers disagree", "position improved clicks fell"], "playbooks/content-audit": ["pages with no traffic", "update merge or leave alone"],
        "playbooks/migration": ["wrong redirects", "did our migration work"], "playbooks/monthly-report": ["how did we do last month", "client report"],
        "guides/seo-migration-traffic": ["redirects", "domain change", "replatform"], "wrong_page": ["wrong page ranking"]}
# What the finder offers next to the reports, because the browser does it and no report does: address, task and what people type for it.
TOOLS = [("tools/search-console-csv-analyser", "Queries with zero clicks, in the CSV analyser", NO_CLICKS), ("tools/search-console-csv-analyser", "Analyse a Search Console export", EXPORT)]
KINDS = {"playbooks": "Playbook", "reports": "Report", "commands": "Command", "sql": "SQL report"}


def runs_on(name, needs=""):
    """The extra pulls go into tables that only the local database has. Search appearance is only in the bulk export."""
    if name in ("appearance", "url_appearance_breakdown"):
        return BIGQUERY
    return LOCAL if "extra pull" in needs else BOTH


def entries(url_of, report_slug, sql_files, names):
    """One dict for each thing you can run: question, about, gives, needs, on, kind, command, url and the title of its page or guide."""
    data, out = json.loads((HERE / "finder.json").read_text(encoding="utf-8")), []
    paths = {pathlib.Path(path).stem: path for path in sql_files}
    for group, items in data.items():
        for name, (question, about, gives, *rest) in items.items():
            needs, page = (*rest, "", "")[:2]
            command, address = {"playbooks": (f"ask {name}", url_of("playbooks/" + name.replace("_", "-"))),
                                "reports": (f"run {name}" + {"segment_drill": " --segment <name>", "outlier_drivers": " --day <date>",
                                            **dict.fromkeys(("internal_links", "page_expected", "page_competing", "page_index"), " --page <url>"), "query_related": " --query <query>"}.get(name, ""), url_of(page)), "commands": (name, url_of(page)),
                                "sql": (paths.get(name, ""), url_of(report_slug(paths[name])) if name in paths else "")}[group]
            also = ALSO.get(name, ALSO.get(address.partition("/web-data-toolkit/")[2].strip("/"), []))
            out.append({"also": also, "name": name, "question": question, "about": about, "gives": gives, "needs": needs or "Just your data",
                        "on": runs_on(name, needs), "kind": KINDS[group], "command": command, "url": address,
                        "title": " ".join([names.get(report_slug(paths[name]) if name in paths else page if page.startswith("guides/") else "", ""), *also]).strip()})
    return out


def table(rows):
    """Every report as a plain table. find.js adds the filters, so it works the same without JavaScript."""
    body = "".join(
        f'<tr data-about="{esc(r["about"])}" data-gives="{esc(r["gives"])}" data-on="{esc(r["on"])}" data-needs="{esc(r["needs"])}" data-title="{esc(r["title"])}" data-also="{esc("|".join(r["also"]))}">'
        f'<td><a href="{r["url"]}">{esc(r["question"])}</a></td><td>{r["kind"]}<br><code>{esc(r["command"].rpartition("/")[2])}</code></td><td>{esc(r["gives"])}</td>'
        f'<td>{"Local or BigQuery" if r["on"] == BOTH else esc(r["on"])}</td><td>{esc(r["needs"])}</td></tr>' for r in rows)
    made = ("<table><thead><tr><th>Question</th><th>Run</th><th>Gives you</th><th>Runs on</th><th>Needs</th></tr></thead>"
            f"<tbody>{body}</tbody></table>")
    return f'<div class="scroll finder">{layout.labelled(made)}</div>'


def tools(url_of):
    """The browser tools the finder can offer. They're hidden until a search asks for one."""
    return '<ul class="finder-tools" hidden>' + "".join(f'<li data-also="{esc("|".join(also))}"><a href="{url_of(slug)}">{esc(task)}</a></li>' for slug, task, also in TOOLS) + "</ul>"


def facts(entry):
    """The line at the top of a report's own page."""
    return (f'<p class="facts"><span><b>Runs on</b> {esc(entry["on"])}</span> <span><b>Gives you</b> {esc(entry["gives"].lower())}</span> '
            f'<span><b>Needs</b> {esc(entry["needs"].lower())}</span></p>')


def commands(rows):
    """The reports and commands that have no page of their own, so a search for a question or a report's name finds them."""
    return [{"u": r["url"], "k": r["kind"], "t": r["question"], "d": "python3 -m toolkit.run " + r["command"], "h": [], "w": r["about"].lower(),
             "n": r["name"].split()[0]} for r in rows if r["kind"] in ("Report", "Command")]


def with_phrases(pages):
    """The search list with the phrases of ALSO on the pages they belong to. A key that fits no page is a mistake in ALSO."""
    left = set(ALSO)
    for page in pages:
        for key in [key for key in ALSO if page.get("n") == key or "/" in key and page["u"].endswith(f"/{key}/")]:
            page["a"] = ALSO[key]
            left.discard(key)
    if left:
        raise ValueError(f"no page for {sorted(left)} in ALSO")
    return pages


def index_entry(url, kind, title, description, content):
    """What the search box knows about a page: its title, headings with their addresses and each different word once."""
    text = re.sub(r"<(style|script|svg).*?</\1>", " ", content, flags=re.S)
    plain = html.unescape(re.sub(r"<[^>]+>", " ", text)).lower()
    words = sorted({word for word in re.findall(r"[a-z][a-z0-9_]+|\b\d{1,4}\b", plain)} | {part for word in re.findall(r"[a-z0-9_]+_[a-z0-9_]+", plain) for part in word.split("_") if len(part) > 2})
    heads = [[anchor, layout.plain(head)] for anchor, head in re.findall(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', content, re.S)
             if not anchor.startswith("related")]           # a list of links is never the answer
    return {"u": url, "k": kind, "t": title, "d": description, "h": heads, "w": " ".join(words)}
