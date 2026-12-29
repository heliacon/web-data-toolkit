"""Files with page addresses: a sitemap or a list from a CMS, old and new addresses of a move, and the links from a crawl.

Every tool names its columns differently, so the usual names are known here. An address is matched on url_key, never as it's written."""
import csv
import gzip
import os
import re
import urllib.parse
import xml.etree.ElementTree as ElementTree

from .config import ROOT

ADDRESS = ("url", "address", "page", "page url", "loc", "link", "permalink", "landing page", "full url")
PUBLISHED = ("published", "publish date", "published at", "date published", "date", "created", "created at")
OLD = ("old", "old url", "old address", "from", "source", "source url", "redirect from")
NEW = ("new", "new url", "new address", "to", "target", "target url", "destination", "destination url", "redirect to")
LINKING, LINKED = ("source", "source url", "from", "from url", "linking page"), ("destination", "destination url", "target", "target url", "to", "to url", "linked page")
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
    return bool(re.match(r"https?://\S+$|/\S*$", (text or "").strip()))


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
    lines = [line for line in text.splitlines(True) if line.strip()]
    if not lines:
        raise ValueError(f"{path} is empty")
    mark = max(",;\t", key=lines[0].count)
    rows = [[cell.strip() for cell in row] for row in csv.reader(lines, delimiter=mark if mark in lines[0] else ",") if any(cell.strip() for cell in row)]
    if any(is_address(cell) for cell in rows[0]):
        heads = [str(n) for n in range(len(rows[0]))]
    else:
        heads, rows = [re.sub(r"[_\s]+", " ", cell).strip().lower() for cell in rows[0]], rows[1:]
    return heads, [dict(zip(heads, row)) for row in rows]


def column(heads, names, path, what):
    found = next((name for name in names if name in heads), None)
    if found is None:
        raise ValueError(f"{path} has no column for {what}: call it {names[0]!r} (it has {', '.join(heads) or 'none'})")
    return found


def pages_in(path, host=""):
    """{url_key: {url, published}} from a sitemap, a CSV or a plain list. The date in a sitemap is when a page changed and not when it was
    published, so it isn't used."""
    heads, rows = table(path)
    where = "0" if heads[0] == "0" else column(heads, ADDRESS, path, "the address")
    when, out = next((name for name in PUBLISHED if name in heads), None), {}
    for row in rows:
        if is_address(row.get(where)):
            day = (row.get(when) or "")[:10] if when else ""
            out.setdefault(url_key(row[where], host), {"url": row[where], "published": day if re.fullmatch(r"\d{4}-\d\d-\d\d", day) else ""})
    if not out:
        raise ValueError(f"{path} has no addresses in it")
    return out


def moves_in(path, host=""):
    """{old key: (old address, new key, new address)}. An old page that goes to one that moved again gets the last address."""
    heads, rows = table(path)
    old, new = ("0", "1") if heads[0] == "0" else (column(heads, OLD, path, "the old address"), column(heads, NEW, path, "the new address"))
    out = {}
    for row in rows:
        if not (is_address(row.get(old)) and is_address(row.get(new))):
            continue
        key, target = url_key(row[old], host), url_key(row[new], host)
        if out.get(key, (None, target))[1] != target:
            raise ValueError(f"{path}: {row[old]} goes to two addresses")
        if key != target:
            out[key] = (row[old], target, row[new])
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
    linking, linked = ("0", "1") if heads[0] == "0" else (column(heads, LINKING, path, "the page with the link"), column(heads, LINKED, path, "the page it goes to"))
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
