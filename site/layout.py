"""Layout for pages made from Markdown: the text stays as written and dense parts get a shape that is easier to scan."""
import html
import math
import re

plain = lambda text: html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def parts(text):
    """Splits "a; b; c" at the semicolons outside brackets and code."""
    out, depth, start = [], 0, 0
    for m in re.finditer(r"<code>.*?</code>|&\w+;|[();]", text):
        if m[0] == "(":
            depth += 1
        elif m[0] == ")":
            depth -= 1
        elif m[0] == ";" and depth == 0:
            out.append(text[start:m.start()])
            start = m.end()
    out.append(text[start:])
    return [p.strip() for p in out if p.strip()]


def sentence(text):
    return text[:1].upper() + text[1:]


def cards(table, pictures):
    """A table of sentences as one card a row: the first cell is the heading, the others are labelled by their column."""
    head, *rows = [re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S) for row in re.findall(r"<tr>(.*?)</tr>", table, re.S)]
    pictured = any(plain(first).rstrip("?") in pictures for first, *_rest in rows)
    if len(head) < 3 or not rows or not pictured and sum(len(plain("".join(r))) for r in rows) / len(rows) < 180:
        return table
    out = ""
    for first, *rest in rows:
        body = ""
        for label, cell in zip(head[1:], rest):
            if not plain(cell):
                continue
            split = parts(cell)
            value = "<ul>" + "".join(f"<li>{sentence(p)}</li>" for p in split) + "</ul>" if len(split) > 1 else sentence(cell)
            body += f"<div><dt>{label}</dt><dd>{value}</dd></div>"
        picture = pictures.get(plain(first).rstrip("?"), "")
        out += f'<section class="card"><h3>{re.sub("</?strong>", "", first)}</h3>{picture}<dl>{body}</dl></section>'
    return f'<div class="cards">{out}</div>'


def labelled(table):
    """Each cell carries its column name, so a phone can show a row as a list. The roles keep it a table for a screen reader."""
    head = [plain(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", table, re.S)]
    if len(head) < 3 or 'class="data"' in table:
        return table
    def row(m):
        names = iter(head)
        return re.sub(r"<td([^>]*)>", lambda c: f'<td{c[1]} role="cell" data-label="{html.escape(next(names, ""))}">', m[0])
    table = re.sub(r"<tr[^>]*>.*?</tr>", row, table, flags=re.S)
    for tag, role in (("table", "table"), ("thead", "rowgroup"), ("tbody", "rowgroup"), ("tr", "row"), ("th", "columnheader")):
        table = re.sub(rf"<{tag}(?=[ >])", f'<{tag} role="{role}"', table)
    return table.replace("<table ", '<table class="stack" ')


# a block that starts like this is what a command prints, not something to run
OUTPUT = re.compile(r"\d+\. |note: |day \d{4}|saved: |cross-check")


def shape(text, pictures=None):
    def table(m):
        made = cards(m[2], pictures or {})
        return m[0].replace(m[2], labelled(m[2])) if made == m[2] else made                     # cards do not need the box that scrolls

    text = re.sub(r'(<div class="scroll">)?(<table>.*?</table>)(?(1)</div>)', table, text, flags=re.S)
    # "**1. Name.** text" is a step
    text = re.sub(r"<p><strong>(\d+)\. ([^<]+?)\.?</strong>\s*(.*?)</p>",
                  lambda m: f'<div class="step"><span class="num">{m[1]}</span><div><h3>{m[2]}</h3><p>{m[3]}</p></div></div>', text, flags=re.S)
    # "**Name**" by itself is the heading of a prompt, and "Command: `name`" is the label under it
    text = re.sub(r"<p><strong>([^<]+)</strong></p>", r"<h3>\1</h3>", text)
    text = text.replace("<p>Command: <code>", '<p class="leads">Command: <code>')
    # a column name in a table heading breaks after an underscore and never inside a word
    text = re.sub(r"<th[^>]*>.*?</th>", lambda m: re.sub(r"<code>.*?</code>", lambda name: name[0].replace("_", "_<wbr>"), m[0]), text, flags=re.S)
    text = re.sub(r"<pre><code>(?=" + OUTPUT.pattern + ")", '<pre class="output"><code>', text)
    # a list where every item starts with a bold name gets air between the items
    lost = [name for name, picture in (pictures or {}).items() if picture not in text]
    if lost:
        raise SystemExit(f"no row for these pictures: {lost}")
    return re.sub(r"<ul>(?:\s*<li>(?:<p>)?<strong>(?:(?!</?ul>).)*?</li>)+\s*</ul>", lambda m: '<ul class="named">' + m[0][4:], text, flags=re.S)


def contents(text):
    """The h2 headings of a page as a list, or nothing for a short page."""
    found = [(i, plain(t)) for i, t in re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', text, re.S)]
    if len(found) < 3:
        return ""
    return ('<nav class="toc" aria-label="On this page"><h2>On this page</h2><ul>'
            + "".join(f'<li><a href="#{i}">{html.escape(t)}</a></li>' for i, t in found) + "</ul></nav>")


def figure(chart, caption):
    """Every chart on the site is drawn from made-up data, and its caption says so, because a picture can be seen without its page."""
    if "sample data" not in caption.lower():
        caption = f"{caption} Sample data."
    return f'<figure class="chart">{chart}<figcaption>{html.escape(caption)}</figcaption></figure>'


def at_end_of(text, anchor, extra):
    """Puts extra at the end of the section with this id."""
    start = text.index(f'<h2 id="{anchor}">')
    end = text.find("<h2 ", start + 4)
    end = len(text) if end < 0 else end
    return text[:end] + extra + text[end:]


def line_shapes():
    """Small pictures of the shapes a line of clicks can take. They are drawings of the idea, not data."""
    wobble = lambda i: 2.2 * math.sin(i * 2.1) + 1.4 * math.sin(i * 3.7)

    def draw(label, *lines):
        paths = ""
        for n, line in enumerate(lines):
            points = " ".join(f"{4 + i * 4:.0f},{66 - line(i) - wobble(i + 9 * n):.1f}" for i in range(60))
            paths += f'<polyline points="{points}" fill="none" stroke="var({"--up" if n == 0 else "--muted"})" stroke-width="2.5"/>'
        return f'<svg class="mini" viewBox="0 0 244 72" role="img" aria-label="{label}"><path d="M4 70H240" stroke="var(--axis)"/>{paths}</svg>'

    return {
        "Cliff on one date, every segment": draw("Two lines that fall on the same day", lambda i: 52 if i < 32 else 16, lambda i: 36 if i < 32 else 6),
        "Cliff or step on one segment only": draw("One line falls on one day and the other stays level", lambda i: 52 if i < 32 else 16, lambda i: 34),
        "Slow decline over weeks": draw("A line that falls a little every week", lambda i: 54 - i * .7),
        "Yearly repeat": draw("A line with the same rise and fall two times", lambda i: 30 + 20 * math.sin(i * math.pi / 15)),
        "Step inside an update window": draw("A line that steps down and stays down", lambda i: 50 - 24 / (1 + math.exp(-(i - 32) / 1.6))),
        "One or two days off the line": draw("A level line with one high day", lambda i: 60 if i == 32 else 24),
        "Clicks down, impressions flat": draw("Clicks fall while impressions stay level", lambda i: 46 - i * .55, lambda i: 54),
        "Page losses with a flat site total": draw("One group of pages falls as another rises", lambda i: 50 - 34 / (1 + math.exp(-(i - 30) / 4)), lambda i: 14 + 34 / (1 + math.exp(-(i - 30) / 4))),
    }
