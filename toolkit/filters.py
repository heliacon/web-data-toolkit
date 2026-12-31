"""One part of the site: a device, a country, brand searches, a page group, a page or a search. The filter goes on the tables, so every
report that reads them works for the part without knowing about it. The days with data are still counted for the whole site, because
a day when nobody saw the part is a day with nothing and not a day without data."""
import re

from .dialect import Dialect
from .reports import FILTERS, SITE, URL, _common, _period_col, class_case, same_page, segment_case, typed

NAMES = FILTERS
DEVICES, BRANDS = ("MOBILE", "DESKTOP", "TABLET"), ("brand", "non-brand")
SHARED = "data_date, site_url, query, is_anonymized_query, country, search_type, device, impressions, clicks"


def chosen(opts):
    """The filters somebody asked for, tidied."""
    return {name: str(opts[name]).strip() for name in NAMES if (opts or {}).get(name) and str(opts[name]).strip()}


def check(cfg, wanted):
    """Refuses a filter that can't match, because an empty answer would look like no traffic."""
    if "device" in wanted and wanted["device"].upper() not in DEVICES:
        raise ValueError(f"no device {wanted['device']!r}: it is MOBILE, DESKTOP or TABLET")
    if "country" in wanted and not re.fullmatch(r"[A-Za-z]{3}", wanted["country"]):
        raise ValueError(f"--country {wanted['country']!r} is not a three letter code such as gbr or usa")
    if "brand" in wanted:
        if wanted["brand"] not in BRANDS:
            raise ValueError(f"--brand is brand or non-brand, not {wanted['brand']!r}")
        if not cfg.get("query_classes", {}).get("brand_regex"):
            raise ValueError("--brand needs your brand name in query_classes.brand_regex in the config")
    groups = [*cfg["segments"]["order"], cfg["segments"].get("other", "other")]
    if "group" in wanted and wanted["group"] not in groups:
        raise ValueError(f"no page group {wanted['group']!r}: it is one of {', '.join(groups)}")
    if "page" in wanted and "://" not in wanted["page"]:
        raise ValueError("--page needs the whole address, such as https://www.example.com/page/")


def conditions(cfg, d, wanted):
    """The SQL for the tables that have these columns, and for the pages, which only the URL table has."""
    out = []
    if "device" in wanted:
        out.append(f"UPPER(device) = {d.string(wanted['device'].upper())}")
    if "country" in wanted:
        out.append(f"LOWER(country) = {d.string(wanted['country'].lower())}")
    if "brand" in wanted:
        out.append(f"{class_case(cfg, d)} = {d.string(wanted['brand'])}")
    if "query" in wanted:
        out.append(f"is_anonymized_query <> {d.true} AND query = {d.string(typed(wanted['query']))}")
    pages = []
    if "group" in wanted:
        pages.append(f"{segment_case(cfg, d)} = {d.string(wanted['group'])}")
    if "page" in wanted:
        pages.append(same_page(d, wanted["page"].split("#")[0]))
    return out, pages


class Part(Dialect):
    """A dialect whose tables only hold one part of the site. With a page filter the site table is read from the URL table, because
    the site table doesn't know pages."""
    def __init__(self, whole, cfg, wanted):
        super().__init__(whole.engine, whole.project, whole.dataset, whole.shell)
        self.whole = whole
        self.both, self.pages = conditions(cfg, whole, wanted)
        self.counted = days_of(whole, wanted)          # for counting days, which have to come from the table that the rows are read from

    def table(self, name):
        if name not in (SITE, URL):
            raise ValueError(f"{name} has no parts")       # a report on it has to be local, and those refuse filters
        where = " AND ".join(self.both + self.pages)
        if name == URL or not self.pages:
            return f"(SELECT * FROM {self.whole.table(name)} WHERE {where})"
        return f"(SELECT {SHARED}, sum_position AS sum_top_position FROM {self.whole.table(URL)} WHERE {where})"


class Counted(Dialect):
    """The whole site, for counting the days with data. Pages are only in the URL table, and that can have other days than the site
    table, so with a page filter its days are the ones that count."""
    def __init__(self, whole):
        super().__init__(whole.engine, whole.project, whole.dataset, whole.shell)
        self.whole = whole

    def table(self, name):
        return self.whole.table(URL if name == SITE else name)


def days_of(whole, wanted):
    return Counted(whole) if "page" in wanted or "group" in wanted else whole


def days_sql(cfg, d, a, b, excluded, st, grain):
    """The days or weeks with data for the whole site."""
    at = d.day_text() if grain == "day" else d.day_text(d.week())
    return f"SELECT {at} AS at, {_period_col(d, a)} AS period, COUNT(DISTINCT data_date) AS days FROM {d.table(SITE)} WHERE {_common(cfg, d, a, b, excluded, st)} GROUP BY 1, 2 ORDER BY 1"


def with_empty_days(raw, days, grain):
    """A day or week when nobody saw the part has no row, and it has to count as nothing. days are the ones with data for the whole site."""
    if not raw:
        return raw
    name = {"day": "day", "week": "week_start"}[grain]
    seen = {(str(row[name])[:10], row.get("period")): row for row in raw}
    empty = {column: None if any(row[column] is None for row in raw) and column == "position_sum" else 0 if not isinstance(raw[0][column], str) else raw[0][column] for column in raw[0]}
    out = []
    for day in days:
        if "period" not in raw[0] and day["period"] != "now":            # a report on one period
            continue
        period = day["period"] if "period" in raw[0] else None
        row = seen.get((str(day["at"])[:10], period), dict(empty, **{name: str(day["at"])[:10]}, **({"period": period} if period else {})))
        out.append(dict(row, days=day["days"]) if "days" in raw[0] else row)
    return out


def notes(wanted):
    """What a reader has to know about the figures of a part."""
    out = []
    if "brand" in wanted:
        out.append("searches that Google doesn't name are neither brand nor non-brand, so they aren't in here")
    if "query" in wanted:
        out.append("this is only the search exactly as written")
    if "page" in wanted or "group" in wanted:
        out.append("counted by page: when two of your pages show for one search, each has its own impression, so this can be higher than the site's own figures")
    return out
