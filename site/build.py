"""Builds the documentation site from the repository: docs/, skills/, kb/, RUNBOOK.md, queries/ and the playbooks.

  python -m pip install -r site/requirements.txt
  python site/build.py [output folder, default _site]

Nothing is written twice. The SQL, its BigQuery version, the example results and the playbook findings all come from
the toolkit when the site is built, so a page cannot drift from the code. Titles and descriptions for search results
are in site/pages.json and site/reports.json. A link to a repository file becomes a link to its page, or to GitHub
when it has none. The build stops on a link that goes nowhere."""
import contextlib
import functools
import datetime as dt
import html
import io
import itertools
import json
import pathlib
import posixpath
import re
import shutil
import sqlite3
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
sys.path[:0] = [str(ROOT), str(HERE)]
import figures  # noqa: E402
import finder  # noqa: E402
import layout  # noqa: E402
import showcase  # noqa: E402
from toolkit.colours import fill  # noqa: E402
from toolkit.files import read_csv  # noqa: E402
from toolkit.charts import chart_for  # noqa: E402
from toolkit import demo, fetch, monthly, run  # noqa: E402
from toolkit.mcp_server import VERSION  # noqa: E402
from toolkit.playbooks import PLAYBOOKS  # noqa: E402

MARKER = ".built-by-web-data-toolkit"                  # in the output folder: this script made it and may replace it
EXAMPLE_PATTERN = ("https://example.com/blog/%", f"https://{showcase.HOST}/guides/%")      # the example shop has guides where the SQL says /blog/
ORIGIN, BASE = "https://heliacon.github.io", "/web-data-toolkit/"
REPO = "https://github.com/heliacon/web-data-toolkit"
NAME = "Web Data Toolkit"
VERIFY = HERE / "google-site-verification.txt"       # optional: the content value of the Search Console meta tag
HOME = "https://heliacon.com/"                       # the ids below are the ones heliacon.com uses for the same person, publisher and software
PROFILE, PROJECT = f"{HOME}pete-dainty/", f"{HOME}work/web-data-toolkit/"
AUTHOR = {"@type": "Person", "@id": f"{HOME}#pete-dainty", "name": "Pete Dainty", "url": PROFILE,
          "sameAs": ["https://orcid.org/0009-0009-1796-5064", "https://www.linkedin.com/in/petedainty/",
                     "https://medium.com/@petedainty", "https://github.com/heliacon", f"{ORIGIN}/"]}
PUBLISHER = {"@type": "Organization", "@id": f"{HOME}#organization", "name": "Heliacon", "url": HOME}
SOFTWARE, SITE = {"@id": f"{PROJECT}#project"}, {"@id": f"{ORIGIN}{BASE}#site"}
MEDIUM = "https://medium.com/@petedainty"
ARTICLES = {"buffet": ("The SQL buffet for Search Console", f"{MEDIUM}/welcome-to-my-free-all-you-can-eat-sql-buffet-for-google-search-console-4e4ee981d1d5"),
            "ways": ("Three ways to connect AI agents to Search Console", f"{MEDIUM}/three-ways-to-give-your-ai-agent-google-search-console-data-5b25c04136e7")}
EXAMPLE = "example-dashboard/shop.html"
TOOLS_MENU = [("tools/search-console-csv-analyser", "Analyser"), ("tools/seo-calculators", "Calculators"), ("tools/search-console-file-tools", "File tools")]
FOLDERS = [("queries/site/", "Site-level reports"), ("queries/url/", "Page-level reports")]
PLAYBOOK_TITLES = {                                    # h1, description
    "diagnose": ("Was the change larger than usual?", "Test a change in Search Console clicks against the usual ups and downs, then find out where and when it happened."),
    "traffic_change": ("What contributed to the change in clicks?", "Find out which pages and searches changed and whether it came from impressions, click rate, search positions or one odd day."),
    "update_impact": ("What changed during a Google update?", "See what moved during each Google update and whether it was already moving before it."),
    "yoy_health": ("How is search traffic against last year?", "Compare your search traffic with the same weekdays last year, by brand and by page group."),
    "visibility": ("Is my site showing for fewer searches?", "Count the pages and queries you show up for against the previous period and last year."),
    "opportunities": ("Which pages should I work on first?", "Get one list of pages with the most clicks to gain, the searches behind each one and what to check next."),
    "explain_metrics": ("Why did impressions rise while clicks fell?", "Find out why your clicks, impressions, CTR and position disagree, with the evidence for and against each explanation."),
    "content_audit": ("What should I do with each of my pages?", "Sort every page into groups such as protect, refresh, improve and consolidate, with the reason for each one."),
    "migration": ("Did my site migration keep its traffic?", "Follow every old address to its new one and see what each page kept, when it came back and where Google went from the old address."),
    "monthly_report": ("What goes in this month's SEO report?", "Get a month's clicks against the days before and last year, the winners and losers, what happened and what to look at next."),
}
PLAYBOOK_CHART = {                                     # report, caption
    "diagnose": ("daily_both", "Each day against the same day in the period before. 20 October was so big that it lifts the average for a week, which is the tall yellow block."),
    "traffic_change": ("contribution", "Clicks per day before, the change in each page group and clicks per day now."),
    "update_impact": ("weekly", "Clicks per day by week, with the weeks that had a Google update shaded."),
    "yoy_health": ("seasonality", "The same weeks in each year. It's flat until November, so only this year drops."),
    "visibility": ("reach", "How many different pages and queries got impressions, before and now."),
    "opportunities": ("near_page_one", "Queries just off page one and the clicks they'd bring around position 8 with the impressions they have now."),
    "explain_metrics": ("query_cohorts", "Where the change in clicks came from. The new searches brought a few and the ones the site already had lost far more."),
    "content_audit": ("audit_pages", "How many pages are in each group."),
    "migration": ("moved_weeks", "Clicks a day after the move against the days before it, for the moved pages and the rest of the site."),
    "monthly_report": ("contribution", "Clicks a day in the days before, the change in each page group and clicks a day in November."),
}
# What the page says: what it does, then what it needs or leaves out. The strings in toolkit/playbooks.py are for routing an agent, not for reading.
# A link is written as [text](address on the site).
PLAYBOOK_TEXT = {
    "diagnose": ("Compare the change with the usual differences between days, then find out when it began and which page groups moved.",
                 "You need at least 7 days in each period. For brand searches and how many pages and searches you show up for, use [traffic change](playbooks/traffic-change) as well."),
    "traffic_change": ("Split the change into impressions and click rate, then look at the page groups, brand searches and odd days behind it.",
                       "It doesn't test whether the change is larger than usual. [Diagnose](playbooks/diagnose) does that."),
    "update_impact": ("Compare each Google update with the days just before it, for each page group and your top pages, and check whether they were already moving.",
                      "Start your dates a few weeks before the update. Anything else that changed in the same weeks looks the same, so the dates can't show that the update was the cause. "
                      "To see how much came back later, use the [recovery guide](guides/google-update-recovery)."),
    "yoy_health": ("Compare clicks with the same weekdays 364 days earlier. You get the result by month, brand searches and page group.",
                   "You need three years of data before it can tell you anything about seasonality."),
    "visibility": ("Count the pages and the named searches that got impressions in each page group and compare them with the period before and last year.",
                   "Searches that Google doesn't name can't be counted, so a change in how many it names changes this count too. [Check how many are missing](guides/anonymised-queries)."),
    "opportunities": ("Put your pages in order by the clicks a month each one could gain, with the searches behind it and the reason.",
                      "Use the latest 28 days. It doesn't know what a page earns or how much work it takes, so check those before you choose. The estimates for one page can't be added up. [How the estimates are worked out](guides/seo-quick-wins-search-console)."),
    "explain_metrics": ("Follow the searches you had in both periods and keep the new and lost ones apart, then see how many clicks came from each.",
                        "It can only follow searches that Google names."),
    "content_audit": ("Put every page in a group such as protect, refresh or consolidate, with the reason for each one.",
                      "No data isn't a reason to remove a page. [How to do a content audit](guides/content-audit-search-console) has what each group means."),
    "migration": ("Add up the clicks of each old and new address and compare them with the days before the move, next to the pages that didn't move.",
                  "The two are counted together because Google can show both for a while. "
                  "It doesn't follow redirects. Once you've [asked Google about the old addresses](guides/seo-migration-traffic#check-the-redirects), it tells you which page Google chose for each one."),
    "monthly_report": ("Get the clicks a day for a calendar month against the days before and last year, with the winners, the losers and what to look at next.",
                       "You get a page for the browser, the text and a CSV file. They have your pages and searches in them, so check the dates and read it through before you share it."),
}
PLAYBOOK_FILE = {                                      # these need a file that the dates alone don't give, and it's named before the command
    "content_audit": ("pages.csv", "You need a sitemap or a list of your pages. Without one it still runs, but the pages with no search data aren't in it. Leave out <code>--file</code> if the list is in your config already."),
    "migration": ("moves.csv", "You need a CSV file with the old and new addresses. Leave out <code>--file</code> if it's in your config already."),
}
MOVED = {                                              # headings that had another address: page -> old id -> the heading that has it now. Other sites link to these
    "quick-start": {"part-1-try-it-on-the-demo-data-2-minutes": "try-sample-data", "part-2-connect-your-own-data": "connect-with-the-api", **dict.fromkeys(("run-the-agent-on-your-own-computer", "pick-an-agent"), "with-a-coding-agent")},
    "diagnose-a-traffic-drop": {"what-is-in-the-demo": "check-your-answer"},
    "guides/chatgpt-perplexity-traffic": {"why-the-real-number-is-higher": "which-referrals-may-be-missing"},
    "questions": {"questions-from-my-article": "questions-by-goal"},
    "credentials": {"4-the-bulk-export-to-bigquery": "4-create-the-bulk-export-to-bigquery", "5-bigquery-from-your-own-machine-with-the-toolkit": "5-read-an-existing-export-from-your-own-machine"},
    "tools/seo-calculators": {"is-the-change-real": "compare-two-periods", "what-they-cant-do": "where-to-go-next"},
    "guides/ai-overviews-google-search-console": {"are-ai-overviews-taking-your-clicks": "did-clicks-change-as-ai-visibility-increased", **dict.fromkeys(("google-search-console-regex-for-conversational-queries", "do-the-signals-find-ai-searches", "check-the-patterns-on-your-own-queries"), "are-your-search-queries-getting-more-conversational")},
    "guides/google-update-recovery": {"check-that-it-was-the-update": "did-the-decline-start-before-the-update"},
    "guides/google-ranking-wrong-page": {"compare-the-page-you-want-with-the-page-they-see": "compare-the-intended-and-most-visible-urls"},
    "guides/join-page-data-search-console": {"see-everything-about-each-page": "check-matched-urls", "google-analytics-which-pages-bring-sales": "join-ga4-sessions-and-key-events"},
    "guides/seo-ab-testing-search-console": dict.fromkeys(("google-analytics-which-pages-bring-sales", "matching-addresses"), "join-any-data-by-url") | {"get-a-result-you-can-trust": "check-the-test-before-you-use-it", "try-it-on-example-pages": "read-the-result"},
    "guides/seo-traffic-diagnosis": {"1-is-the-change-real": "1-is-it-more-than-broken-data-or-an-odd-day"},
    "guides/worked-example": {"1-pick-the-playbook": "3-pick-the-playbook", "2-the-playbooks-findings": "4-the-playbooks-findings", "3-a-good-answer": "1-a-good-answer", "4-a-bad-answer-and-what-is-wrong-with-it": "2-a-bad-answer-and-what-is-wrong-with-it"},
    "": {"only-have-an-export": "use-a-search-console-export", "questions-it-answers": "work-with-a-connected-property"},
}
PLAYBOOK_SEARCH_TITLES = {                             # the <title>: the h1 question alone does not name Search Console
    "diagnose": "Is a traffic drop normal? Test your Search Console data",
    "traffic_change": "Why did Google organic traffic drop or grow?",
    "update_impact": "Google core update: what changed on my site?",
    "yoy_health": "Year over year search traffic from Search Console data",
    "visibility": "Is my site showing for fewer searches? How to check",
    "opportunities": "SEO opportunities: which pages to work on first",
    "explain_metrics": "Impressions up but clicks down? Find out why",
    "content_audit": "Content audit with Search Console: what to do per page",
    "migration": "Site migration SEO check: did you keep your traffic?",
    "monthly_report": "Monthly SEO report from your Search Console data",
}
FIRST_PUBLISHED = "2026-12-24"                         # no page is older than the site, whatever its source file says
GENERATED_TEXT = "2026-12-29"                          # change this when the text this script writes on report and playbook pages changes
TITLE_LIMIT = 60                                       # search results cut longer titles, so the site name goes first
PLAYBOOK_CODE = ["toolkit/playbooks.py", "toolkit/opportunities.py", "toolkit/explain.py", "toolkit/audit.py", "toolkit/migration.py", "toolkit/monthly.py", "toolkit/diagnose.py", "toolkit/findings.py"]
NEXT_FOR = [                                           # part of a report's name -> the one page to read after it
    (("shared_queries",), "guides/keyword-cannibalisation-search-console"), (("page_query_pairs",), "guides/google-ranking-wrong-page"),
    (("queries_for_url",), "guides/query-topics-and-types"), (("ctr_opportunities",), "guides/ctr-by-position-search-console"),
    (("striking_distance", "top_pages"), "guides/seo-quick-wins-search-console"), (("position_buckets",), "guides/ranking-history-search-console"),
    (("discover", "search_type"), "guides/discover-and-google-news-data"), (("top_queries",), "guides/anonymised-queries"),
    (("device", "country"), "guides/impressions-up-clicks-down"), (("footprint",), "playbooks/visibility"), (("compare",), "playbooks/diagnose"),
    (("movers", "new_lost"), "playbooks/traffic-change"), (("trend",), "guides/search-data-charts"), (("",), "guides/search-console-data"),
]
PLAYBOOK_DATES = {**dict.fromkeys(PLAYBOOKS, demo.MONTH), "update_impact": demo.AUTUMN, "yoy_health": ("2026-09-01", "2026-11-30"), "opportunities": showcase.LAST_28, "explain_metrics": showcase.LAST_28, "content_audit": showcase.LAST_28, "monthly_report": ("2026-11-01", showcase.LAST_28[1]), "migration": (showcase.MOVED_ON.isoformat(), showcase.MOVED_LAST.isoformat())}
OTHER_EXAMPLE = {"opportunities": "growth", "explain_metrics": "mixed", "content_audit": "growth", "monthly_report": "growth", "migration": "moved"}      # the others run on the demo data
esc = lambda s: html.escape(str(s), quote=True)


def slugify(text, _separator="-"):
    return finder.slugify(text)


def url_of(slug):
    slug, mark, anchor = slug.partition("#")
    return BASE + (slug + "/" if slug else "") + mark + anchor


def report_slug(path):
    return "reports/" + pathlib.Path(path).stem.replace("_", "-")


def changed(*paths, since=FIRST_PUBLISHED):
    """The date the sources last changed, for the sitemap, and never before `since`."""
    out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", *paths], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return max(out, since) if out else dt.date.today().isoformat()


def need(true, problem):
    """Stops the build and says what to fix."""
    if not true:
        raise SystemExit(f"site/build.py: {problem}")


def structured_data(slug, title, description, date, content, trail, items=None):
    """Build one graph from the same titles, links and headings as the visible page."""
    address = ORIGIN + url_of(slug)
    site = {"@type": "WebSite", **SITE, "name": NAME, "url": ORIGIN + BASE,
            "inLanguage": "en-GB", "publisher": {"@id": PUBLISHER["@id"]},
            # only the home page describes the project in full, so the other pages say what it is
            "about": {"@type": "SoftwareSourceCode", **SOFTWARE, "name": NAME, "url": PROJECT} if slug else SOFTWARE}
    page = {"@type": "WebPage", "@id": address + "#webpage", "url": address, "name": title,
            "description": description, "dateModified": date, "inLanguage": "en-GB",
            "isPartOf": SITE, "author": AUTHOR, "publisher": PUBLISHER}
    page_id = {"@id": page["@id"]}
    if not slug:
        page["mainEntity"] = SOFTWARE
        project = {"@type": "SoftwareSourceCode", **SOFTWARE, "name": NAME, "version": VERSION,
                   "description": description, "image": f"{ORIGIN}{BASE}img/share.png", "url": PROJECT,
                   "codeRepository": REPO, "programmingLanguage": ["Python", "SQL", "JavaScript"],
                   "license": "https://opensource.org/license/mit", "author": AUTHOR, "publisher": PUBLISHER,
                   "subjectOf": SITE, "mainEntityOfPage": page_id, "isAccessibleForFree": True}
        return [project, site, page]

    breadcrumbs = {"@type": "BreadcrumbList", "@id": address + "#breadcrumbs", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": label, "item": ORIGIN + url_of(path)}
        for i, (path, label) in enumerate(trail, 1)]}
    page["breadcrumb"] = {"@id": breadcrumbs["@id"]}
    graph = [page, site, breadcrumbs]
    if items is not None:
        page["@type"] = "CollectionPage"
        entity = {"@type": "ItemList", "@id": address + "#items", "numberOfItems": len(items),
                  "itemListElement": [{"@type": "ListItem", "position": i, "name": label, "url": ORIGIN + path}
                                      for i, (path, label) in enumerate(items, 1)]}
    elif "data-tool=" in content:
        # The analyser has one widget under the page title. Suites have one per section.
        features = [html.unescape(re.sub("<[^>]+>", "", section.split("</h2>", 1)[0]))
                    for section in re.split(r"<h2\b[^>]*>", content)[1:] if "data-tool=" in section]
        if not features:
            features = [title]
        need(len(features) == content.count("data-tool="), f"{slug}: check the heading for each tool")
        entity = {"@type": "WebApplication", "@id": address + "#app", "name": title, "url": address,
                  "description": description, "applicationCategory": "BusinessApplication", "featureList": features,
                  "operatingSystem": "Any", "browserRequirements": "Needs JavaScript", "isAccessibleForFree": True,
                  "inLanguage": "en-GB", "author": {"@id": AUTHOR["@id"]}, "publisher": {"@id": PUBLISHER["@id"]},
                  "isPartOf": SOFTWARE, "mainEntityOfPage": page_id}
    elif slug == "example-dashboard":
        page["about"] = SOFTWARE
        return graph
    else:
        # Preserve the existing article ID. The enclosing page has its own fragment.
        entity = {"@type": "TechArticle", "@id": address, "headline": title, "description": description,
                  "url": address, "dateModified": date, "inLanguage": "en-GB", "author": AUTHOR,
                  "publisher": PUBLISHER, "isPartOf": SITE, "about": SOFTWARE, "mainEntityOfPage": page_id}
    page["mainEntity"] = {"@id": entity["@id"]}
    return [*graph, entity]


class Site:
    def __init__(self, out):
        self.out = pathlib.Path(out)
        self.nav = json.loads((HERE / "pages.json").read_text())
        self.reports = json.loads((HERE / "reports.json").read_text())
        self.urls = {src: url_of(slug) for _g, items in self.nav for src, slug, *_ in items}
        self.urls.update({p: url_of(report_slug(p)) for p in self.reports})
        self.urls.update({"README.md": url_of(""), "queries": url_of("reports"), "queries/site": url_of("reports"),
                          "queries/url": url_of("reports")})
        self.names = {slug: title for _g, items in self.nav for _s, slug, _l, title, *_ in items}
        self.names.update({report_slug(p): t for p, (t, _d) in self.reports.items()})
        self.names.update({f"playbooks/{p.replace('_', '-')}": t for p, (t, _d) in PLAYBOOK_TITLES.items()})
        self.pictures, self.figures = {}, {}                      # charts by source file: inside its cards, and at the end of a section
        self.names.update({"reports": "Find a report", "playbooks": "Playbooks", "example-dashboard": "Example dashboard"})
        self.sections = [(group, [(slug, label, []) for _src, slug, label, *_ in items]) for group, items in self.nav]
        self.sections[0][1][:0] = [("", "Overview", []), ("example-dashboard", "Example dashboard", [])]
        self.sections.insert(1, ("Analyse", [
            ("playbooks", "Playbooks", [("", [(f"playbooks/{p.replace('_', '-')}", PLAYBOOK_TITLES[p][0]) for p in PLAYBOOKS])]),
            ("reports", "Find a report", [(name, [(report_slug(p), title) for p, (title, _d) in self.reports.items() if p.startswith(folder)])
                                        for folder, name in FOLDERS])]))
        self.order = [entry for _group, items in self.sections for slug, label, children in items
                      for entry in [(slug, label), *(page for _name, pages in children for page in pages)]]
        self.made, self.links, self.index, self.examples = [], [], [], {}
        self.finder = finder.entries(url_of, report_slug, self.reports, self.names)

    def related(self, slugs, heading="Related guides", anchor="related-guides"):
        return f'<h2 id="{anchor}">{heading}</h2><ul class="related">' + "".join(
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
        titles = {url_of(slug): name for slug, name in self.names.items()}
        text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
        text = re.sub(r"\A\s*# .*\n", "", text)                         # the page template writes the h1
        # the converter knows a fenced block only at the left edge: inside a list it has to be an indented block
        text = re.sub(r"^( +)```\w*\n(.*?)^\1```$", lambda m: re.sub(r"^(?=.)", "   ", m[2], flags=re.M), text, flags=re.S | re.M)
        out = markdown.markdown(text, extensions=["tables", "fenced_code", "toc", "sane_lists", "md_in_html"],
                                extension_configs={"toc": {"slugify": slugify}}, tab_length=3)
        out = re.sub(r'href="([^"]+)"', lambda m: f'href="{esc(self.resolve(html.unescape(m[1]), src))}"', out)
        # a bare address in the text becomes a link, except inside code and existing links
        out = re.sub(r"(<pre.*?</pre>|<code>.*?</code>|<a\b.*?</a>|https?://(?:www\.)?example\.com\S*)|(https?://[^\s<>()]+[^\s<>().,;:])",
                     lambda m: m[1] or f'<a href="{m[2]}">{m[2]}</a>', out, flags=re.S)
        # a link that shows a file name shows the title of its page instead
        out = re.sub(r'<a href="([^"#]+)(#[^"]*)?">(?:<code>)?[\w./-]+\.(?:md|sql)(?:</code>)?</a>',
                     lambda m: f'<a href="{m[1]}{m[2] or ""}">{esc(titles[m[1]])}</a>' if m[1] in titles else m[0], out)
        # a source cited by its short name links to it under the words after the address in the Sources list
        for name, address, words in re.findall(r"<li>(\d{7,8}|2022 deep dive|API reference): <a href=\"([^\"]+)\">[^<]*</a>(?: \(([^),]+))?", out):
            words = words[:1].upper() + words[1:] if words else name
            need(words != name or not name.isdigit(), f"{src}: source {name} needs a few words after its address, in brackets")
            out = re.sub(r"<li>" + name + r": <a href=\"([^\"]+)\">[^<]*</a>(?: \([^),]+(?:, ([^)]*))?\))?", lambda m: f'<li><a href="{m[1]}">{words}</a>' + (f", {m[2]}" if m[2] else ""), out)
            out = re.sub(r"(<li><a.*?</li>|<(?:pre|a)\b.*?</(?:pre|a)>)|\b" + name + r"\b(?![^<]*>)", lambda m: m[1] or f'<a href="{address}">{words}</a>', out, flags=re.S)
        # a repository file named in the text links to its page by title, or to GitHub when it has no page
        def file_link(path):
            if path in self.urls:
                return f'<a href="{self.urls[path]}">{esc(self.reports[path][0] if path in self.reports else titles.get(self.urls[path], path))}</a>'
            return f'<a href="{REPO}/blob/main/{path}"><code>{path}</code></a>' if (ROOT / path).is_file() else f"<code>{path}</code>"
        out = re.sub(r"(?<!<pre>)(?<!\">)<code>([\w/-]+\.(?:sql|md))</code>",
                     lambda m: file_link(m[1]) if m[1] != src else m[0], out)
        out = re.sub(r"<td>.*?</td>", lambda m: m[0].replace("\\|", "|"), out)      # GitHub's escape for a | inside a table
        return out.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")

    # ---- the page shell

    def sidebar(self, here):
        """Every page of the site, on every page. The report folder you are in is open and the others open with a click."""
        def link(slug, label):
            return f'<li><a href="{url_of(slug)}"' + (' aria-current="page"' if slug == here else "") + f">{esc(label)}</a></li>"

        out = ""
        for group, items in self.sections:
            out += f"<h2>{esc(group)}</h2><ul>"
            for slug, label, children in items:
                out += link(slug, label)
                for name, pages in children:
                    links = "".join(link(s, l) for s, l in pages)
                    is_open = " open" if any(s == here for s, _l in pages) else ""
                    out += f'<li><details{is_open}><summary>{esc(name)}</summary><ul>{links}</ul></details></li>' if name else f'<li><ul class="sub">{links}</ul></li>'
            out += "</ul>"
        return out

    def header(self):
        # The tools open from a details element, so they're one press away on a phone too and without JavaScript.
        tools = "".join(f'<li><a href="{url_of(slug)}">{label}</a></li>' for slug, label in TOOLS_MENU)
        return (f'<header><a class="brand" href="{BASE}">{NAME}</a><nav aria-label="Main"><details class="tools"><summary>Tools</summary><ul>{tools}</ul></details><a href="{url_of("example-dashboard")}">Example</a>'
                f'<a href="{url_of("quick-start")}">Documentation</a><a href="{url_of("reports")}">Reports</a><a href="{REPO}">GitHub</a><button type="button" class="search" hidden>Search <kbd>/</kbd></button></nav></header>')

    def frame(self, here, main):
        if here == "":                                                       # the home page has no sidebar
            return f'<div class="front">{main}</div>'
        nav = self.sidebar(here)
        return (f'<div class="frame"><details class="menu"><summary>All pages</summary><nav aria-label="All pages">{nav}</nav></details>'
                f'<nav class="side" aria-label="Documentation">{nav}</nav>{main}</div>')

    def pager(self, here):
        """The page before and the page after, in the order of the sidebar."""
        slugs = [slug for slug, _label in self.order]
        at = slugs.index(here)
        near = [(word, rel, self.order[n]) for word, rel, n in (("Previous", "prev", at - 1), ("Next", "next", at + 1)) if 0 <= n < len(slugs)]
        return '<nav class="pager" aria-label="Previous and next page">' + "".join(
            f'<a class="{rel}" rel="{rel}" href="{url_of(slug)}"><small>{word}</small>{esc(label)}</a>' for word, rel, (slug, label) in near) + "</nav>"

    def page(self, slug, title, description, content, sources, crumbs=(), home=False, source=None, items=None, search_title=None,
             short=None, since=FIRST_PUBLISHED):
        """title is the h1. search_title replaces it in the <title>, short replaces it in the breadcrumb data."""
        need(len(search_title or title) <= 72, f"/{slug}: the title has {len(search_title or title)} characters and the most is 72: {search_title or title}")
        need(50 <= len(description) <= 160, f"/{slug}: the description has {len(description)} characters and it takes 50 to 160: {description}")
        old_ids = MOVED.get(slug, {}) or ({"notes": "sql", "related-guides": "related"} if slug.startswith("reports/") else {"asks": "run", "findings": "example"} if slug.startswith("playbooks/") else {})
        for old, now in old_ids.items():
            found = re.search(rf'<h[23] id="{re.escape(now)}"', content)
            need(found and f'id="{old}"' not in content, f"/{slug}: MOVED sends #{old} to #{now}, and that heading isn't there or the old one still is")
            content = content[:found.start()] + f'<span id="{old}"></span>' + content[found.start():]
        address, date = ORIGIN + url_of(slug), changed(*sources, since=since)
        full = search_title or title
        if not home and len(f"{full} | {NAME}") <= TITLE_LIMIT:
            full = f"{full} | {NAME}"
        crumbs = [("", NAME), *crumbs]
        tool = "data-tool=" in content
        graph = structured_data(slug, title, description, date, content, [*crumbs, (slug, short or title)], items)
        ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")
        verify = f'<meta name="google-site-verification" content="{esc(VERIFY.read_text().strip())}">' if VERIFY.exists() else ""
        trail = "" if home else ('<nav class="crumbs" aria-label="Breadcrumb">' + " / ".join(
            f'<a href="{url_of(s)}">{esc(n)}</a>' for s, n in crumbs) + "</nav>")
        foot = f'<p class="source"><a href="{REPO}/blob/main/{source}">This page on GitHub</a></p>' if source else ""
        heading = "" if home else f"{trail}<h1>{esc(title)}</h1>\n"
        # The pages that read your files may only load this site's own files, and may fetch nothing but the search index.
        policy = (f"<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
                  f"connect-src {ORIGIN}{BASE}search.json; form-action 'none'; base-uri 'none'\">" if tool else "")
        more = "".join(f'<script src="{BASE}{name}" defer></script>' for name in ("measure.js", "tool-data.js", "tools.js", "webmcp.js")) if tool else ""
        frame = self.frame(slug, f'<main id="main"{' class="home wide"' if home else ' class="wide"' if slug == "example-dashboard" else ""}>{heading}{content}\n{"" if home else self.pager(slug)}{foot}</main>' + ("" if home else layout.contents(content)))
        # code and tables can be wider than the screen, so a keyboard has to be able to scroll them
        frame = re.sub(r"<pre(?![^>]*tabindex)", '<pre tabindex="0"', frame)
        count = itertools.count(1)
        frame = re.sub('<div class="scroll">', lambda m: f'<div class="scroll" tabindex="0" role="region" aria-label="Table {next(count)}">', frame)
        self.write(slug, f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(full)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{address}">{verify}{policy}
<meta property="og:type" content="{'website' if home else 'article'}"><meta property="og:site_name" content="{NAME}">
<meta property="og:title" content="{esc(search_title or title)}"><meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{address}"><meta property="og:image" content="{ORIGIN}{BASE}img/share.png">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="The Web Data Toolkit dashboard on sample data: clicks, impressions, CTR and average position against the period before">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{BASE}icon.svg" type="image/svg+xml"><link rel="stylesheet" href="{BASE}style.css">
<script type="application/ld+json">{ld}</script></head>
<body><a class="skip" href="#main">Skip to content</a>
{self.header()}
{frame}
<footer><div><p>{NAME} is open source under the MIT licence.</p>
<p>Made by <a rel="author" href="{PROFILE}">Pete Dainty</a>. See <a href="{PROJECT}">{NAME} on Heliacon</a> or find me on <a rel="me" href="{MEDIUM}">Medium</a>, <a rel="me" href="https://www.linkedin.com/in/petedainty/">LinkedIn</a> and <a rel="me" href="https://github.com/heliacon">GitHub</a>.</p></div>
<div><p>I wrote about this on Medium:</p><ul>{"".join(f'<li><a href="{u}">{esc(t)}</a></li>' for t, u in ARTICLES.values())}</ul></div></footer>
<script src="{BASE}copy.js" defer></script><script src="{BASE}find.js" defer></script>{more}</body></html>
""")
        self.made.append((address, date))
        kind = next((word for start, word in (("reports/", "SQL report"), ("playbooks/", "Playbook")) if slug.startswith(start)), "Guide" if "/" in slug else "Page")
        if not home:
            self.index.append(finder.index_entry(url_of(slug), kind, short or title, description, content))

    def write(self, slug, text):
        path = self.out / slug / "index.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    # ---- the pages

    def example_files(self, database):
        """What Search Console's own export of the example site would hold: the searches of the last four weeks against the four before, and every day."""
        first, last = showcase.LAST_28
        with contextlib.closing(sqlite3.connect(database)) as db:
            queries = db.execute("SELECT query, SUM(CASE WHEN data_date >= ? THEN clicks ELSE 0 END), SUM(CASE WHEN data_date < ? THEN clicks ELSE 0 END), SUM(CASE WHEN data_date >= ? THEN impressions ELSE 0 END), "
                                 "SUM(CASE WHEN data_date < ? THEN impressions ELSE 0 END), SUM(CASE WHEN data_date >= ? THEN sum_top_position ELSE 0 END), SUM(CASE WHEN data_date < ? THEN sum_top_position ELSE 0 END) "
                                 "FROM searchdata_site_impression WHERE is_anonymized_query = 0 AND search_type = 'WEB' AND data_date BETWEEN DATE(?, '-28 days') AND ? GROUP BY 1 ORDER BY 2 DESC, 1", (*[first] * 7, last)).fetchall()
            days = db.execute("SELECT data_date, SUM(clicks), SUM(impressions), SUM(sum_top_position) FROM searchdata_site_impression WHERE search_type = 'WEB' GROUP BY 1 ORDER BY 1").fetchall()
        rate, place = (lambda clicks, shown: f"{100 * clicks / shown:.2f}%" if shown else "0%"), (lambda total, shown: f"{total / shown + 1:.2f}" if shown else "0")
        head = ",".join(f"{when} 28 days {name}" for name in ("Clicks", "Impressions", "CTR", "Position") for when in ("Last", "Previous"))
        self.examples = {"queries": f"Top queries,{head}\n" + "".join(f"{q},{c1},{c0},{i1},{i0},{rate(c1, i1)},{rate(c0, i0)},{place(p1, i1)},{place(p0, i0)}\n" for q, c1, c0, i1, i0, p1, p0 in queries),
                         "dates": "Date,Clicks,Impressions,CTR,Position\n" + "".join(f"{d},{c},{i},{rate(c, i)},{place(p, i)}\n" for d, c, i, p in days)}
        self.brand = json.loads(database.with_suffix(".json").read_text(encoding="utf-8"))["query_classes"]["brand_regex"]
        folder, csv_of = database.parent, lambda head, rows: head + "\n" + "".join(",".join(map(str, row)) + "\n" for row in rows)
        def ask(name, sql, *values):
            with contextlib.closing(sqlite3.connect(folder / name)) as db:
                return db.execute(sql, values).fetchall()
        url, sums = "FROM searchdata_url_impression WHERE search_type = 'WEB' AND", "SUM(clicks), SUM(impressions), ROUND(1.0 * SUM(sum_position) / SUM(impressions) + 1, 1)"
        self.examples["competing"] = csv_of("query,page,clicks,impressions,position", ask(database.name, f"SELECT query, url, {sums} {url} query IS NOT NULL AND query != '' AND data_date BETWEEN ? AND ? GROUP BY 1, 2 ORDER BY 1, 2", first, last))
        # Three pages that fall for months, one that's only out of season and two that don't fall.
        pages = [f"https://www.example.com{path}" for path in ("/guides/knots/", "/guides/best-tents-2025/", "/guides/keeping-cool/", "/guides/camp-coffee/", "/shop/camping-chairs/")]
        self.examples["decay"] = csv_of("page,date,clicks,impressions", ask(database.name, f"SELECT url, data_date, SUM(clicks), SUM(impressions) {url} url IN ({','.join('?' * len(pages))}) GROUP BY 1, 2 ORDER BY 1, 2", *pages))
        self.examples["seasons"] = csv_of("Date,Clicks,Impressions", ask("years.db", "SELECT data_date, SUM(clicks), SUM(impressions) FROM searchdata_site_impression WHERE search_type = 'WEB' GROUP BY 1 ORDER BY 1"))
        for name, days_of in (("before", ("2026-09-07", "2026-10-04")), ("after", ("2026-11-02", "2026-11-29"))):
            self.examples[name] = csv_of("Top pages,Clicks,Impressions,Position", ask("moved.db", f"SELECT url, {sums} {url} data_date BETWEEN ? AND ? GROUP BY 1 ORDER BY 2 DESC, 1", *days_of))
        self.examples["moves"] = (folder / "moves.csv").read_text(encoding="utf-8").partition("\n")[2]

    def docs(self):
        checked = json.loads((HERE / "checked.json").read_text(encoding="utf-8"))
        if unknown := set(checked) - {src for _g, items in self.nav for src, *_ in items}:
            raise SystemExit(f"site/checked.json has pages that aren't in pages.json: {sorted(unknown)}")
        for _group, items in self.nav:
            for src, slug, _label, title, description, *related in items:
                note = ""                                                # the description is for search results, and the text has its own opening
                if src.startswith("skills/"):
                    note = (f'<p class="note">Your agent can load this page as a skill: '
                            f'<a href="{REPO}/tree/main/skills/{src.split("/")[1]}"><code>{src.split("/")[1]}</code></a>.</p>')
                text = (ROOT / src).read_text(encoding="utf-8")
                # what's between these two comments is for an agent that reads the file, and not for the page
                text = re.sub(r"<!-- agents -->\n.*?<!-- /agents -->\n", "", text, flags=re.S)
                need("agents -->" not in text, f"{src} has an agents comment without its other half")
                content = layout.shape(figures.draw_sequences(self.body(text, src)), self.pictures.get(src, {}))
                for anchor, extra in self.figures.get(src, []):
                    content = layout.at_end_of(content, anchor, extra)
                if src in checked:                                       # at the end, with the sources, so that the page opens with its answer
                    day = dt.date.fromisoformat(checked[src])
                    content += f'<p class="caption">Checked against Google&#x27;s own pages on <time datetime="{day}">{day.day} {day:%B %Y}</time>.</p>'
                if related:
                    content += self.related(related[0], "Related pages", "related-pages")
                self.page(slug, title, description, content + note, [src], source=src)

    def sql_reports(self, cfg):
        found = {str(p.relative_to(ROOT)) for folder in ("site", "url") for p in (ROOT / "queries" / folder).rglob("*.sql")}
        if found != set(self.reports):
            raise SystemExit(f"site/reports.json and queries/ differ: {sorted(found ^ set(self.reports))}")
        for path, (title, description) in self.reports.items():
            self.sql_report(path, title, description, cfg)
        self.page("reports", "Find a Search Console report",
                  f"Search Console reports by question: {finder.counts(self.finder)}, for a local SQLite database or BigQuery.",
                  "<p>Search or filter the whole list. A playbook runs several reports and explains the result. An SQL report has a page with the query to copy.</p>" + finder.jump(self.finder) + finder.table(self.finder) + finder.tools(url_of) + '<h2 id="run-a-report">Run a report</h2><p>Put <code>python3 -m toolkit.run</code> in front of a command that starts with <code>ask</code> or <code>run</code> and your dates after it:</p>'
                  "<pre><code>python3 -m toolkit.run run overview --start 2026-11-01 --end 2026-11-28</code></pre>", ["queries", "site/finder.json"], search_title="Search Console reports in SQL, by question",
                  items=[(row["url"], row["question"]) for row in self.finder])

    def sql_report(self, path, title, description, cfg):
        raw = (ROOT / path).read_text(encoding="utf-8")
        lead, *rest = notes(path)
        edits = [note for note in rest if note.startswith("Edit ")]                 # these go by the SQL and the rest above the result
        edits += [note for at, note in enumerate(rest) if at and rest[at - 1] in edits and note.startswith("For one page use")]
        limits = [note for note in rest if note not in edits]
        bq_only = "url_appearance" in path
        table = re.search(r"\b(searchdata_\w+)", fetch.strip_comments(raw))[1]
        code = lambda sql: highlight(sql.strip() + "\n", SqlLexer(), HtmlFormatter(cssclass="code"))
        out, sql = [f'<p class="lead">{esc(lead)}</p>'], []
        # the note about the dates gets the property added to it, and the other notes follow as they are
        dates = next((note for note in edits if "two date ranges" in note), "")
        rest = [note.replace("url pattern", "URL pattern") for note in edits if note != dates and "site_url" not in note]
        first = dates[len("Edit "):].replace("url pattern", "URL pattern") or "the dates before you run it."
        change = " ".join([f"Edit {'the property' + (', ' if first.startswith('the URL') else ' and ') if 'site_url' in raw else ''}{first}", *rest])
        if not bq_only:
            plain = re.sub(r"(?m)^--.*\n", "", raw)
            sql.append(f'<details name="sql" id="sqlite" open><summary>SQL for SQLite</summary>'
                       f"<p>Edit the SQL file, then run this from the toolkit&#x27;s folder:</p><pre><code>sqlite3 GSC-setup/gsc.db &lt; {path}</code></pre>{code(plain)}</details>")
        bq = fetch.translate(raw, {**cfg, "project": "your-project", "dataset": "searchconsole"}, "bigquery")
        sql.append(f'<details name="sql" id="bigquery"{" open" if bq_only else ""}><summary>SQL for BigQuery</summary>'
                   "<p>For the Search Console bulk export. Replace <code>your-project</code> as well. BigQuery charges you for what the query reads, so leave the <code>data_date</code> filter in.</p>"
                   f"{code(bq)}</details>")
        out.append(finder.facts(next(e for e in self.finder if e["command"] == path)))
        watch = [*limits]
        if table.startswith("searchdata_url"):
            watch.append("This counts by page, so the impressions can come to more than your site total.")
        else:
            watch.append("This counts by property, so don't mix its impressions with any from a page report.")
        if "compare_yoy" in path or ("/trends/" in path and "footprint" not in path):
            measures = "impressions" if "trend_daily" in path else "impressions, CTR or position"
            breaks = (f'Google got its impressions wrong from 13 May 2025 to 27 April 2026, so you can compare clicks across those dates but not {measures}. '
                      f'There&#x27;s a list of <a href="{url_of("guides/search-console-data-anomalies")}">other dates to look out for</a>.')
        else:
            breaks = ""
        items = [esc(w) for w in watch] + ([breaks] if breaks else [])
        if items:
            out.append('<ul class="watch">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
        if not bq_only:
            out.append(self.example(path, raw, cfg))
        place = " Positions are stored from 0, which is why it adds 1." if "position" in raw and "+1" in raw else ""
        out += [f'<h2 id="sql">The SQL</h2><p>{esc(change)}{place}</p>', *sql,
                f'<p><a href="{url_of("guides/ui-api-bigquery-differences")}">Why Search Console totals differ</a></p>']
        twin = re.sub(r"/(site|url)/", lambda m: "/url/" if m[1] == "site" else "/site/", path).replace("/site_", "/@_").replace("/url_", "/site_").replace("/@_", "/url_")
        follow = next(slug for names, slug in NEXT_FOR if any(name in path for name in names))
        out.append(self.related([*([report_slug(twin)] if twin in self.reports else []), follow], "Where to go next", "related"))
        longer = [f"{title}: Search Console report in SQL", f"{title}: Search Console report", f"{title} in SQL"]
        self.page(report_slug(path), title, description, "\n".join(out), [path], crumbs=[("reports", "Reports")], source=path,
                  search_title=next((one for one in longer if len(one) <= TITLE_LIMIT), longer[-1]), since=GENERATED_TEXT)

    def example(self, path, raw, cfg):
        """The report's own output for the made-up shop as a chart and a table, or nothing when that data has no row for it."""
        rows, _ = fetch.run_sqlite(fetch.translate(raw, cfg, "sqlite", ["=".join(EXAMPLE_PATTERN)]), cfg)
        if not rows:
            return ""
        number = [all(isinstance(r[k], (int, float, type(None))) for r in rows) for k in rows[0]]         # numbers line up on the right
        cells = lambda tag, values: "<tr>" + "".join(f"<{tag}{' class=n' if n else ''}>{esc('' if v is None else v)}</{tag}>"
                                                     for v, n in zip(values, number)) + "</tr>"
        other = f'<p class="caption">The sample is for the URL pattern <code>{EXAMPLE_PATTERN[1]}</code>. Put your own in the SQL.</p>' if EXAMPLE_PATTERN[0] in raw else ""
        more = f" The first 5 of {len(rows)} rows:" if len(rows) > 5 else ""
        drawn = figures.report(pathlib.Path(path).stem, rows, self.daily_clicks(raw, cfg) if "compare" in path else None)
        picture = layout.figure(*drawn) if drawn else ""
        return ('<h2 id="example">Sample output</h2>' + other + picture + (f"<p>{more.strip()}</p>" if more else "") +
                f'<div class="scroll"><table class="data"><thead>{cells("th", rows[0])}</thead><tbody>'
                + "".join(cells("td", r.values()) for r in rows[:5]) + "</tbody></table></div>")

    @staticmethod
    def daily_clicks(raw, cfg):
        """The clicks of each day in the two periods of a comparison report, current period first."""
        table = re.search(r"FROM (searchdata_\w+)", raw)[1]
        where = " AND url LIKE ?" if EXAMPLE_PATTERN[0] in raw else ""
        db = sqlite3.connect(cfg["sqlite_db"])
        try:
            return [[clicks for clicks, in db.execute(f"SELECT SUM(clicks) FROM {table} WHERE site_url = ? AND search_type = 'WEB' AND data_date BETWEEN ? AND ?{where} "
                                                      "GROUP BY data_date ORDER BY data_date", (cfg["site_url"], *period, *([EXAMPLE_PATTERN[1]] if where else [])))]
                    for period in dict.fromkeys(re.findall(r"data_date BETWEEN '([\d-]+)' AND '([\d-]+)'", raw))]           # a file that counts its days has each twice
        finally:
            db.close()

    def chart(self, folder, report, updates=()):
        """The chart the toolkit draws for one report of a run."""
        run_folder = next(folder.glob(f"*_{report}"))
        rows = read_csv(run_folder / "result.csv")
        window = (json.loads((run_folder / "manifest.json").read_text()).get("windows") or [{}])[0] or {}
        drawn, _rows = chart_for(report, rows, updates, window)
        need(drawn, f"{report} drew no chart for {folder.name}, so a page would have an empty picture")
        return re.sub(r" data-tip='[^']*'", "", drawn.replace(" (hover a band or point for the name)", ""))      # the site has no tooltips

    def draw(self, tmp, cfg, report, start, end):
        out = tmp / "figures" / f"{report}-{start}-{cfg.parent.name}"
        with contextlib.redirect_stdout(io.StringIO()):
            run.main(["run", report, "--start", start, "--end", end, "--config", str(cfg), "--out", str(out)])
        return self.chart(out, report)

    def make_figures(self, demo_cfg, shop_cfg, long_cfg, tmp):
        """The charts in the guides. All of them are drawn by the toolkit from the two made-up data sets when the site is built."""
        draw = functools.partial(self.draw, tmp)
        month, autumn, since_ai = showcase.MONTH, showcase.AUTUMN, showcase.SINCE_AI
        this_autumn = ("2026-08-31", "2026-11-29")                          # 13 whole weeks
        guide = lambda report, caption, dates=month: layout.figure(draw(shop_cfg, report, *dates), caption)
        years = lambda report, caption, dates: layout.figure(draw(long_cfg, report, *dates), caption)
        self.pictures["skills/search-charts/SKILL.md"] = {
            "What drove the change": guide("contribution", "The guides lost most of the clicks and the shop gained some."),
            "How did it move over time": guide("weekly", "Clicks per day, with a point for each week.", this_autumn),
            "Which device, country, appearance or page group moved": guide("page_lifecycle", "Page groups by what happened to their pages."),
            "Ranking or presentation": guide("ctr_drivers", "Nearly all of the change in CTR came from a different mix of positions."),
            "How does each month compare with last year": years("yoy_monthly", "Clicks per day in 2026 against the same weekdays in 2025.", ("2026-01-01", "2026-11-30")),
            "Is it seasonal": years("seasonality", "Traffic dropped in autumn 2026 but didn't in the two years before, so it isn't seasonal.", this_autumn),
            "Showing for fewer pages": years("reach", "The first two weeks of September against the two before.", ("2026-08-31", "2026-09-13")),
            "Is the change bigger than day-to-day spread": guide("daily_both", "The yellow is what was lost after the black line dropped below the grey one."),
            "Which pages and queries gained and lost most": guide("movers", "The guides lost clicks and the tents page gained."),
            "Did a page move only inside the update window": guide("update_drivers", "The shop's pages, before and during each of the autumn updates.", autumn),
            "When did each segment change": guide("daily_segments", "Clicks per day in each part of the shop.", autumn),
        }
        self.figures["skills/search-stats/SKILL.md"] = [("reading-a-result",
            guide("daily_both", "June against May was +0.1% and the test finds no clear change. The lines keep crossing and the medians are about the same.", ("2026-06-02", "2026-06-29"))
            + guide("daily_both", "November against October was -16.6%, which is more than normal day-to-day variation. The lines split and don't cross again."))]
        self.pictures["skills/seo-diagnosis/SKILL.md"] = layout.line_shapes()
        self.figures["docs/ai-search.md"] = [
            ("how-much-traffic-comes-from-ai-overviews-and-ai-mode", guide("ai_share", "AI's share of impressions and clicks, from the sample data. The shaded week is the one Google under-counted.", since_ai)),
            ("which-pages-get-traffic-from-ai-overviews", guide("ai_share_movers", "The guides gained the most and the shop pages hardly moved.", ("2026-10-12", "2026-11-08"))),
        ]
        self.figures["docs/conversational-queries.md"] = [("see-how-the-share-changes", guide("conversational_share", "The sample data from May. The wording of the searches didn't change.", since_ai))]
        grown = lambda report, caption, dates=showcase.LAST_28: layout.figure(draw(shop_cfg.parent / "growth.json", report, *dates), caption)
        everything = (showcase.GROWTH_FIRST.isoformat(), showcase.GROWTH_LAST.isoformat())
        self.figures["docs/ctr-by-position.md"] = [("work-out-your-own-ctr-curve", grown("ctr_curve", "The curve in the sample data. The grey bars show how far apart queries at the same position are."))]
        self.figures["docs/traffic-scenarios.md"] = [("get-the-figures", grown("traffic_scenarios", "Extra clicks in four weeks, from the sample data.", ("2026-07-06", "2026-08-02")))]
        self.figures["docs/ranking-history.md"] = [("see-the-whole-site", grown("ranking_bands", "New guides come in low and climb, so the share of all searches dips first. The searches that were always there hardly move.", ("2026-06-01", "2026-11-29"))),
                                                   ("watch-the-searches-that-matter", grown("query_ranking", "The watchlist, from the sample data.", ("2026-06-01", "2026-11-29")))]
        self.figures["docs/content-decay.md"] = [("find-the-pages-that-are-fading", grown("fading_pages", "What each page has lost since its best 12 weeks. The biggest one is only out of season.", everything))]
        self.figures["docs/new-content.md"] = [("see-how-your-new-pages-grow", grown("new_pages", "Every new page in the sample data had a click by its second week. Yours will probably be slower.", ("2026-05-04", "2026-11-29")))]
        self.figures["docs/anonymised-queries.md"] = [("measure-whats-missing", grown("coverage", "The share of clicks and impressions that named queries hold, by week.", ("2026-06-01", "2026-11-29")))]
        self.figures["docs/query-topics-and-types.md"] = [("let-it-find-the-topics", grown("topics", "Topics against the four weeks before."))]
        self.figures["docs/metrics-that-disagree.md"] = [("see-what-each-group-did", layout.figure(draw(shop_cfg.parent / "mixed.json", "query_cohorts", *showcase.LAST_28), "Where the change in clicks came from, from the sample data."))]
        moved = (showcase.MOVED_ON.isoformat(), showcase.MOVED_LAST.isoformat())
        self.figures["docs/site-migration.md"] = [("see-when-it-came-back", layout.figure(draw(shop_cfg.parent / "moved.json", "moved_weeks", *moved), "The sample data after a move. The guides moved and the shop didn't."))]
        on = lambda example, report, caption, dates=showcase.LAST_28: layout.figure(draw(shop_cfg.parent / f"{example}.json", report, *dates), caption)
        self.figures["docs/google-update-recovery.md"] = [("see-what-came-back", on("trends", "update_recovery", "Clicks in the latest week against the days before the May update. The guides are back and the shop fell later for another reason.", ("2026-05-01", showcase.LAST_28[1])))]
        self.figures["docs/content-roi.md"] = [("put-cost-and-revenue-next-to-clicks", on("growth", "page_value", "What each page brought in after its costs."))]
        self.figures["docs/chatgpt-traffic.md"] = [("count-them-from-google-analytics", on("growth", "ai_visits", "Visits from each assistant, from the sample data."))]
        self.figures["docs/content-gaps.md"] = [("find-topics-without-a-clear-page", layout.figure(draw(shop_cfg.parent / "mixed.json", "content_gaps", *showcase.LAST_28), "Impressions a day against the four weeks before, for the topics in the list."))]
        lesson = lambda report, caption, dates=month: layout.figure(draw(demo_cfg, report, *dates), caption)
        self.figures["docs/tutorial.md"] = [
            ("step-2-ask-why-clicks-changed", lesson("daily_both", "The tall yellow block is there because 20 October was big enough to lift the average for a week.")),
            ("step-4-drill-down-with-statistics", lesson("ctr_drivers", "Level 2b as a chart, where nearly all of the fall is at the same position.", demo.SINCE_DROP)),
            ("step-5-test-the-update-timing", lesson("weekly", "Clicks per day by week, with the weeks that had a Google update shaded. The high one is our odd day.", autumn)),
        ]

    def playbooks(self, demo_config, examples, tmp):
        listing, items = "", []
        for name in PLAYBOOKS:
            title, description = PLAYBOOK_TITLES[name]
            start, end = PLAYBOOK_DATES[name]
            example = OTHER_EXAMPLE.get(name, "")
            config_path = examples / f"{example}.json" if example else demo_config
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                run.main(["ask", name, "--start", start, "--end", end, "--config", str(config_path), "--out", str(tmp / "runs")])
            found = re.sub(r"\n## Runs\b.*", "", buffer.getvalue(), flags=re.S)       # the run folders are temporary
            found = re.sub(r"\n +_source: (.*?)_ *(?=\n|$)", r" <small>Report: \1</small>", found)
            if str(tmp) in found:
                raise SystemExit(f"{name}: a temporary path is in the findings")
            found = self.body(found, "toolkit/playbooks.py").replace("<h2", "<h3").replace("</h2>", "</h3>").replace('id="limits"', 'id="example-limits"')
            slug = f"playbooks/{name.replace('_', '-')}"
            found = re.sub(r'<h3 id="example-limits">.*?</h3>(.*)', r'<details><summary>Limits</summary>\1</details>', found, flags=re.S)
            # the short summary shows and the long list opens with a click
            found, folded = re.subn(r'<h3 id="findings">Findings</h3>(.*?)(?=<details><summary>Limits|\Z)', r'<details><summary>Findings</summary>\1</details>', found, count=1, flags=re.S)
            need(folded == 1, f"{name}: the findings have no heading, so they can't be folded")
            report, caption = PLAYBOOK_CHART[name]
            picture = layout.figure(self.chart(next((tmp / "runs").glob(f"*_ask-{name}")), report), caption)
            does, needs = (re.sub(r"\[(.+?)\]\((.+?)\)", lambda m: f'<a href="{url_of(m[2].partition("#")[0])}{"#" * ("#" in m[2])}{m[2].partition("#")[2]}">{m[1]}</a>', part) for part in PLAYBOOK_TEXT[name])
            dates = f"--month {start[:7]}" if name == "monthly_report" else f"--start {start} --end {end}"
            given, wanted = PLAYBOOK_FILE.get(name, ("", ""))
            file, before = (f" \\\n  --file {given}", f"<p>{wanted}</p>") if given else ("", "")
            content = (f'<p class="lead">{does}</p><h2 id="run">Run it</h2>{before}<pre><code>python3 -m toolkit.run ask {name} \\\n  {dates}{file}</code></pre><p>{needs}</p>'
                       f'<p><a href="{url_of("quick-start")}">Setup instructions</a></p>'
                       f'<h2 id="example">Example output</h2><p class="caption">Sample data, {monthly.long_days(start, end)}</p>{picture}<div class="findings">{found}</div>\n'
                       + self.related(["guides/seo-traffic-diagnosis", "guides/search-traffic-statistics", "guides/analysis-mistakes", "glossary"]))
            self.page(slug, title, description, content, PLAYBOOK_CODE, crumbs=[("playbooks", "Playbooks")], source="toolkit/playbooks.py",
                      search_title=PLAYBOOK_SEARCH_TITLES[name], since=GENERATED_TEXT)
            extra = {"content_audit": "A list of your pages", "migration": "A file of old and new addresses"}.get(name, "Just your data")
            items.append((url_of(slug), title))
            listing += f'<tr><td><a href="{url_of(slug)}">{esc(title)}</a></td><td>{esc(description)}</td><td>{extra}</td><td><code>ask {name}</code></td></tr>'
        self.page("playbooks", "Playbooks for Search Console analysis",
                  f"{len(PLAYBOOK_TITLES)} ready made analyses for the questions people ask most about their search traffic. Each one runs several reports for you.",
                  '<p>A playbook puts several reports together into one explanation. Choose the question closest to yours.</p><div class="scroll"><table><thead><tr><th>Question</th>'
                  f"<th>What it does</th><th>Needs</th><th>Command</th></tr></thead><tbody>{listing}</tbody></table></div>", PLAYBOOK_CODE, items=items)

    def example_shop(self, tmp):
        """The dashboard of the made-up shop as a page of its own, with what the toolkit found in the same run."""
        cfg, runs = showcase.main(tmp / "shop"), tmp / "shop-runs"
        with contextlib.redirect_stdout(io.StringIO()):
            for command in (["dashboard"], ["ask", "traffic_change"], ["ask", "opportunities"]):
                run.main([*command, *showcase.PERIOD, "--config", str(cfg), "--out", str(runs)])
        page = next(runs.rglob("dashboard.html")).read_text(encoding="utf-8")
        # It's left out of search because it has no story: a dashboard of made-up numbers for example.com. /example-dashboard/ shows the same one, says what it is
        # and is the page to find. So it has no canonical or description either. The way back is only for someone who opened it full screen.
        note = (f'<p class=note>Sample data. The numbers are made up. <a class=back target=_top href="{url_of("example-dashboard")}">Back to the dashboard page</a></p>'
                "<script>if(self!==top)document.querySelector('.back').hidden=true</script>")
        for old, new in (("<meta charset=utf-8>", "<meta charset=utf-8><meta name=robots content=noindex>"),
                         ("</style>", ".note{margin:0 0 10px;color:var(--ink2)}.note a{color:var(--now)}</style>"), ("<main>", f"<main>{note}")):
            need(page.count(old) == 1, f"the example dashboard has {old} {page.count(old)} times. The note about synthetic numbers goes there, so it has to be there once")
            page = page.replace(old, new)
        (self.out / EXAMPLE).parent.mkdir(exist_ok=True)
        (self.out / EXAMPLE).write_text(page, encoding="utf-8")
        ask = next(runs.glob("*_ask-traffic_change"))
        rows = lambda report: read_csv(next(ask.glob(f"*_{report}")) / "result.csv")
        found = {finding["name"]: finding["figures"] for finding in json.loads((ask / "findings.json").read_text())["findings"]}
        headline, odd = found["headline"], found["outlier_days_comparison"]["days"][0]
        change = {r["segment"]: float(r["clicks_change_per_day"]) for r in rows("contribution")}
        start, end = showcase.PERIOD[1], showcase.PERIOD[3]
        update = next(u["start"] for u in found["google_updates"]["updates"] if u["type"] == "core" and start <= u["start"] <= end)
        day = lambda iso: f"{dt.date.fromisoformat(iso).day} {dt.date.fromisoformat(iso):%B}"
        # the words on the page hold only while the data says this
        need(change["guides"] < 0 < change["shop"] and change["guides"] == min(change.values()),
             f"the example page says the guides fell most and the shop grew, but the example data now says {change}")
        moved = sum(float(r["from_position_mix"]) for r in rows("ctr_drivers")) * -100
        fell = (headline["ctr_prev"] - headline["ctr_now"]) * 100
        need(moved > .8 * fell > 0, f"the example page says ranking is behind most of the CTR fall, but the example data now says {moved:.2f} of {fell:.2f} points")
        # the worked estimate: the first page on the shop's list, with the sum done again from the report's own row
        first = next(finding["figures"] for finding in json.loads((next(runs.glob("*_ask-opportunities")) / "findings.json").read_text())["findings"] if finding["name"] == "page_to_work_on")
        need(first["found"][0]["what"] == "near_page_one", f"the example page works out an estimate for a page just off page one, but the first one on the shop's list is now {first['found'][0]['what']}")
        near = next(r for r in read_csv(next(next(runs.glob("*_ask-opportunities")).glob("*_near_page_one")) / "result.csv") if r["page"] == first["page"])
        shown, clicks, extra = (float(near[name]) for name in ("impressions", "clicks", "extra_clicks"))
        days = (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days + 1
        need(first["queries"] == [near["query"]] and abs(first["extra_clicks_a_month"] - extra / days * 30.4) < 2, "the example page's worked estimate has one query, and it doesn't match the finding any more")
        slug = first["page"].rstrip("/").rsplit("/", 1)[1]
        facts = {"next_page": slug.replace("-", " "), "next_position": near["position"], "next_aim": near["aim"], "days": days,
                "next_shown": f"{shown:,.0f}", "next_clicks": f"{clicks:,.0f}", "next_would": f"{clicks + extra:,.0f}", "next_rate": f"{100 * (clicks + extra) / shown:.1f}%",
                "fall": f"{-headline['clicks_change_pct']}%", "guides": f"{-change['guides']:.0f}", "shop": f"{change['shop']:.0f}",
                "ranking": f"{moved:.1f}", "ctr": f"{fell:.1f}", "odd_day": day(odd["day"]), "odd_clicks": f"{odd['clicks']:,}",
                "fall_without": f"{-found['without_outlier_days']['clicks_change_pct']}%", "update": day(update), "start": start, "end": end}
        story = re.sub(r"\{\{(.+?)\}\}", lambda m: str(facts[m[1]]), (HERE / "example.md").read_text(encoding="utf-8"))
        content = (f'<p>Select a metric to change the chart. <a href="{BASE}{EXAMPLE}">Open full screen</a></p>'
                   f'<iframe class="live" src="{BASE}{EXAMPLE}" title="Sample dashboard"></iframe>' + self.body(story, "site/example.md")
                   + self.related(["playbooks/traffic-change", "guides/search-console-dashboard", "google-search-console-ai-agents"], "Related pages", "related-pages"))
        self.page("example-dashboard", "Example SEO dashboard", "A live SEO dashboard on sample data: clicks, impressions, CTR and position, what drove the change and the pages behind it.",
                  content, ["toolkit/dashboard.py", "toolkit/charts.py", "site/showcase.py", "site/example.md"], search_title="Example SEO dashboard for Google Search Console")

    def home(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        prompt = re.search(r"paste this:\n\n```\n(.*?)```", readme, re.S)[1]
        facts = {"install_prompt": prompt.strip(),
                 "playbooks": "\n".join(f"- [{t}]({url_of('playbooks/' + p.replace('_', '-'))}) {d}" for p, (t, d) in PLAYBOOK_TITLES.items() if p in ("traffic_change", "diagnose", "opportunities", "explain_metrics"))      # the home page stays short, and the playbooks page has them all
                 + f"\n- [All {len(PLAYBOOK_TITLES)} playbooks]({url_of('playbooks')})"}
        text = re.sub(r"\{\{(.+?)\}\}", lambda m: str(facts[m[1]]), (HERE / "home.md").read_text(encoding="utf-8"))
        description = ("Free SEO dashboard and reports for your Google organic traffic. Find out why it dropped or grew, "
                       "from your own Search Console data, with or without an AI agent.")
        self.page("", "Web Data Toolkit: open source SEO analytics and dashboard", description, layout.shape(self.body(text, "README.md")), ["README.md", "site"], home=True)

    def tool_data(self):
        """Google's updates from the example config and the example files, for the tools that run in the browser."""
        cfg = json.loads((ROOT / "toolkit" / "config.example.json").read_text(encoding="utf-8"))
        updates = [{"name": f"{one['type']} update", "start": one["start"], "end": one.get("end")} for one in cfg["events"]["google"] if one["type"] != "discover"]
        text = json.dumps(self.examples).replace("</", "<\\/")
        (self.out / "tool-data.js").write_text(f"window.WDT_UPDATES = {json.dumps(updates)};\nwindow.WDT_EXAMPLES = {text};\nwindow.WDT_BRAND = {json.dumps(self.brand)};\n", encoding="utf-8")

    def webmcp_sql(self):
        """Parameterise only the public report files, using the site's own BigQuery translator."""
        cfg = {"site_url": "sc-domain:example.com", "project": "your-project", "dataset": "searchconsole"}
        catalog = {}
        for path, (title, description) in self.reports.items():
            raw = (ROOT / path).read_text(encoding="utf-8")
            name = pathlib.Path(path).stem
            entry = {"title": title, "description": description, "url": ORIGIN + url_of(report_slug(path))}
            for engine in ("sqlite", "bigquery"):
                if engine == "sqlite" and name == "url_appearance_breakdown":
                    continue
                sql = fetch.translate(raw, cfg, engine)
                dates = sorted(set(re.findall(r"'\d{4}-\d{2}-\d{2}'", sql)))
                need(len(dates) in (2, 4) and "'sc-domain:example.com'" in sql, f"Check SQL parameters for {name}")
                fields = ["previousStart", "previousEnd", "start", "end"][-len(dates):]
                for token, field in zip(dates, fields):
                    sql = sql.replace(token, "@" + field)
                sql = sql.replace("'sc-domain:example.com'", "@property").replace("'https://example.com/blog/%'", "@urlPattern")
                need("example.com" not in sql, f"Check example values in {name}")
                entry[engine] = sql.strip()
            catalog[name] = entry
        (self.out / "webmcp-sql.js").write_text("window.WDT_SQL = " + json.dumps(catalog) + ";\n", encoding="utf-8")

    def finish(self):
        (self.out / "search.json").write_text(json.dumps(finder.with_phrases(self.index + finder.commands(self.finder)), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        self.tool_data()
        self.webmcp_sql()
        for name in ("copy.js", "find.js", "measure.js", "tools.js", "webmcp.js", "icon.svg"):
            shutil.copy(HERE / name, self.out / name)
        style = (HERE / "style.css").read_text(encoding="utf-8")
        (self.out / "style.css").write_text(fill(style), encoding="utf-8")
        shutil.copytree(HERE / "img", self.out / "img")
        shutil.copytree(HERE / "fonts", self.out / "fonts")
        formatter = HtmlFormatter(cssclass="code", style="default")
        dark = HtmlFormatter(cssclass="code", style="github-dark")
        with open(self.out / "style.css", "a") as f:
            f.write(formatter.get_style_defs(".code") + "\n@media (prefers-color-scheme:dark){" + dark.get_style_defs(".code") + "}\n"
                    ".code,.code pre{background:var(--sunk)!important}\n")
        (self.out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{xml_escape(u)}</loc><lastmod>{d}</lastmod></url>\n" for u, d in sorted(self.made)) + "</urlset>\n")
        (self.out / "404.html").write_text(f'<!doctype html><html lang="en-GB"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
            f'<title>Page not found</title><link rel="stylesheet" href="{BASE}style.css"><body>{self.header()}'
            + self.frame(None, f'<main id="main"><h1>Page not found</h1><p><a href="{url_of("reports")}">Browse the reports</a>, <a href="{url_of("quick-start")}">open the setup instructions</a> or <a href="{BASE}">go to the home page</a>.</p></main>')
            + "</body></html>")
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
                if (self.out / target.lstrip("/")).is_file():
                    continue
                if target == "/reports/" and "=" in anchor and finder.opens(self.finder, anchor):
                    continue
                if target not in pages or (anchor and anchor not in ids[target]):
                    bad.append(f"{u} -> {href}")
        if bad:
            raise SystemExit("links that go nowhere:\n" + "\n".join(sorted(set(bad))))


def notes(path):
    """The comment block of a report as sentences. The lines on changing it for BigQuery are left out: the page has that version."""
    head = " ".join(l[2:].strip() for l in (ROOT / path).read_text(encoding="utf-8").splitlines() if l.startswith("--"))
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", head)
    parts = list(itertools.takewhile(lambda part: not part.startswith("Implementation:"), parts))         # how the SQL works is for whoever edits it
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
        history = showcase.history(tmp / "history")
        site.home()
        site.example_shop(tmp)
        site.make_figures(tmp / "config.json", next((tmp / "shop").rglob("config.json")), tmp / "history" / "config.json", tmp)
        site.example_files(next((tmp / "shop").rglob("growth.db")))
        site.docs()
        site.sql_reports(history)
        site.playbooks(tmp / "config.json", tmp / "shop", tmp)
        site.finish()
    print(f"{len(site.made)} pages in {out}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
