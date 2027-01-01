"""Files with page addresses: a sitemap or a list from a CMS, old and new addresses of a move, and the links from a crawl.

Every tool names its columns differently, so the usual names are known here. An address is matched on url_key, never as it's written."""
import csv
import gzip
import os
import re
import urllib.parse
import xml.etree.ElementTree as ElementTree

from .config import ROOT

ADDRESS = ("url", "address", "page", "page url", "loc", "link", "permalink", "landing page", "landing page + query string", "page path", "page path and screen class", "full url")
PUBLISHED = ("published", "publish date", "published at", "date published", "date", "created", "created at")
OLD = ("old", "old url", "old address", "from", "source", "source url", "redirect from")
NEW = ("new", "new url", "new address", "to", "target", "target url", "destination", "destination url", "redirect to")
LINKING, LINKED = ("source", "source url", "from", "from url", "linking page"), ("destination", "destination url", "target", "target url", "to", "to url", "linked page")
PAIRS = (("source", "destination"), ("from", "to"), ("source url", "target url"), ("source url", "destination url"), ("from url", "to url"), ("source page", "target page"), ("linking page", "linked page"), ("referring page url", "target url"), ("referring url", "target url"))
MOST = 200_000_000


def url_key(url, host=""):
    """The address without the parts that differ between sources: http or https, capitals in the host, a default port, the
    #fragment and a slash at the end. The path and the query string keep their capitals. A path alone gets the host."""
    text = url.strip()
    if text.startswith("/") and not text.startswith("//"):
        text = f"https://{host}{text}"
    elif "://" not in text and not text.startswith("//"):
        text = "https://" + text
    parts = urllib.parse.urlsplit(text)
    netloc = re.sub(r":(80|443)$", "", parts.netloc.lower())
    # Letters outside ASCII are escaped, and an escape has capital letters, so both ways to write one are the same.
    same = lambda part: re.sub(r"%[0-9a-fA-F]{2}", lambda code: code[0].upper(), urllib.parse.quote(part, safe="/%:@!$&'()*+,;=~-._?"))
    return netloc + same(parts.path).rstrip("/") + ("?" + same(parts.query) if parts.query else "")


def segment_of(cfg, url):
    segments = cfg["segments"]
    return next((name for name in segments["order"] if re.search(segments["patterns"][name].replace("{host}", cfg.get("host", "").replace(".", "\\.")), url)), segments.get("other", "other"))


def is_address(text):
    """A whole address, a path, or an address without http in front. A name such as logo.png isn't one."""
    return bool(re.match(r"(?i)https?://\S.*$|/\S*$|(www\.[^\s/]+(/\S*)?|[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}/\S*)$", (text or "").strip()))


def found_at(path):
    """The file, from where you are or from the toolkit's folder."""
    full = os.path.expanduser(path)
    tries = [full] if os.path.isabs(full) else [os.path.abspath(full), os.path.join(ROOT, full)]
    for one in tries:
        if os.path.isfile(one):
            if os.path.getsize(one) > MOST:
                raise ValueError(f"{path} is over {MOST // 1_000_000}MB")
            return one
    raise ValueError(f"no file at {tries[0]}")


def sitemap(content, path):
    """[{url, lastmod}] of one sitemap."""
    # A DOCTYPE can define text that grows without end, and no sitemap has one.
    if b"<!DOCTYPE" in content.upper() or b"\x00" in content[:200]:
        raise ValueError(f"{path} isn't a sitemap this can read")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as error:
        raise ValueError(f"{path} can't be read as a sitemap: {error}")
    kind = root.tag.rpartition("}")[2]
    if kind == "sitemapindex":
        raise ValueError(f"{path} is a list of sitemaps. Use one of the sitemaps in it, or GSC-setup/basic_index_check.py, which reads them all")
    if kind != "urlset":
        raise ValueError(f"{path} isn't a sitemap")
    rows = []
    for entry in root:
        row = {child.tag.rpartition("}")[2]: (child.text or "").strip() for child in entry if "image" not in child.tag and "video" not in child.tag}
        if row.get("loc"):
            rows.append({"url": row["loc"], "lastmod": row.get("lastmod", "")[:10]})
    return rows


class Row(dict):
    """A row of a file with its number in a spreadsheet, for what is said about it."""
    place = None


def table(path):
    """(columns in small letters, rows as dicts). A file without headings has columns 0, 1, 2."""
    full = found_at(path)
    with open(full, "rb") as file:
        content = file.read()
    if content[:2] == b"\x1f\x8b":
        with gzip.open(full) as file:
            content = file.read(MOST + 1)
        if len(content) > MOST:
            raise ValueError(f"{path} is over {MOST // 1_000_000}MB")
    if content.lstrip(b"\xef\xbb\xbf \r\n\t")[:1] == b"<":
        return ["url", "lastmod"], sitemap(content, path)
    text = content.decode("utf-16" if content[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")
    numbered = [(n, line) for n, line in enumerate(text.splitlines(True), 1) if line.strip()]
    at, lines = [n for n, _line in numbered], [line for _n, line in numbered]
    while lines and lines[0].startswith("#"):             # Google Analytics puts notes above the table
        del lines[0], at[0]
    if not lines:
        raise ValueError(f"{path} is empty")
    told = re.fullmatch(r"sep=(.)\s*", lines[0]) if lines else None           # Excel writes this
    lines, at = (lines[1:], [n - 1 for n in at[1:]]) if told else (lines, at)
    if not lines:
        raise ValueError(f"{path} is empty")
    mark = told[1] if told else max(",;\t", key=lines[0].count)
    rows, places, read, broken, reader = [], [], 0, 0, csv.reader(lines, delimiter=mark if mark in lines[0] else ",")
    for row in reader:                                    # a line break inside quotes makes one row of two lines
        place, broken, read = at[read] - broken, broken + reader.line_num - read - 1, reader.line_num
        if any(cell.strip() for cell in row):
            rows.append([cell.strip() for cell in row])
            places.append(place)
    if any(is_address(cell) for cell in rows[0]):
        heads = [str(n) for n in range(len(rows[0]))]
    else:
        written = rows[0]
        heads, rows = [re.sub(r"[_\s]+", " ", cell).strip().lower() for cell in written], rows[1:]
        del places[0]
        for name in dict.fromkeys(filter(None, heads)):             # a spreadsheet leaves columns without a heading behind, and nothing reads those
            at = [n for n, head in enumerate(heads) if head == name]
            if len(at) > 1:
                places, names = (" and ".join([", ".join(parts[:-1]), parts[-1]]) for parts in ([str(n + 1) for n in at], [repr(written[n]) for n in at]))
                raise ValueError(f"{path}: columns {places} have the same heading {name!r} (written {names}), so it isn't clear which one to use. Rename or delete the ones you don't need")
    # Cells past the last heading are under None, as in csv.DictReader. Google Analytics writes "Grand total" there.
    out = [Row(zip(heads, row)) for row in rows]
    for one, row, place in zip(out, rows, places):
        one.place = place
        if any(row[len(heads):]):
            one[None] = row[len(heads):]
    return heads, out


def words_above(path):
    """The notes above the table of a Google Analytics export."""
    out = []
    with open(found_at(path), encoding="utf-8-sig", errors="replace") as file:
        for line in file:
            if line.strip() and not line.startswith("#"):
                break
            out.append(line)
    return "".join(out)


def column(heads, names, path, what):
    found = next((name for name in names if name in heads), None)
    if found is None:
        raise ValueError(f"{path} has no column for {what}: call it {names[0]!r} (it has {', '.join(heads) or 'none'})")
    return found


def is_file(row):
    """Whether a line of a crawl is an image or a script, or an address that didn't answer with a page."""
    kind, code = row.get("content type") or "", row.get("status code") or ""
    return bool(kind and "html" not in kind.lower() or re.fullmatch(r"\d{3}", code) and code != "200")


def pages_in(path, host="", left=None):
    """{url_key: {url, published}} from a sitemap, a CSV or a plain list. The date in a sitemap is when a page changed and not when it was
    published, so it isn't used.
    left is a dict that gets the number of lines and dates that couldn't be used."""
    left = {} if left is None else left
    left.update(files=0, addresses=0, dates=0)
    heads, rows = table(path)
    where = "0" if heads[0] == "0" else column(heads, ADDRESS, path, "the address")
    when, out = next((name for name in PUBLISHED if name in heads), None), {}
    for row in rows:
        if not is_address(row.get(where)):
            left["addresses"] += 1
        elif is_file(row):
            left["files"] += 1
        else:
            day = (row.get(when) or "")[:10] if when else ""
            known = bool(re.fullmatch(r"\d{4}-\d\d-\d\d", day))
            left["dates"] += bool(day) and not known
            out.setdefault(url_key(row[where], host), {"url": row[where] if "://" in row[where] or row[where].startswith("/") else f"https://{row[where]}", "published": day if known else ""})
    if not out:
        raise ValueError(f"{path} has no addresses in it")
    return out


def moves_in(path, host="", same=None, left=None):
    """{old key: (old address, new key, new address)}. An old page that goes to one that moved again gets the last address. same is a list that
    gets the old addresses that are the new one apart from http, https or a slash, and left one that gets the rows without two addresses."""
    same, left = [] if same is None else same, [] if left is None else left
    heads, rows = table(path)
    old, new = ("0", "1") if heads[0] == "0" else (column(heads, OLD, path, "the old address"), column(heads, NEW, path, "the new address"))
    out = {}
    for row in rows:
        if not (is_address(row.get(old)) and is_address(row.get(new))):
            left.append((row.get(old) or "", row.get(new) or ""))
            continue
        key, target = url_key(row[old], host), url_key(row[new], host)
        if out.get(key, (None, target))[1] != target:
            raise ValueError(f"{path}: {row[old]} goes to two addresses")
        if key != target:
            out[key] = (row[old], target, row[new])
        else:
            same.append(row[old])
    if not out and same:
        raise ValueError(f"{path}: the old and new addresses are the same apart from http, https or a slash at the end. Those are counted as one page, so there's nothing to compare")
    if not out:
        raise ValueError(f"{path} has no moves in it: each row needs an old address and a new one")
    for key in list(out):
        first, seen = out[key], {key}
        while out[key][1] in out:
            if out[key][1] in seen:
                raise ValueError(f"{path}: {first[0]} goes round in a circle")
            seen.add(out[key][1])
            out[key] = (first[0], *out[out[key][1]][1:])
    return out


def links_in(path, host=""):
    """{(key of the page with the link, key of the page it goes to)} from a crawler's list of links. Images, scripts and links from a page to itself are left out."""
    heads, rows = table(path)
    pair = next((both for both in PAIRS if both[0] in heads and both[1] in heads), None)            # Target can be where a link opens, so the two have to belong together
    linking, linked = ("0", "1") if heads[0] == "0" else pair or (column(heads, LINKING, path, "the page with the link"), column(heads, LINKED, path, "the page it goes to"))
    out = set()
    for row in rows:
        if (row.get("type") or "hyperlink").lower() in ("hyperlink", "ahref", "a", "link") and is_address(row.get(linking)) and is_address(row.get(linked)):
            pair = url_key(row[linking], host), url_key(row[linked], host)
            if pair[0] != pair[1]:
                out.add(pair)
    if not out:
        raise ValueError(f"{path} has no links between pages in it")
    return out


def path_of(cfg, name, what):
    """The file from --file or from "files" in the config."""
    path = cfg.get("_file") or (cfg.get("files") or {}).get(name)
    if not path:
        raise ValueError(f'this needs {what}: add --file, or "files": {{"{name}": "..."}} in the config')
    return path
