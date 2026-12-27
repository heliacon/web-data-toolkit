"""Builds the documentation site from the repository: docs/, skills/, kb/, RUNBOOK.md, queries/ and the playbooks.

  python -m pip install -r site/requirements.txt
  python site/build.py [output folder, default _site]

Nothing is written twice. The SQL, its BigQuery version, the example results and the playbook findings all come from
the toolkit when the site is built, so a page cannot drift from the code. Titles and descriptions for search results
are in site/pages.json and site/reports.json. A link to a repository file becomes a link to its page, or to GitHub
when it has none. The build stops on a link that goes nowhere."""
import contextlib
import datetime as dt
import html
import io
import json
import pathlib
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from xml.sax.saxutils import escape as xml_escape

import markdown
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import SqlLexer

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from toolkit import demo, run  # noqa: E402
from toolkit.playbooks import PLAYBOOKS, QUESTIONS  # noqa: E402

MARKER = ".built-by-web-data-toolkit"                  # in the output folder: this script made it and may replace it
EXAMPLE_PATTERN = ("https://example.com/blog/%", "https://example.com/%")      # the demo site has no /blog/ pages
ORIGIN, BASE = "https://heliacon.github.io", "/web-data-toolkit/"
REPO = "https://github.com/heliacon/web-data-toolkit"
NAME = "Web Data Toolkit"
VERIFY = HERE / "google-site-verification.txt"       # optional: the content value of the Search Console meta tag
AUTHOR = {"@type": "Person", "@id": f"{ORIGIN}/#person", "name": "Pete Dainty", "url": f"{ORIGIN}/",
          "sameAs": ["https://orcid.org/0009-0009-1796-5064", "https://www.linkedin.com/in/petedainty/",
                     "https://medium.com/@petedainty", "https://github.com/heliacon"]}
FOLDERS = [("queries/site/", "Site-level reports"), ("queries/url/", "Page-level reports"), ("queries/bing/", "Bing reports")]
PLAYBOOK_TITLES = {
    "diagnose": ("Is this traffic change real?", "Test whether a change in Search Console clicks is real, then find where, when and how it happened."),
    "traffic_change": ("Why did clicks go up or down?", "Split a change in Search Console clicks into brand, segments, impressions, click rate, reach and odd days."),
    "update_impact": ("Did a Google update affect my site?", "Compare each Google update window with the days before it in your own Search Console data."),
    "yoy_health": ("How is search traffic against last year?", "Year over year Search Console analysis with matching weekdays, brand split and seasonality."),
    "visibility": ("Is my site showing for fewer searches?", "Measure the number of pages and queries your site shows for against the previous period and last year."),
}
PLAYBOOK_SEARCH_TITLES = {                             # the <title>: the h1 question alone does not name Search Console
    "diagnose": "Is this traffic change real? Test Search Console data",
    "traffic_change": "Why did Search Console clicks go up or down?",
    "update_impact": "Did a Google update affect my site? Search Console check",
    "yoy_health": "Year over year search traffic from Search Console data",
    "visibility": "Is my site showing for fewer searches? How to check",
}
FIRST_PUBLISHED = "2026-12-24"                         # no page is older than the site, whatever its source file says
GENERATED_TEXT = "2026-12-26"                          # change this when the text this script writes on report and playbook pages changes
TITLE_LIMIT = 60                                       # search results cut longer titles, so the site name goes first
GUIDES_FOR = [                                         # part of a report's name -> the guides its page links to
    (("compare", "movers", "new_lost"), ("guides/search-traffic-statistics", "guides/seo-traffic-diagnosis", "guides/search-console-data-anomalies")),
    (("trend",), ("guides/search-data-charts", "guides/search-console-data-anomalies")),
    (("discover", "search_type"), ("guides/discover-and-google-news-data",)),
]
PLAYBOOK_DATES = {"update_impact": ("2026-10-01", "2026-11-30"), "yoy_health": ("2026-09-01", "2026-11-30")}
esc = lambda s: html.escape(str(s), quote=True)


def slugify(text, _separator="-"):
    """The heading ids GitHub makes, so #links written for GitHub work here too."""
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def url_of(slug):
    return BASE + (slug + "/" if slug else "")


def report_slug(path):
    return "reports/" + pathlib.Path(path).stem.replace("_", "-")


def changed(*paths, since=FIRST_PUBLISHED):
    """The date the sources last changed, for the sitemap, and never before `since`."""
    out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", *paths], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return max(out, since) if out else dt.date.today().isoformat()


class Site:
    def __init__(self, out):
        self.out = pathlib.Path(out)
        self.nav = json.loads((HERE / "pages.json").read_text())
        self.reports = json.loads((HERE / "reports.json").read_text())
        self.urls = {src: url_of(slug) for _g, items in self.nav for src, slug, *_ in items}
        self.urls.update({p: url_of(report_slug(p)) for p in self.reports})
        self.urls.update({"README.md": url_of(""), "queries": url_of("reports"), "queries/site": url_of("reports"),
                          "queries/url": url_of("reports"), "queries/bing": url_of("reports")})
        self.names = {slug: title for _g, items in self.nav for _s, slug, _l, title, *_ in items}
        self.names.update({report_slug(p): t for p, (t, _d) in self.reports.items()})
        self.names.update({f"playbooks/{p.replace('_', '-')}": t for p, (t, _d) in PLAYBOOK_TITLES.items()})
        self.names.update({"reports": "SQL reports", "playbooks": "Playbooks"})
        self.made, self.links = [], []

    def related(self, slugs, heading="Related guides", anchor="related-guides"):
        return f'<h2 id="{anchor}">{heading}</h2><ul>' + "".join(
            f'<li><a href="{url_of(s)}">{esc(self.names[s])}</a></li>' for s in slugs) + "</ul>"

    # ---- links and Markdown

    def resolve(self, href, src):
        """A link written for the repository -> its address on the site, or on GitHub when the file has no page."""
        if re.match(r"[a-z]+:|/", href):
            return href
        path, _, anchor = href.partition("#")
        anchor = "#" + anchor if anchor else ""
        if not path:
            return anchor
        target = posixpath.normpath(posixpath.join(posixpath.dirname(src), path))
        if target in self.urls:
            return self.urls[target] + anchor
        if not (ROOT / target).exists():
            raise SystemExit(f"{src} links to {href}, which does not exist")
        return f"{REPO}/{'tree' if (ROOT / target).is_dir() else 'blob'}/main/{target}{anchor}"

    def body(self, text, src):
        text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
        text = re.sub(r"\A\s*# .*\n", "", text)                         # the page template writes the h1
        out = markdown.markdown(text, extensions=["tables", "fenced_code", "toc", "sane_lists"],
                                extension_configs={"toc": {"slugify": slugify}}, tab_length=3)
        out = re.sub(r'href="([^"]+)"', lambda m: f'href="{esc(self.resolve(html.unescape(m[1]), src))}"', out)
        # a bare address in the text becomes a link, except inside code and existing links
        out = re.sub(r"(<pre.*?</pre>|<code>.*?</code>|<a\b.*?</a>)|(https?://[^\s<>()]+[^\s<>().,;:])",
                     lambda m: m[1] or f'<a href="{m[2]}">{m[2]}</a>', out, flags=re.S)
        # a repository file named in the text links to its page
        out = re.sub(r"(?<!<pre>)(?<!\">)<code>([\w/-]+\.(?:sql|md))</code>",
                     lambda m: f'<a href="{self.urls[m[1]]}"><code>{m[1]}</code></a>' if m[1] in self.urls and m[1] != src else m[0], out)
        out = re.sub(r"<td>.*?</td>", lambda m: m[0].replace("\\|", "|"), out)      # GitHub's escape for a | inside a table
        return out.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")

    # ---- the page shell

    def sidebar(self, here):
        link = lambda slug, label: (f'<a href="{url_of(slug)}"' + (' aria-current="page"' if slug == here else "") + f">{esc(label)}</a>")
        groups = [(g, [link(slug, label) for _s, slug, label, *_ in items]) for g, items in self.nav]
        groups.insert(1, ("Analyse", [link("reports", "SQL reports"), link("playbooks", "Playbooks")]
                          + [link(f"playbooks/{p.replace('_', '-')}", PLAYBOOK_TITLES[p][0]) for p in PLAYBOOKS]))
        return "".join(f"<h2>{g}</h2><ul>{''.join(f'<li>{a}</li>' for a in links)}</ul>" for g, links in groups)

    def page(self, slug, title, description, content, sources, crumbs=(), home=False, source=None, schema=None, search_title=None,
             short=None, since=FIRST_PUBLISHED):
        """title is the h1. search_title replaces it in the <title>, short replaces it in the breadcrumb data."""
        assert len(search_title or title) <= 72, f"title too long: {search_title or title}"
        assert 50 <= len(description) <= 160, f"description length {len(description)}: {description}"
        address, date = ORIGIN + url_of(slug), changed(*sources, since=since)
        full = search_title or title
        if not home and len(f"{full} | {NAME}") <= TITLE_LIMIT:
            full = f"{full} | {NAME}"
        crumbs = [("", NAME), *crumbs]
        graph = [schema or {"@type": "TechArticle", "@id": address, "headline": title, "description": description, "url": address,
                            "dateModified": date, "inLanguage": "en-GB", "author": AUTHOR, "isPartOf": {"@id": f"{ORIGIN}{BASE}#site"}}]
        if not home:
            graph.append({"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": i, "name": n, "item": ORIGIN + url_of(s)}
                for i, (s, n) in enumerate([*crumbs, (slug, short or title)], 1)]})
        ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")
        verify = f'<meta name="google-site-verification" content="{esc(VERIFY.read_text().strip())}">' if VERIFY.exists() else ""
        trail = "" if home else ('<nav class="crumbs" aria-label="Breadcrumb">' + " / ".join(
            f'<a href="{url_of(s)}">{esc(n)}</a>' for s, n in crumbs) + "</nav>")
        foot = f'<p class="source"><a href="{REPO}/blob/main/{source}">This page on GitHub</a></p>' if source else ""
        self.write(slug, f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(full)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{address}">{verify}
<meta property="og:type" content="{'website' if home else 'article'}"><meta property="og:site_name" content="{NAME}">
<meta property="og:title" content="{esc(search_title or title)}"><meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{address}"><meta name="twitter:card" content="summary">
<link rel="icon" href="{BASE}icon.svg" type="image/svg+xml"><link rel="stylesheet" href="{BASE}style.css">
<script type="application/ld+json">{ld}</script></head>
<body><a class="skip" href="#main">Skip to content</a>
<header><a class="brand" href="{BASE}">{NAME}</a><nav aria-label="Main"><a href="{url_of('quick-start')}">Quick start</a>
<a href="{url_of('reports')}">SQL reports</a><a href="{url_of('playbooks')}">Playbooks</a><a href="{REPO}">GitHub</a></nav></header>
<div class="frame"><details class="menu"><summary>All pages</summary><nav aria-label="All pages">{self.sidebar(slug)}</nav></details>
<nav class="side" aria-label="Documentation">{self.sidebar(slug)}</nav>
<main id="main">{trail}<h1>{esc(title)}</h1>
{content}
{foot}</main></div>
<footer><p>{NAME} is open source under the MIT licence. Created and maintained by <a rel="author" href="https://www.linkedin.com/in/petedainty/">Pete Dainty</a>. <a href="{ORIGIN}/">More projects</a>.</p></footer>
<script src="{BASE}copy.js" defer></script></body></html>
""")
        self.made.append((address, date))

    def write(self, slug, text):
        path = self.out / slug / "index.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    # ---- the pages

    def docs(self):
        for group, items in self.nav:
            for src, slug, _label, title, description, *related in items:
                lead = note = ""
                if group == "Guides":
                    lead = f'<p class="lead">{esc(description)}</p>'
                if src.startswith("skills/"):
                    note = (f'<p class="note">Coding agents can load this page as a skill: '
                            f'<a href="{REPO}/tree/main/skills/{src.split("/")[1]}"><code>{src.split("/")[1]}</code></a>.</p>')
                content = lead + self.body((ROOT / src).read_text(encoding="utf-8"), src)
                if related:
                    content += self.related(related[0], "Related pages", "related-pages")
                self.page(slug, title, description, content + note, [src], source=src)

    def sql_reports(self, cfg):
        found = {str(p.relative_to(ROOT)) for p in (ROOT / "queries").rglob("*.sql")}
        if found != set(self.reports):
            raise SystemExit(f"site/reports.json and queries/ differ: {sorted(found ^ set(self.reports))}")
        for path, (title, description) in self.reports.items():
            self.sql_report(path, title, description, cfg)
        rows = ""
        for folder, name in FOLDERS:
            rows += f'<h2 id="{slugify(name)}">{name}</h2><div class="scroll"><table><thead><tr><th>Report</th><th>What it shows</th></tr></thead><tbody>'
            rows += "".join(f'<tr><td><a href="{self.urls[p]}">{esc(t)}</a></td><td>{esc(notes(p)[0])}</td></tr>'
                            for p, (t, _d) in self.reports.items() if p.startswith(folder)) + "</tbody></table></div>"
        self.page("reports", "SQL reports for Google Search Console",
                  f"{len(self.reports)} ready to run SQL reports for Search Console data, for a local SQLite database, the BigQuery bulk export or both.",
                  "<p>The Google reports run on a local SQLite copy of your Search Console data and on the BigQuery bulk export. "
                  "The search appearance report runs on BigQuery only. The Bing reports run on SQLite only. Every page has the SQL, how to run it and what to watch for.</p>" + rows, ["queries"])

    def sql_report(self, path, title, description, cfg):
        raw = (ROOT / path).read_text(encoding="utf-8")
        lead, *rest = notes(path)
        bing, bq_only = path.startswith("queries/bing/"), "url_appearance" in path
        table = re.search(r"\b((?:searchdata|bing)_\w+)", run.strip_comments(raw))[1]
        code = lambda sql: highlight(sql.strip() + "\n", SqlLexer(), HtmlFormatter(cssclass="code"))
        out = [f'<p class="lead">{esc(lead)}</p>']
        if not bq_only:
            plain = re.sub(r"(?m)^--.*\n", "", raw)
            out.append(f'<h2 id="sqlite">SQL for SQLite</h2>{code(plain)}'
                       "<p>This runs on the local database that the pull scripts make. Change the property and the dates, then run it:</p>"
                       f"<pre><code>sqlite3 GSC-setup/gsc.db &lt; {path}</code></pre>")
        if not bing:
            bq = run.translate(raw, {**cfg, "project": "your-project", "dataset": "searchconsole"}, "bigquery")
            out.append(f'<h2 id="bigquery">SQL for BigQuery</h2>{code(bq)}'
                       "<p>This runs on the Search Console bulk export. Replace <code>your-project</code>" + (", the property" if "site_url" in raw else "") + " and the dates. "
                       "Keep the <code>data_date</code> filter: the tables are partitioned by date, so it limits what the query reads and costs.</p>")
        if not bing and not bq_only:
            out.append(self.example(raw, cfg))
        watch = [*rest]
        if table.startswith("searchdata_site"):
            watch.append("It reads the site table, where Google counts by property. Do not add its impressions to figures from the page table.")
        if table.startswith("searchdata_url"):
            watch.append("It reads the page table, where Google counts by URL. Its impressions can be higher than the site totals.")
        if "position" in raw and not bing and "+1" in raw:
            watch.append("The export stores positions from 0, so the SQL adds 1 to give the average position that Search Console shows.")
        items = [esc(w) for w in watch]
        if not bing:
            items.append(f'The interface, the API and the export can give different totals. See <a href="{url_of("guides/ui-api-bigquery-differences")}">'
                         "why the numbers differ</a>.")
        out.append('<h2 id="notes">What to watch for</h2><ul>' + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
        near = [p for p in self.reports if p != path and pathlib.Path(p).parent == pathlib.Path(path).parent][:6]
        twin = re.sub(r"/(site|url)/", lambda m: "/url/" if m[1] == "site" else "/site/", path).replace("/site_", "/@_").replace("/url_", "/site_").replace("/@_", "/url_")
        if twin in self.reports and twin not in near:
            near.insert(0, twin)
        out.append('<h2 id="related">Related reports</h2><ul>' + "".join(
            f'<li><a href="{self.urls[p]}">{esc(self.reports[p][0])}</a></li>' for p in near)
            + f'<li><a href="{url_of("questions")}">Which report answers which question</a></li></ul>')
        if not bing:
            guides = next((g for names, g in GUIDES_FOR if any(n in path for n in names)), ("guides/search-console-data", "guides/analysis-mistakes"))
            out.append(self.related([*guides, "glossary"]))
        heading = f"{title}: {'Bing Webmaster Tools SQL' if bing else 'Search Console SQL'}"
        longer = f"{heading} for BigQuery"
        self.page(report_slug(path), heading, description, "\n".join(out), [path], crumbs=[("reports", "SQL reports")], source=path,
                  search_title=longer if not bing and len(longer) <= TITLE_LIMIT else heading, short=title, since=GENERATED_TEXT)

    def example(self, raw, cfg):
        """The report's own output on the made-up demo data, or nothing when that data has no row for it."""
        rows, _ = run.run_sqlite(run.translate(raw, cfg, "sqlite", ["=".join(EXAMPLE_PATTERN)]), cfg)
        if not rows:
            return ""
        cells = lambda tag, values: "<tr>" + "".join(f"<{tag}>{esc('' if v is None else v)}</{tag}>" for v in values) + "</tr>"
        other = f" It uses the URL pattern <code>{EXAMPLE_PATTERN[1]}</code>, because the demo site has no /blog/ pages." if EXAMPLE_PATTERN[0] in raw else ""
        more = f" It has {len(rows)} rows. These are the first 5." if len(rows) > 5 else ""
        return ('<h2 id="example">Example result</h2><p>From the toolkit&#x27;s demo data, which is made up.' + other + more + "</p>"
                f'<div class="scroll"><table class="data"><thead>{cells("th", rows[0])}</thead><tbody>'
                + "".join(cells("td", r.values()) for r in rows[:5]) + "</tbody></table></div>")

    def playbooks(self, config_path, tmp):
        listing = ""
        for name, text in PLAYBOOKS.items():
            title, description = PLAYBOOK_TITLES[name]
            start, end = PLAYBOOK_DATES.get(name, ("2026-11-03", "2026-11-30"))
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                run.main(["ask", name, "--start", start, "--end", end, "--config", str(config_path), "--out", str(tmp / "runs")])
            found = re.sub(r"\n## Runs\b.*", "", buffer.getvalue(), flags=re.S)       # the run folders are temporary
            found = re.sub(r"\n +_source: (.*?)_ *(?=\n|$)", r" <small>Report: \1</small>", found)
            if str(tmp) in found:
                raise SystemExit(f"{name}: a temporary path is in the findings")
            found = self.body(found, "toolkit/playbooks.py").replace("<h2", "<h3").replace("</h2>", "</h3>").replace('id="limits"', 'id="example-limits"')
            slug = f"playbooks/{name.replace('_', '-')}"
            content = (f'<p class="lead">{esc(description)}</p><p>{esc(re.sub(r"^[^?]*[?] (?=[A-Z])", "", text))}</p><h2 id="run">Run it</h2><pre><code>python3 -m toolkit.run ask {name} \\\n'
                       f"  --start {start} --end {end}</code></pre><p>It runs on the local database, or on the BigQuery export "
                       'when the config says so. The <a href="' + url_of("quick-start") + '">quick start</a> sets it up.</p>'
                       '<h2 id="asks">Questions it answers</h2><ul>' + "".join(f"<li>{esc(q[0].upper() + q[1:])}?</li>" for q in QUESTIONS[name])
                       + '</ul><h2 id="example">Example findings</h2><p>From the toolkit&#x27;s demo data, which is made up. Each finding '
                       f'names the report it came from.</p><div class="findings">{found}</div>\n'
                       + self.related(["guides/seo-traffic-diagnosis", "guides/search-traffic-statistics", "guides/analysis-mistakes", "glossary"]))
            self.page(slug, title, description, content, ["toolkit/playbooks.py"], crumbs=[("playbooks", "Playbooks")], source="toolkit/playbooks.py",
                      search_title=PLAYBOOK_SEARCH_TITLES[name], since=GENERATED_TEXT)
            listing += f'<tr><td><a href="{url_of(slug)}">{esc(title)}</a></td><td><code>{name}</code></td><td>{esc(description)}</td></tr>'
        self.page("playbooks", "Playbooks for Search Console analysis",
                  "Five fixed analyses of Search Console data. The same question runs the same reports and gives the same findings each time.",
                  "<p>A playbook maps a question to a fixed sequence of reports and fixed logic. The result is a list of findings "
                  'with their numbers, their sources and their limits.</p><div class="scroll"><table><thead><tr><th>Question</th><th>Playbook</th>'
                  f"<th>What it does</th></tr></thead><tbody>{listing}</tbody></table></div>", ["toolkit/playbooks.py"])

    def home(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        prompt = re.search(r"paste this:\n\n```\n(.*?)```", readme, re.S)[1]
        text = (HERE / "home.md").read_text(encoding="utf-8").replace("{{install_prompt}}", prompt.strip()).replace(
            "{{report_count}}", str(len(self.reports)))
        description = ("Open source toolkit for Google Search Console data: pull it into SQLite or use the BigQuery export, "
                       "then run ready-made SQL reports.")
        self.page("", "Web Data Toolkit for Google Search Console", description, self.body(text, "README.md"), ["README.md", "site"], home=True, schema={
            "@type": "SoftwareSourceCode", "@id": f"{ORIGIN}{BASE}#software", "name": NAME, "description": description,
            "url": ORIGIN + BASE, "codeRepository": REPO, "programmingLanguage": ["Python", "SQL"], "license": "https://opensource.org/license/mit",
            "author": AUTHOR, "isPartOf": {"@type": "WebSite", "@id": f"{ORIGIN}{BASE}#site", "name": NAME, "url": ORIGIN + BASE}})

    def finish(self):
        for name in ("style.css", "copy.js", "icon.svg"):
            shutil.copy(HERE / name, self.out / name)
        formatter = HtmlFormatter(cssclass="code", style="default")
        dark = HtmlFormatter(cssclass="code", style="github-dark")
        with open(self.out / "style.css", "a") as f:
            f.write(formatter.get_style_defs(".code") + "\n@media (prefers-color-scheme:dark){" + dark.get_style_defs(".code") + "}\n"
                    ".code,.code pre{background:var(--sunk)!important}\n")
        (self.out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{xml_escape(u)}</loc><lastmod>{d}</lastmod></url>\n" for u, d in sorted(self.made)) + "</urlset>\n")
        (self.out / "404.html").write_text(f'<!doctype html><html lang="en-GB"><meta charset="utf-8"><meta name="robots" content="noindex">'
            f'<title>Page not found</title><link rel="stylesheet" href="{BASE}style.css"><main id="main"><h1>Page not found</h1>'
            f'<p><a href="{BASE}">Go to the {NAME} home page</a>.</p></main></html>')
        self.check()

    def check(self):
        """Every internal link must reach a page, and every #anchor an id on it."""
        pages = {("/" + str(p.parent.relative_to(self.out)) + "/").replace("/./", "/"): p.read_text() for p in self.out.rglob("index.html")}
        ids = {u: set(re.findall(r'\bid="([^"]+)"', t)) for u, t in pages.items()}
        bad = []
        for u, text in pages.items():
            for href in map(html.unescape, re.findall(r'<a\b[^>]*href="([^"]+)"', text)):
                if href.startswith(("http", "mailto:")):
                    continue
                path, _, anchor = href.partition("#")
                target = "/" + path[len(BASE):] if path else u
                if target not in pages or (anchor and anchor not in ids[target]):
                    bad.append(f"{u} -> {href}")
        if bad:
            raise SystemExit("links that go nowhere:\n" + "\n".join(sorted(set(bad))))


def notes(path):
    """The comment block of a report as sentences. The lines on changing it for BigQuery are left out: the page has that version."""
    head = " ".join(l[2:].strip() for l in (ROOT / path).read_text(encoding="utf-8").splitlines() if l.startswith("--"))
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", head)
    return [p for p in parts if not p.startswith("For BigQuery, change")]


def main(out="_site"):
    out = pathlib.Path(out).resolve()
    if out.exists():
        if not (out / MARKER).exists() or (out / ".git").exists():
            raise SystemExit(f"{out} exists and was not made by this script")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / MARKER).write_text("")
    (out / ".nojekyll").write_text("")
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t).resolve()
        demo.make_history(tmp / "demo.db")
        cfg = demo.demo_config(tmp / "demo.db")
        (tmp / "config.json").write_text(json.dumps(cfg))
        site = Site(out)
        site.home(); site.docs(); site.sql_reports(cfg); site.playbooks(tmp / "config.json", tmp)
        site.finish()
    print(f"{len(site.made)} pages in {out}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
