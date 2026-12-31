"""The report finder on /reports/ and the index behind the search box.

finder.json says, for each report, the question it answers, what it's about, what it gives you and what it needs."""
import html
import json
import pathlib
import re
import urllib.parse

import layout

HERE = pathlib.Path(__file__).resolve().parent
esc = lambda text: html.escape(str(text), quote=True)
INPUTS_ONLY = {"daily_both", "daily_segments"}          # these only feed other reports
BOTH, LOCAL, BIGQUERY = "Local database or BigQuery", "Local database", "BigQuery"
# What people type for a page or report that calls it something else. The key is a report's name or the end of an address. The words before a colon have to be typed
# together and in that order, and the ones after it can be there or not. Without a colon any two of the words will do, so only use that where no two of them mean something else.
# A test needs pages that were left alone. Without them "impact" compares before and after, so a question about titles gets both and each says which it is.
TESTS = ["paired tests:", "paired testing:", *(f"{kind} {word}: seo google search console page pages title titles" for kind in ("ab", "split") for word in ("testing", "tests"))]
TITLES = [f"{words}: work worked seo google page pages ctr clicks" for words in ("title changes", "title tag changes", "changing titles", "changed titles")]
ALSO = {"test <name>": [*TESTS, *TITLES], "test new --kind <kind>": TESTS, "impact": TITLES, "guides/seo-ab-testing-search-console": [*TESTS, *TITLES], "guides/search-traffic-statistics": ["paired tests:", "paired testing:"],
        "near_page_one": ["page 2", "page two", "second page", "low hanging fruit", "striking distance", "quick wins"],
        "guides/seo-quick-wins-search-console": ["low hanging fruit", "quick wins", "striking distance", "page 2", "second page"],
        "ctr_gap": ["low ctr: find pages page improve fix"],
        "tools/search-console-csv-analyser": [*(NO_CLICKS := ["no clicks: queries searches keywords pages impressions"]),
                                             "low hanging fruit", "striking distance", "page 2", *(EXPORT := ["csv: analyse analyser search console export upload file tool", "zip: analyse search console export upload file", "export: analyse search console", "analyse search console: data", "analyse search:", "download csv:"])],
        "movers": ["lost clicks: queries searches keywords pages", "gained clicks: queries searches keywords pages"],
        "reports/site-query-movers": ["lost clicks: queries searches keywords", "gained clicks: queries searches keywords"], "reports/url-page-movers": ["lost clicks: pages", "gained clicks: pages"],
        "analytics_compare": [*(GA4 := ["ga4: search console gsc google", "analytics: google search console gsc", "clicks sessions"])], "guides/search-console-vs-google-analytics": GA4,
        "reports/url-shared-queries": ["keyword cannibalisation"],
        "playbooks/diagnose": ["is this change real", "is the drop real", "when did it start"], "playbooks/traffic-change": ["clicks drop:", "drop clicks:", "traffic drop: organic search google seo", "search traffic drop:", "drop traffic: organic search google", "clicks go up down", "what happened last month"],
        "playbooks/update-impact": ["google update: affect hit site us", "core update: google affect hit site us"], "playbooks/yoy-health": ["is it seasonal", "against last year"],
        "playbooks/visibility": ["showing for fewer pages"], "playbooks/opportunities": ["quick wins", "most to gain"],
        "playbooks/explain-metrics": ["why do my numbers disagree", "position improved clicks fell"], "playbooks/content-audit": ["no traffic: pages", "pages no clicks:", "update merge or leave alone"],
        "playbooks/migration": ["wrong redirects", "did our migration work"], "playbooks/monthly-report": ["how did we do last month", "client report"],
        "guides/seo-migration-traffic": ["redirects", "domain change", "replatform"], "wrong_page": ["wrong page: ranking"],
        "reports/site-top-queries": ["queries clicks:", "top queries:"], "reports/site-new-lost-queries": ["lost queries: new", "new queries:"], "reports/url-new-lost-pages": ["lost pages: new"],
        "index_status": ["not indexed: pages google", *(INDEXED := ["indexed: check if page pages url google see", "url inspection: api check google"])], "page_index": INDEXED, "index_changes": [], "sitemap_gaps": [],          # these two share the guide below and don't answer it
        "guides/index-status-url-inspection-api": ["not indexed: pages google", *INDEXED],
        "tools/seo-calculators": [*(CALCULATORS := ["calculator: seo", "calculators: seo"]), *(CTR := ["ctr calculator: seo google expected position", "ctr calculators: seo", "calculator ctr: position"]), *(REGEX := ["regex: builder brand tool generator search console google"])], "tools/search-console-file-tools": (FILES := ["content decay tool:", "migration tool:", "seasonal tool:", "traffic drop tool:", "file tools:"])}
# What the finder offers next to the reports, because the browser does it and no report does: address, task and what people type for it.
TOOLS = [("tools/search-console-csv-analyser", "Queries or pages with zero clicks, in the CSV analyser", NO_CLICKS), ("tools/search-console-csv-analyser", "Analyse a Search Console export", EXPORT),
         ("tools/seo-calculators", "Calculators for Search Console data", CALCULATORS),
         ("tools/seo-calculators#ctr-by-position", "Compare your CTR with what the position usually gets", CTR), ("tools/seo-calculators#regex-for-search-console", "Build a regex for Search Console", REGEX), ("tools/search-console-file-tools", "Check a traffic drop, content decay, seasons or a migration from files", FILES)]
LISTED = {"Playbook": ("list-playbooks", "Playbooks"), "Report": ("list-reports", "Reports"), "Command": ("list-commands", "Commands"), "SQL report": ("list-sql", "SQL")}
KINDS = {"playbooks": "Playbook", "reports": "Report", "commands": "Command", "sql": "SQL report"}


def runs_on(name, needs=""):
    """The extra pulls go into tables that only the local database has. Search appearance is only in the bulk export."""
    if name in ("appearance", "url_appearance_breakdown"):
        return BIGQUERY
    return LOCAL if "extra pull" in needs else BOTH


def slugify(text):
    """The heading ids GitHub makes, so #links written for GitHub work here too."""
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def entries(url_of, report_slug, sql_files, names):
    """One dict for each thing you can run: question, about, gives, needs, on, kind, command, url and the title of its page or guide."""
    data, out = json.loads((HERE / "finder.json").read_text(encoding="utf-8")), []
    paths = {pathlib.Path(path).stem: path for path in sql_files}
    for group, items in data.items():
        for name, (question, about, gives, *rest) in items.items():
            needs, page = (*rest, "", "")[:2]
            page = "questions#" + slugify(about) if page == "questions" else page          # that page has a section for each subject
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
    starts = {kind: next(row for row in rows if row["kind"] == kind) for kind in LISTED}
    anchor = lambda row: f' id="{LISTED[row["kind"]][0]}"' if row is starts[row["kind"]] else ""
    body = "".join(
        f'<tr data-about="{esc(r["about"])}"{anchor(r)} data-kind="{r["kind"]}" data-gives="{esc(r["gives"])}" data-on="{esc(r["on"])}" data-needs="{esc(r["needs"])}" data-title="{esc(r["title"])}" data-also="{esc("|".join(r["also"]))}">'
        f'<td><a href="{r["url"]}">{esc(r["question"])}</a></td><td>{r["kind"]}<br><code>{esc(r["command"].rpartition("/")[2])}</code></td><td>{esc(r["gives"])}</td>'
        f'<td>{"Local or BigQuery" if r["on"] == BOTH else esc(r["on"])}</td><td>{esc(r["needs"])}</td></tr>' for r in rows)
    made = ("<table><thead><tr><th>Question</th><th>Run</th><th>Gives you</th><th>Runs on</th><th>Needs</th></tr></thead>"
            f"<tbody>{body}</tbody></table>")
    return f'<div class="scroll finder">{layout.labelled(made)}</div>'


def jump(rows):
    """Links to the first of each kind, with how many there are. find.js keeps the numbers right when there's a search or a filter."""
    return '<nav class="jump" aria-label="Jump to"><b>Jump to</b> ' + " ".join(
        f'<a href="#{anchor}" data-kind="{kind}">{label} <span>{sum(row["kind"] == kind for row in rows)}</span></a>' for kind, (anchor, label) in LISTED.items()) + "</nav>"


def opens(rows, state):
    """Whether what comes after # in a link to the finder is a filter that finds something."""
    try:
        asked = urllib.parse.parse_qsl(state, strict_parsing=True)
    except ValueError:
        return False
    return all(key in ("about", "gives", "on", "needs") for key, _value in asked) and any(all(value in row[key] if key == "on" else row[key] == value for key, value in asked) for row in rows)


def counts(rows):
    """What the list holds, counted by kind, so that a playbook or an SQL file isn't called a report of the toolkit."""
    held = [sum(row["kind"] == kind for row in rows) for kind in KINDS.values()]
    return "{} playbooks, {} toolkit reports, {} other commands and {} SQL files".format(*held)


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
        # Several reports can share a guide's address, so a report that has phrases of its own doesn't get the guide's.
        command = page["d"].partition("toolkit.run ")[2]          # "test <name>" and "test new" share a first word
        for key in [command] if command in ALSO else [page["n"]] if page.get("n") in ALSO else [key for key in ALSO if "/" in key and page["u"].endswith(f"/{key}/")]:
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
