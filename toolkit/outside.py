"""Search Console next to a file from somewhere else: Google Analytics, the pages you want for each search, what a page cost and earned, and
visits from AI assistants. Nothing is fetched. Each report reads one file from --file or from "files" in the config."""
import datetime as dt
import gzip
import re
import statistics
import urllib.parse

from . import insights as I
from . import lists
from . import reports as R
from .reports import D, NAMED_NOTE, SITE, URL, Report, named, pct

SESSIONS = ("sessions", "visits", "engaged sessions", "total users", "active users", "users", "entrances")
QUERY = ("query", "keyword", "search", "search term", "search query", "top queries")
EVENTS = ("key events", "conversions", "goals", "leads", "orders", "sales", "transactions")
REVENUE, COST, MARGIN = ("revenue", "total revenue", "purchase revenue", "value", "income"), ("cost", "costs", "spend", "price"), ("margin", "margin %", "margin pct")
NOT_THERE = "not in your file"
FEW, WORTH = 20, 10                             # clicks before a page's ratio says anything, and conversions before a rate does


TOTAL = re.compile(r"\s*(grand )?totals?\s*:?\s*", re.I)


def total_line(row, *columns):
    """Whether a row is the line with the total. Google Analytics writes its name past the last heading."""
    return any(TOTAL.fullmatch(cell or "") for cell in [*(row.get(name) for name in columns), *row.get(None, ())])


def and_more(written, most=3):
    """The first few cells as they're written in the file, for a note about rows that are left out."""
    return ", ".join(repr(text or "") for text in written[:most]) + (f" and {len(written) - most} more" if len(written) > most else "")


LACKS = {"date": ("row has no date and is left out", "rows have no date and are left out"), "source": ("row has no source and is left out", "rows have no source and are left out")}
EMPTY = ("", "-", "--", "\u2013", "\u2014", "n/a", "#n/a", "na", "nan", "none", "null")
# The ways a currency is written, and what each one is. Other letters are refused, because 12k isn't 12.
SAME = {"$": "USD", "US$": "USD", "$US": "USD", "\u20ac": "EUR", "EURO": "EUR", "EUROS": "EUR", "\u00a3": "GBP", "\u00a5": "JPY", "\u20b9": "INR", "\u20a9": "KRW", "\u20ba": "TRY", "\u20bd": "RUB", "R$": "BRL", "A$": "AUD",
        "AU$": "AUD", "C$": "CAD", "CA$": "CAD", "NZ$": "NZD", "HK$": "HKD", "S$": "SGD", "NT$": "TWD", "MX$": "MXN", "\u20aa": "ILS", "\u20ab": "VND", "\u20b1": "PHP", "\u0e3f": "THB", "\u20b4": "UAH", "\u20a6": "NGN", "\u09f3": "BDT", "R": "ZAR", "RM": "MYR"}
SHORT = {"RS": "INR", "KR": "kr", "Z\u0141": "PLN", "ZL": "PLN", "K\u010c": "CZK", "FT": "HUF", "TL": "TRY", "LEI": "RON", "RP": "IDR", "FR": "CHF", "SFR": "CHF", "\u0420\u0423\u0411": "RUB"}          # these can have a point after them
CODES = ("AED ARS AUD BDT BGN BRL CAD CHF CLP CNY COP CZK DKK EGP EUR GBP HKD HUF IDR ILS INR ISK JPY KES KRW KWD MAD MXN MYR NGN NOK NZD PEN PHP PKR PLN QAR RON RSD RUB SAR SEK SGD THB TRY TWD UAH USD VND ZAR").split()
either = lambda names: "|".join(sorted(map(re.escape, names), key=len, reverse=True))
MONEY = rf"(?:(?:{either(SHORT)})\.?|{either((*SAME, *CODES))})"               # in $.50 the point belongs to the number
SHAPE = re.compile(rf"(?P<sign>[-+])?(?P<front>{MONEY})?(?P<open>\()?(?P<within>-)?(?P<middle>{MONEY})?(?P<inner>-)?(?P<digits>\d[\d.,]*|[.,]\d+)(?P<power>e[+-]?\d{{1,2}})?(?P<after>%|{MONEY})?(?P<close>\))?", re.I)


# A space or an apostrophe between digits only groups thousands: 1 234 567 and 1'234, but not 12 34 or 1234 567.
BAD_GROUPS = re.compile(r"\d[\s'\u2019]+(?!\d{3}(?!\d))\d|(?:\d{4}|[.,]\d+)[\s'\u2019]+\d")


def tidied(text):
    """The cell without spaces. A space shows whose point it is: EUR. 500 is 500 and Rs .50 is a half."""
    text = re.sub(r"(?<=[^\W\d_])\.?\s+(?=[.,]\d)", "0", (text or "").replace("\u2212", "-"))
    return re.sub(r"(?<=[^\W\d_])\.\s+(?=\d)|[\s'\u2019]", "", text)


def currency(text):
    """The currency in a cell, so that \u00a3 and GBP are the same one, or None."""
    hit = SHAPE.fullmatch(tidied(text))
    names = {name.upper().rstrip(".") for name in (hit["front"], hit["middle"], hit["after"]) if name and name != "%"} if hit else set()
    if len(names) > 1:                                        # in "$5 CAD" the code says which dollar it is
        names -= {"$"} if any(name.endswith("D") for name in names & set(CODES)) else {"\u00a5"} if "CNY" in names else set()
    return " and ".join(sorted({{**SAME, **SHORT}.get(name, name) for name in names})) or None


def number(text, path, what, whole=False, comma=False, percent=False):
    """A number however it's written: 1,234.50 or 1.234,50 or \u00a312, (120.00) for -120 and 1e3 for 1,000. None for an empty cell or a dash.
    Anything else is refused, because a guess would end up in a total. 1.234 is 1,234 when the column only has whole numbers in it, or
    when comma says that the file writes 0,5 for a half. percent allows a % sign."""
    tidy = tidied(text)
    if re.sub(MONEY, "", tidy, count=1, flags=re.I).lower() in EMPTY or tidy.lower() in EMPTY:          # "$ -" is how accounts write nothing
        return None
    hit = SHAPE.fullmatch(tidy)
    wrong = ValueError(f"{path}: {text!r} isn't a number for {what}")
    if BAD_GROUPS.search((text or "").strip()):
        raise wrong
    if not hit or bool(hit["open"]) != bool(hit["close"]) or sum(bool(hit[name]) for name in ("open", "sign", "within", "inner")) > 1 or hit["front"] and hit["middle"] or hit["after"] == "%" and not percent:
        raise wrong
    plain = hit["digits"]
    if (whole or comma) and re.fullmatch(r"[1-9]\d{0,2}(\.\d{3})+", plain):
        plain = plain.replace(".", "")
    elif not comma and re.fullmatch(r"[1-9]\d{0,2}(,\d{3})+(\.\d+)?", plain):
        plain = plain.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+,\d+|\d{1,3}(\.\d{3}){2,}", plain):
        plain = plain.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d*,\d+", plain):
        plain = plain.replace(",", ".")
    try:
        value = float(plain + (hit["power"] or ""))
    except ValueError:
        raise wrong from None
    return -value if hit["open"] or hit["sign"] == "-" or hit["within"] or hit["inner"] else value


def is_amount(cell):
    """Whether a cell has an amount in it or looks like somebody meant one, such as 12x. The name of a column can have a number in it too: GA4 sessions, Week 1, 30 days."""
    try:
        number(cell, "", "")
        return True
    except ValueError:
        return bool(re.match(r"[-+(]?\d", cell)) and len(re.findall(r"[^\W\d_]", cell)) < 4 and not re.search(r"\d[\s-]?d(ay)?s?\b", cell, re.I)


def is_day(cell):
    try:
        return bool(cell and day_in(cell, ""))
    except ValueError:
        return False


def starts_a_table(cells):
    """Whether a row after a note has headings: every cell filled, no amount, no day, no whole address and no path in front. A row that can't be read isn't a heading, or the rest of the file would go without a word."""
    if len(cells) < 2 or not all(cells) or lists.is_address(cells[0]) or any("://" in cell or is_day(cell) for cell in cells):
        return False
    years = len(set(cells[1:])) > 1 and all(re.fullmatch(r"20\d\d", cell) for cell in cells[1:])                       # Country,2026,2025
    return years or not any(map(is_amount, cells[1:]))


def first_table(rows, goes_on=None):
    """The rows of the first table, without the lines of text that start with #. Google Analytics puts those between its tables, and the next table
    isn't about the same thing. Its lines have the dates of the next table in them, or headings follow. After a note of your own the rows go on.
    goes_on says whether a row can only be from the first table. While one of those follows, nothing ends it."""
    cells = [[cell or "" for cell in row.values() if isinstance(cell, str)] for row in rows]
    out, n = [], 0
    while n < len(rows):
        if not re.match(r"#(\s|-|$)", cells[n][0]) or any(cells[n][1:]):               # "# 1002" can also be the number of an order
            out.append(rows[n])
            n += 1
            continue
        ruled = dated = False
        while n < len(rows) and (re.match(r"#(\s|-|$)", cells[n][0]) and (ruled or not any(cells[n][1:]))):
            ruled = ruled or bool(re.match(r"#\s*-{3}", cells[n][0]))
            dated = dated or bool(re.match(r"#\s*(start|end) date:\s*\d{8}\s*$", cells[n][0], re.I))
            n += 1
        if (dated or n < len(rows) and starts_a_table([*cells[n], *rows[n].get(None, ())])) and not (goes_on and any(map(goes_on, rows[n:]))):
            break
    return out


SPLIT = "more cells than there are headings, so an amount with a comma in it needs quotes, or the last column needs a heading"


def too_long(row, heads):
    """Whether a row goes on past the last heading. 1,234.50 without quotes does that, and then it's read as 1 and every cell after it has moved."""
    return any(row.get(None, ())) or not heads[-1] and bool(row.get(""))


def refuse_too_long(rows, heads, path):
    row = next((row for row in rows if too_long(row, heads)), None)
    if row:
        raise ValueError(f"{path}: row {row.place} has {SPLIT}")


def visits_of(row, count, path, name):
    """The visits in a row. An empty cell isn't the same as none, so it stops there."""
    try:
        visits = number(row.get(count), path, count, whole=True)
    except ValueError as error:
        raise ValueError(f"{error} for {name!r}") from None
    if currency(row.get(count)):
        raise ValueError(f"{path}: {count} is {row.get(count)!r} for {name!r}, and that's money and not a count. See whether the columns have shifted")
    if visits is None:
        raise ValueError(f"{path}: {count} is empty for {name!r}. Write 0 if there were none, or leave the row out")
    if visits < 0 or visits != int(visits):
        raise ValueError(f"{path}: {count} is {row.get(count)!r} for {name!r}, and a count is a whole number from 0")
    return visits


def sold_of(text, path, column, comma=False):
    """The key events or sales in a cell, or None when it's empty. Google Analytics shares one between visits, so it can be a fraction. It can't be
    money, and it can't be below zero: a sale that was cancelled belongs in the count and not next to it."""
    sold = number(text, path, column, comma=comma)
    if currency(text):
        raise ValueError(f"{path}: {column} is {text!r}, and that's money and not a count. If the column has amounts in it, call it revenue")
    if sold is not None and sold < 0:
        raise ValueError(f"{path}: {column} is below zero ({text}). It's a count, so take cancelled ones off it or leave the row out")
    return sold


def not_sessions(count):
    """A note when the file counts people or something else and not visits."""
    return [] if count in ("sessions", "visits") else [f"CHECK: your file has {count!r} and not sessions, so every figure for sessions or visits here is that. One person can come more than once"]


def thousands_or_not(rows, columns, path):
    """Stops when 1.234 can be 1,234 or a bit over 1, because nothing else in the file has a decimal point or a decimal comma."""
    if with_commas(rows, columns):
        return
    values = [re.sub(r"[^\d.,\-]", "", row.get(column) or "") for row in rows for column in columns if column]
    dotted = [value for value in values if re.fullmatch(r"-?\d*\.\d+", value)]
    if dotted and all(re.fullmatch(r"-?[1-9]\d{0,2}\.\d{3}", value) for value in dotted):
        raise ValueError(f"{path}: {dotted[0]} can be {dotted[0].replace('.', '')} or a bit over {dotted[0].split('.')[0]}, so write it as {dotted[0].replace('.', '')} or with two decimals")


def still_in(a, excluded):
    """A note when days are left out of the search data that a file without dates still has."""
    out = sum(str(a[0]) <= str(day) <= str(a[1]) for day in excluded or ())
    return [f"CHECK: {out} day{' is' if out == 1 else 's are'} left out of the search data and your file still has {'it' if out == 1 else 'them'}, so the clicks are too low next to the file. Leave out --exclude (and exclude_days in the config)"] if out else []


def with_commas(rows, columns):
    """Whether these columns have a comma where English has a point, as in 12,50 or 1.234,50."""
    return any(re.search(r"\d,\d{1,2}\D*$|\.\d{3},\d+\D*$", row.get(column) or "") for row in rows for column in columns if column)


def whole_file(*allowed):
    """A plan that refuses the filters that would only change one side, because the file is about the whole site."""
    def plan(cfg, start, end, compare, opts):
        for name in R.FILTERS:
            if opts.get(name) and name not in allowed:
                raise ValueError(f"--{name} can't be used here, because your file has the whole site in it and only the Search Console side would change")
        return I.only_current(cfg, start, end, compare, opts)
    return plan


def file_dates(path, a):
    """What the notes above a Google Analytics table say about its dates, against the dates asked for."""
    listed = re.findall(r"(?m)^#.*?\b(20\d{6})\b(?:\D+(20\d{6})\b)?", lists.words_above(path))
    dates, wanted = sorted(day for pair in listed for day in pair if day), [str(day).replace("-", "") for day in a]
    if not dates:
        return ["the file doesn't say which dates it's for, so make sure they're the same as yours"]
    return [f"CHECK: the file says {dates[0]} to {dates[-1]} and your dates are {wanted[0]} to {wanted[1]}, so export it again for the same dates"] if [dates[0], dates[-1]] != wanted else []


def pages_sql(cfg, d, a, b, excluded, st):
    return f"SELECT url, SUM(clicks) AS clicks, SUM(impressions) AS impressions FROM {d.table(URL)} WHERE {R._common(cfg, d, a, a, excluded, st)} GROUP BY 1"


def by_key(raw, host, short):
    """{url_key: [page, clicks, impressions]}. short leaves the part after ? out."""
    out = {}
    for row in raw:
        if row["url"]:
            page = I.page_of(row["url"]).split("?")[0] if short else I.page_of(row["url"])
            one = out.setdefault(lists.url_key(page, host), [page, 0, 0])
            one[1], one[2] = one[1] + (row["clicks"] or 0), one[2] + (row["impressions"] or 0)
    return out


def missing(ndays, a, excluded):
    """For the site table. fetch.page_gaps says it for the page table."""
    have, want = ndays.get(SITE, {}).get("now", 0), R.calendar_days(a, excluded)
    return [f"CHECK: there's search data on {have} of the {want} days, so the clicks are too low next to the file"] if have < want else []


def find(heads, names):
    return next((name for name in names if name in heads), None)


# ---------- Google Analytics ----------

def analytics(cfg):
    path = lists.path_of(cfg, "analytics", "a landing page export from Google Analytics")
    heads, rows = lists.table(path)
    where, count = lists.column(heads, lists.ADDRESS, path, "the landing page"), lists.column(heads, SESSIONS, path, "the sessions")
    host, out, unknown, blank, rows = cfg.get("host", ""), {}, 0, [], first_table(rows)
    refuse_too_long([row for row in rows if row.get(where) and not total_line(row, where)], heads, path)
    for row in rows:
        if total_line(row, where) or not lists.is_address(row.get(where)) and not (row.get(count) or "").strip():
            continue
        visits = visits_of(row, count, path, row.get(where) or "a row without a page")
        if lists.is_address(row.get(where)):
            one = out.setdefault(lists.url_key(row[where], host), [row[where], 0])
            one[1] += visits
        elif row.get(where):                             # (not set)
            unknown += visits
        else:
            blank.append(visits)
    named = sum(one[1] for one in out.values()) + unknown
    total = next((visits for visits in reversed(blank) if visits == named + sum(blank) - visits), 0)           # one that has the sum of all the others is the line with the total
    unknown += sum(blank) - total
    if not out:
        raise ValueError(f"{path} has no landing pages in it")
    if any("?" in key for key in out):
        return path, count, out, unknown, False
    return path, count, out, unknown, True


def derive_analytics(raw, cfg, a, b, excluded, ndays):
    path, count, visits, unknown, short = analytics(cfg)
    pages = by_key(raw, cfg.get("host", ""), short)
    if not pages:
        raise ValueError("there's no search data in these dates")
    together = pages.keys() & visits.keys()
    if not together:
        raise ValueError("none of the landing pages are in the search data, so compare an address in your file with one in Search Console. Paths need host in the config")
    ratios = [visits[key][1] / pages[key][1] for key in together if pages[key][1] >= FEW]
    usual = statistics.median(ratios) if ratios else None              # 0 when at least half of the pages have no sessions, and None without a page to go by
    out = []
    for key in pages.keys() | visits.keys():
        page, clicks, shown = pages.get(key) or (visits[key][0], 0, 0)
        came = visits[key][1] if key in visits else None                # no row in the file isn't the same as a row with 0
        ratio = came / clicks if clicks and came is not None else None
        state = ("only in Google Analytics" if key not in pages else NOT_THERE if came is None and clicks else "too few to tell" if clicks < FEW else "clicks but no sessions" if not came else
                 "nothing to compare with" if not usual else "far fewer sessions than usual" if ratio < usual / 2 else "far more sessions than usual" if ratio > usual * 2 else "as usual")
        out.append({"level": "page", "page": page, "state": state, "clicks": clicks, "sessions": None if came is None else round(came), "sessions_per_100_clicks": round(100 * ratio, 1) if ratio is not None else None})
    order = ["clicks but no sessions", "far fewer sessions than usual", "far more sessions than usual", "nothing to compare with", NOT_THERE, "only in Google Analytics", "as usual", "too few to tell"]
    out.sort(key=lambda row: (order.index(row["state"]), -max(row["clicks"], row["sessions"] or 0), row["page"]))
    clicks, sessions = sum(row["clicks"] for row in out), sum(row["sessions"] or 0 for row in out)
    absent = [row["clicks"] for row in out if row["state"] == NOT_THERE]
    # The rate is for the pages that are in both, because the others are missing one of the two numbers.
    both = [sum(side[key][1] for key in together) for side in (pages, visits)]
    top = [{"level": "all", "page": "", "state": "every page", "clicks": clicks, "sessions": sessions, "sessions_per_100_clicks": None},
           {"level": "all", "page": "", "state": "pages in both", "clicks": both[0], "sessions": round(both[1]), "sessions_per_100_clicks": pct(both[1], both[0], 1)}]
    few_have = f"at least half of your {len(ratios)} pages with {FEW} clicks or more have none" if len(ratios) > 1 else f"the only page with {FEW} clicks or more has none"
    broken = sum(row["state"] in ("clicks but no sessions", "far fewer sessions than usual") for row in out)
    return top + out, still_in(a, excluded) + file_dates(path, a) + [*not_sessions(count), *([f"{broken} page{'' if broken == 1 else 's'} with clicks and hardly any sessions: see first whether the Google Analytics tag is on {'it' if broken == 1 else 'them'}"] if broken else []),
        *([f"{len(absent)} page{' has' if len(absent) == 1 else 's have'} clicks ({sum(absent):,} in all) and no row in your file, so there's nothing to say about {'its' if len(absent) == 1 else 'their'} sessions. See whether the export has every row, and whether Google Analytics has the page under another address"] if absent else []),
        "only in Google Analytics means that this address isn't in the search data for these dates. It may have had no impressions, which is normal for a page such as a login, or it shows the page under another address", f"usual is {100 * usual:.0f} sessions for 100 clicks, the middle of your pages with {FEW} clicks or more. Far is half of that or double" if usual else
        f"usual is 0 sessions, because {few_have}. See whether the file is the right one and the tag works before you look at single pages" if ratios else
        f"no page that's in both has {FEW} clicks or more, so nothing says what's usual",
        "the first row is every page on either side and has no rate, because some pages only have one of the two numbers. The second row is the pages in both, with their rate",
        f"sessions is the column {count!r} of your file" + (f", and {unknown:,.0f} of them had no landing page, which is a session where Google Analytics recorded no page view" if unknown else ""),
        "the two never match. A click is one press on a result, and a session can start without one or have several. People who refuse cookies or block scripts are clicks and not sessions",
        "Search Console days are in Pacific Time and Google Analytics uses your own time zone. If the file has Organic Search and not only Google, other search engines are in it", "Search Console gives the clicks to the canonical page, and Google Analytics to the page that loaded",
        *(["the part of an address after ? is left out on both sides, because your file doesn't have it"] if short else []), *([] if cfg.get("engine") == "bigquery" else ["the clicks leave out searches Google doesn't name, so the real number of sessions for 100 clicks is lower"])]


# ---------- the page you want for a search ----------

def targets(cfg, left=None):
    """{search: the page you want}. left is a list that gets the searches without a page that can be read."""
    path = lists.path_of(cfg, "targets", "a file with your searches and the page you want for each")
    heads, rows = lists.table(path)
    search, page = lists.column(heads, QUERY, path, "the search"), lists.column(heads, ("target", "target page", "target url", "wanted page", *lists.ADDRESS), path, "the page")
    out = {}
    for row in rows:
        if row.get(search) and lists.is_address(row.get(page)):
            query = R.typed(row[search])
            if lists.url_key(out.setdefault(query, row[page]), cfg.get("host", "")) != lists.url_key(row[page], cfg.get("host", "")):
                raise ValueError(f"{path}: {query!r} has two pages, so it's not clear which one you want")
        elif left is not None:
            left.append(row.get(search) or row.get(page))
    if not out:
        raise ValueError(f"{path} has no searches with a page in it")
    if len(out) > 1000:
        raise ValueError(f"{path} has {len(out):,} searches, and this takes 1,000 at a time")
    return out


def plan_targets(cfg, start, end, compare, opts):
    if opts.get("search_type") in R.NO_QUERIES:
        raise ValueError("Discover and Google News have no searches")
    targets(cfg)
    return whole_file("device", "country")(cfg, start, end, compare, opts)


def targets_sql(cfg, d, a, b, excluded, st):
    return (f"SELECT query, url, SUM(clicks) AS clicks, SUM(impressions) AS impressions, {R.positions('sum_position')} FROM {d.table(URL)} "
            f"WHERE {R._common(cfg, d, a, a, excluded, st)} AND {named(d)} AND query IN ({', '.join(d.string(query) for query in sorted(targets(cfg)))}) GROUP BY 1, 2")


def derive_targets(raw, cfg, a, b, excluded, ndays):
    left = []
    host, wanted, found, out = cfg.get("host", ""), targets(cfg, left), {}, []
    if not raw and not R.has_page_data(ndays):
        raise ValueError("there's no search data in these dates")
    for row in raw:
        cell = found.setdefault(row["query"], {}).setdefault(lists.url_key(row["url"], host), [I.page_of(row["url"]), 0, 0, 0.0, 0])
        for index, value in enumerate((row["clicks"], row["impressions"], row["position_sum"], R.placed(row)), 1):
            cell[index] += value or 0
    for query, page in wanted.items():
        pages, key = found.get(query, {}), lists.url_key(page, host)
        shown = sum(cell[2] for cell in pages.values())
        mine, first = pages.get(key), max(pages, key=lambda name: (pages[name][2], name)) if shown else None
        tied = sorted(name for name in pages if pages[name][2] == pages[first][2]) if shown else []
        state = "not seen" if not shown else "level with another page" if len(tied) > 1 and key in tied else "the right page" if first == key else "another page, and yours shows too" if mine and mine[2] else "another page"
        spot = lambda cell: round(cell[3] / cell[4] + 1, 1) if cell and cell[4] else None
        lead = pages.get(first)
        out.append({"state": state, "query": query, "clicks": sum(cell[1] for cell in pages.values()), "impressions": shown, "wanted_page": page, "wanted_share_pct": pct(mine[2] if mine else 0, shown, 1), "wanted_position": spot(mine),
                    "page_shown": " | ".join(pages[name][0] for name in tied), "shown_share_pct": pct(lead[2], shown, 1) if lead else None, "shown_position": spot(lead), "pages": len(pages)})
    order = ["another page", "another page, and yours shows too", "level with another page", "not seen", "the right page"]
    out.sort(key=lambda row: (order.index(row["state"]), -row["impressions"], row["query"]))
    return out, [*([f"CHECK: {len(left)} row{'' if len(left) == 1 else 's'} of your file {'has' if len(left) == 1 else 'have'} no search or no page that can be read, and {'is' if len(left) == 1 else 'are'} left out: {and_more(left)}"] if left else []),
                 f"{sum(row['state'].startswith('another') for row in out)} of your {len(out)} searches show another page more often than the one you want",
                 "page_shown is the page with most impressions for the search in these dates, or all of them when they're level. Google can be right: look at what people want from that search before you change anything",
                 "not seen means that Google didn't name the search in these dates or never showed you for it", "only the search exactly as written counts, so add the ones close to it"]


# ---------- what a page cost and earned ----------

def worth(cfg, left=None):
    """What each page cost and earned. left is a list that gets (what the row has for an address, its amounts) for the rows that are in no page."""
    path = lists.path_of(cfg, "value", "a file with what each page cost and earned")
    heads, rows = lists.table(path)
    where = lists.column(heads, lists.ADDRESS, path, "the address")
    columns = {"cost": find(heads, COST), "revenue": find(heads, REVENUE), "conversions": find(heads, EVENTS), "margin": find(heads, MARGIN)}
    if not columns["cost"] and not columns["revenue"] and not columns["conversions"]:
        raise ValueError(f"{path} needs a column called cost, revenue or conversions (it has {', '.join(heads)})")
    rows = [row for row in first_table(rows) if not total_line(row, where)]
    refuse_too_long([row for row in rows if row.get(where)], heads, path)
    if left is not None:
        left += [(row.get(where), {name: row[columns[name]] for name in ("cost", "revenue", "conversions") if columns[name] and re.search("[1-9]", row.get(columns[name]) or "")}) for row in rows if not lists.is_address(row.get(where))]
    rows = [row for row in rows if lists.is_address(row.get(where))]
    thousands_or_not(rows, (columns["cost"], columns["revenue"], columns["conversions"]), path)
    money = sorted({name for row in rows for column in ("cost", "revenue") if columns[column] and (name := currency(row.get(columns[column])))})
    if len(money) > 1:
        raise ValueError(f"{path} has {' and '.join(money)} in it, and amounts in two currencies can't be added up")
    out, comma, partly = {}, with_commas(rows, columns.values()), set()
    margins = [value for row in rows if columns["margin"] and (value := number(row.get(columns["margin"]), path, columns["margin"], comma=comma, percent=True)) is not None]
    signs = any("%" in (row.get(columns["margin"]) or "") for row in rows)
    part = 1 if not signs and any(0 < value < 1 for value in margins) and max(margins) <= 1 else 100              # 0.4 or 40, and the whole column decides
    plain = [row[columns["margin"]] for row in rows if columns["margin"] and "%" not in (row.get(columns["margin"]) or "%")]
    mixed = part == 100 and any(0 < (number(text, path, columns["margin"], comma=comma, percent=True) or 0) < 1 for text in plain)
    for row in rows:
        one = out.setdefault(lists.url_key(row[where], cfg.get("host", "")), {"page": row[where], "cost": None, "revenue": None, "conversions": None, "gross": None})
        got = {name: None if not column else sold_of(row.get(column), path, column, comma) if name == "conversions" else number(row.get(column), path, column, comma=comma, percent=name == "margin") for name, column in columns.items()}
        if (got["cost"] or 0) < 0:                          # accounts write a cost as (120.00) and a refund the same way, and the two differ by twice the amount
            raise ValueError(f"{path}: a cost is below zero ({row[columns['cost']]}). Write what you spent without a minus or brackets")
        got["gross"] = None
        if got["margin"] is not None and not 0 <= got["margin"] <= 100:
            raise ValueError(f"{path}: a margin is a percentage from 0 to 100")
        if got["revenue"] is not None and (got["margin"] is not None or not columns["margin"]):
            got["gross"] = got["revenue"] * (got["margin"] / part if columns["margin"] else 1)
        elif got["revenue"] is not None:
            partly.add(id(one))                          # one of its lines has no margin, so its return isn't known
        for name in ("cost", "revenue", "conversions", "gross"):
            if got[name] is not None:
                one[name] = (one[name] or 0) + got[name]
    if not out:
        raise ValueError(f"{path} has no pages in it")
    for one in out.values():
        one["gross"] = None if id(one) in partly else one["gross"]
    return out, columns, mixed, None if not columns["margin"] or signs or not margins else part


def derive_worth(raw, cfg, a, b, excluded, ndays):
    host = cfg.get("host", "")
    left = []
    known, columns, mixed, unit = worth(cfg, left)
    left = [(where, amounts) for where, amounts in left if amounts]
    pages = by_key(raw, host, False)
    if not pages.keys() & known.keys():
        raise ValueError("none of the pages in the file are in the search data, so look at the addresses first")
    tidy, out, groups = lambda value: None if value is None else round(value, 2), [], {}

    def line(level, page, keys):
        parts, clicks = [known[key] for key in keys], sum(pages[key][1] for key in keys if key in pages)
        earned = [key for key in keys if known[key]["revenue"] is not None]
        # The rate needs both numbers of a page. Money without clicks to go with it would make every click look worth more.
        rated, apart = [key for key in earned if key in pages], [known[key] for key in earned if key not in pages]
        rated_clicks = sum(pages[key][1] for key in rated)
        total = lambda name, rows: None if all(one[name] is None for one in rows) else sum(one[name] or 0 for one in rows)
        sure = [one for one in parts if one["gross"] is not None and one["revenue"]]
        both = [one for one in parts if one["cost"] is not None and one["gross"] is not None]
        cost, gross = total("cost", both) if both else None, total("gross", both) if both else None
        sold = total("conversions", parts)
        return {"level": level, "page": page, "pages": len(parts), "clicks": clicks, "conversions": tidy(sold), "revenue": tidy(total("revenue", parts)), "cost": tidy(total("cost", parts)), "margin_pct": pct(total("gross", sure), total("revenue", sure), 1) if columns["margin"] and sure else None, "return": tidy(gross - cost) if both else None,
                "roi_pct": pct(gross - cost, cost, 1) if both and cost else None, "pages_in_roi": len(both), "revenue_per_click": tidy(sum(known[key]["revenue"] for key in rated) / rated_clicks) if rated_clicks else None,
                "pages_in_rate": len(rated), "revenue_not_in_search": tidy(total("revenue", apart)) if apart else None,
                "few_conversions": "yes" if sold is not None and sold < WORTH else "no" if sold is not None else ""}

    for key, one in known.items():
        out.append(line("page", one["page"], [key]))
        groups.setdefault(lists.segment_of(cfg, pages[key][0] if key in pages else f"https://{key}"), []).append(key)
    out.sort(key=lambda row: (row["return"] is None, -(row["return"] or 0), -row["clicks"], row["page"]))
    head = [line("all", "", list(known))] + sorted((line("group", name, group) for name, group in groups.items()), key=lambda row: (-row["clicks"], row["page"]))
    without = {name: sum(one[name] is None for one in known.values()) for name in ("cost", "revenue")}
    if columns["margin"]:
        without["margin"] = sum(one["gross"] is None and one["revenue"] is not None for one in known.values())
    unseen = head[0]["revenue_not_in_search"]
    return head + out, [
        *([f"CHECK: {len(left)} row{' has an amount and no address that can be read, so it isn' if len(left) == 1 else 's have an amount and no address that can be read, so they aren'}'t in any figure here: "
           + "; ".join(f"{where or ''!r} with " + " and ".join(f"{name} {amount}" for name, amount in amounts.items()) for where, amounts in left[:3]) + (f"; and {len(left) - 3} more" if len(left) > 3 else "")] if left else []),
        *still_in(a, excluded), *(["CHECK: some margins are under 1 and others aren't, so 0.4 is read as 0.4% and not as 40%"] if mixed else []),
        *(["CHECK: no margin is over 1, so they're read as fractions and 0.5 is 50%. Write 0.5% if you meant half a percent"] if unit == 1 else ["the margins have no % sign and are read as percentages, so 40 is 40%"] if unit else []),
        *(f"{'CHECK: ' if count == len(known) else ''}{count} of the {len(known)} pages have no {name}, so they aren't in the return" for name, count in without.items() if count),
        "in the rows for all and for a group, return and roi_pct only count the pages that have both a cost and a revenue (pages_in_roi), so they can't be worked out from the cost and revenue next to them",
        *([f"revenue_per_click only has the pages that are in your file with a revenue and in the search data (pages_in_rate). {unseen:,} of the revenue is from pages that weren't shown in these dates, so there are no clicks to go with it. That's in revenue_not_in_search"] if unseen else []),
        "return is revenue" + (" times margin" if columns["margin"] else "") + " minus cost, and ROI is that as a share of the cost" + ("" if columns["margin"] else ". There's no margin in the file, so what the goods cost you isn't taken off"),
        f"{len(known.keys() - pages.keys())} pages in the file weren't shown in these dates" if known.keys() - pages.keys() else "all pages in the file were shown in these dates",
        "the money is what your file says. If it isn't only from Google's free results, ads, email and everything else are in it. Many tools give a sale to the last visit, so a page that starts it gets nothing",
        f"few_conversions is yes under {WORTH}, where one sale more or less changes everything", "the clicks are for your dates, and the file has to be for the same ones. A page often pays back over years, so a cost from this month isn't a loss yet"]


# ---------- visits from AI assistants ----------

ASSISTANTS = {"ChatGPT": ("chatgpt.com", "chat.openai.com", "chatgpt"), "Perplexity": ("perplexity.ai", "perplexity"), "Gemini": ("gemini.google.com", "bard.google.com", "gemini"), "Copilot": ("copilot.microsoft.com", "copilot.cloud.microsoft", "copilot"),
              "Claude": ("claude.ai", "claude"), "DeepSeek": ("chat.deepseek.com", "deepseek.com", "deepseek"), "Grok": ("grok.com", "grok"), "Meta AI": ("meta.ai",), "Mistral": ("chat.mistral.ai", "mistral"), "Poe": ("poe.com",), "You.com": ("you.com",)}
AGENTS = {"ChatGPT-User": ("ChatGPT", "opened for a person"), "OAI-SearchBot": ("ChatGPT", "crawled for its search"), "GPTBot": ("ChatGPT", "crawled for training"), "Perplexity-User": ("Perplexity", "opened for a person"),
          "PerplexityBot": ("Perplexity", "crawled for its search"), "Claude-User": ("Claude", "opened for a person"), "Claude-SearchBot": ("Claude", "crawled for its search"), "ClaudeBot": ("Claude", "crawled for training"), "MistralAI-User": ("Mistral", "opened for a person")}
LOG = re.compile(r'^\S+ \S+ .*?\[(\d{2})/(\w{3})/(\d{4}):[^\]]*\] "(GET|POST|HEAD) (\S+)[^"]*" (\d{3}) \S+(?: "([^"]*)" "([^"]*)")?')
MONTHS = {name: number for number, name in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
PARTS = re.compile(r"\.(css|js|mjs|png|jpe?g|gif|svg|webp|avif|ico|woff2?|ttf|map|json|xml|txt|mp4)$", re.I)
SOURCE = ("session source", "session source / medium", "session source/medium", "source", "source / medium", "first user source", "referrer", "page referrer", "session manual source")


def assistant(source):
    """The assistant that a source, an address or a utm_source belongs to, or None."""
    text = (source or "").strip().lower().split(" / ")[0]
    host = (urllib.parse.urlsplit(text).hostname or "") if "://" in text else text.split("/")[0]
    host = host[4:] if host.startswith("www.") else host
    return next((name for name, known in ASSISTANTS.items() if host in known), None)


# The year comes first, so 2026-6-08 can only be 8 June. A day before the year, as in 8/6/2026, can be two dates. So can a second date in the cell.
DAY = re.compile(r"(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*,?\s+)?(\d{4})(?:([-/.])(\d{1,2})\2(\d{1,2})|(\d\d)(\d\d)(?:\d\d){0,3})(?:Z|[+-]\d\d:?\d\d|[T ,](?!.*\b(?:\d{4}[-/.]\d|(?<!\.)\d{8}\b)).*)?")


def day_in(text, path):
    """The day of a row: 20261102, 2026-11-02, 2026-11-2 or one of them with a time after it."""
    parts = DAY.fullmatch(text.strip())
    try:
        return dt.date(int(parts[1]), int(parts[3] or parts[5]), int(parts[4] or parts[6]))
    except (TypeError, ValueError):
        raise ValueError(f"{path}: {text!r} isn't a date this can read, so write the dates as 2026-11-02") from None


def visits_in(path, first, last, own=(), skip=(), inside=None):
    """({(assistant, what): {page: [visits, key events]}}, every visit in the file or None, "log" or the column that was counted, the days in it, {what a line lacks: how many were left out}).
    own are the site's own names, and inside is the end of every name in a domain property: somebody who comes from one of its pages is already there, so that's not another visit."""
    full, found, days = lists.found_at(path), {}, set()

    def add(name, what, page, visits=1, events=0):
        one = found.setdefault((name, what), {}).setdefault(page, [0, 0])
        one[0], one[1] = one[0] + visits, None if events is None or one[1] is None else one[1] + events          # unknown stays unknown

    with (gzip.open if str(full).endswith(".gz") else open)(full, "rt", encoding="utf-8", errors="replace") as file:
        start = [line for _n, line in zip(range(50), file) if line.strip()]
    if any(LOG.match(line) for line in start):
        total = bad = 0
        referred = False
        with (gzip.open if str(full).endswith(".gz") else open)(full, "rt", encoding="utf-8", errors="replace") as file:
            for line in file:
                hit = LOG.match(line)
                if not hit:
                    bad += bool(line.strip())
                    continue
                try:
                    day = dt.date(int(hit[3]), MONTHS[hit[2]], int(hit[1]))
                except (KeyError, ValueError):
                    bad += 1
                    continue
                if not first <= day <= last or str(day) in skip:
                    continue
                days.add(day)
                page, _mark, asked = hit[5].partition("?")
                if int(hit[6]) >= 300 or PARTS.search(page):
                    continue
                agent = next((who for name, who in AGENTS.items() if name.lower() in (hit[8] or "").lower()), None)
                if agent:
                    add(*agent, page)
                    continue
                referred = referred or hit[7] not in (None, "-", "")
                before = (re.sub(r"^www\.", "", (re.match(r"(?i)https?://([^/:?#]+)", hit[7] or "") or ["", ""])[1].lower()))
                if hit[4] != "GET" or before in own or inside and before.endswith(inside) or re.search(r"bot\b|crawl|spider|slurp", hit[8] or "", re.I):
                    continue
                total += 1
                name = assistant(hit[7]) or assistant((urllib.parse.parse_qs(asked).get("utm_source") or [""])[0])
                if name:
                    add(name, "visits", page)
        if not days:
            raise ValueError(f"{path} has no lines from {first} to {last}")
        return found, total if referred else None, "log", days, {"line": bad}
    heads, rows = lists.table(path)
    source, count = lists.column(heads, SOURCE, path, "the source"), lists.column(heads, SESSIONS, path, "the sessions")
    where, sold, when, total, others = find(heads, lists.ADDRESS), find(heads, EVENTS), find(heads, ("date", "day")), 0, 0
    rows = first_table(rows)
    refuse_too_long([row for row in rows if row.get(source) and not total_line(row, source, *([when] if when else []))], heads, path)
    comma, undated, unnamed = with_commas(rows, [sold]), 0, 0
    thousands_or_not(rows, [sold], path)
    for row in rows:
        if total_line(row, source, *([when] if when else [])) or not row.get(source) and not (row.get(count) or "").strip():
            continue
        if when and not row.get(when):                    # nobody knows which dates it's for
            undated += 1
            continue
        if not row.get(source):
            unnamed += 1
            continue
        if when:
            day = day_in(row[when], path)
            if not first <= day <= last or str(day) in skip:
                continue
            days.add(day)
        name = assistant(row[source])
        if row[source].startswith("(") and not (row.get(count) or "").strip():          # (not set) and no visits
            continue
        visits = visits_of(row, count, path, row[source])
        total += visits
        others += not name
        if name:
            add(name, "visits", row.get(where, "") if where else "", visits, sold_of(row.get(sold), path, sold, comma) if sold else None)
    if when and not days:
        raise ValueError(f"{path} has no rows from {first} to {last}")
    return found, total if others else None, count, days, {"date": undated, "source": unnamed}


def visits_sql(cfg, d, a, b, excluded, st):
    return f"SELECT SUM(clicks) AS clicks FROM {d.table(SITE)} WHERE {R._common(cfg, d, a, a, excluded, st)}"


def derive_visits(raw, cfg, a, b, excluded, ndays):
    path = lists.path_of(cfg, "visits", "an export of sessions by source, or a server log")
    own = {re.sub(r"^www\.", "", name) for name in (cfg.get("host", "").lower(), re.sub(r"^sc-domain:|^https?://|/.*$", "", cfg["site_url"].lower())) if name}
    found, total, kind, days, bad = visits_in(path, *a, own=own, skip=excluded, inside="." + cfg["site_url"][10:].lower() if cfg["site_url"].startswith("sc-domain:") else None)
    clicks, out = (raw[0]["clicks"] if raw else 0) or 0, []
    for (name, what), pages in found.items():
        # An empty cell or (not set) isn't a page, so it can't be the top one. Its visits still count.
        known = {page: one[0] for page, one in pages.items() if lists.is_address(page)}
        visits, best = sum(one[0] for one in pages.values()), max(known, key=lambda page: (known[page], page), default="")
        out.append({"assistant": name, "what": what, "visits": round(visits), "share_of_visits_pct": pct(visits, total) if what == "visits" and total else None, "per_100_google_clicks": pct(visits, clicks) if what == "visits" and clicks else None,
                    "pages": len(known) or None, "top_page": best, "top_page_visits": round(known[best]) if best else None, "visits_without_page": round(visits - sum(known.values())), "key_events": round(sum(one[1] for one in pages.values()), 2) if what == "visits" and kind != "log" and all(one[1] is not None for one in pages.values()) else None})
    out.sort(key=lambda row: (row["what"] != "visits", -row["visits"], row["assistant"], row["what"]))
    want = R.calendar_days(a, excluded)
    here = ("CHECK: " if (total or kind == "log") and len(days) < .9 * want else "") + f"{len(days)} of the {(a[1] - a[0]).days + 1} days are in the file" if days else "the file has no column with dates, so export it for the dates you use here"
    more = ["opened for a person means that the assistant read the page while it answered somebody, and the person may never have come. Anyone can write another name in a log, so those lines aren't proof"] if kind == "log" else []
    return out, [*([] if kind == "log" else not_sessions(kind)), *([] if any(row["what"] == "visits" for row in out) else ["no visits from an AI assistant were found in the file"]), here, *(f"{count:,} lines weren't in the usual log format and are left out" if what == "line" else f"{count:,} {LACKS[what][count > 1]}" if what == "date" else f"CHECK: {count:,} {LACKS[what][count > 1]}" for what, count in bad.items() if count),
                 "these are the visits that say where they came from. Some may be missing, because the app or the browser didn't say, and those look like direct visits. Nobody can tell how many", "visits from AI Overviews and AI Mode come from google.com, so they're in the clicks of Search Console and not in here", *more,
                 *([] if days else still_in(a, excluded) + file_dates(path, a)), *missing(ndays, a, excluded),
                 *([] if total else ["the log doesn't say where visitors came from, so there's no share of all visits and only links with a utm_source are found"] if kind == "log" else ["the file only has AI assistants in it, so there's no share of all visits"]),
                 *(["a visit in a log is a page that somebody opened from outside your site"] if kind == "log" and total else []),
                 *([] if cfg.get("engine") == "bigquery" else ["the clicks leave out searches Google doesn't name, so the real number of visits for 100 clicks is lower"]), "Google clicks are for your dates, and a visit and a click aren't the same thing"]


R.REPORTS.update({
    "analytics_compare": Report(pages_sql, derive_analytics, "clicks next to the sessions of a Google Analytics export (--file), with the pages where they don't fit", plan=whole_file(), table=URL),
    "wrong_page": Report(targets_sql, derive_targets, "the searches where Google shows another page than the one you want (--file with searches and pages)", plan=plan_targets, table=URL),
    "page_value": Report(pages_sql, derive_worth, "what each page cost and earned next to its clicks, with the return (--file with cost, revenue or conversions)", plan=whole_file(), table=URL),
    "ai_visits": Report(visits_sql, derive_visits, "visits from ChatGPT, Perplexity and other assistants in a Google Analytics export or a server log (--file)", plan=whole_file()),
})
CURRENT_ONLY = ("analytics_compare", "wrong_page", "page_value", "ai_visits")
