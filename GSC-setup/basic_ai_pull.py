"""Download the share of Google Search that comes from AI Overviews and AI Mode.

The Search Analytics API gives these figures with scope=generativeAi. The BigQuery bulk
export does not have them, so this script is necessary for the export too. It uses the
property, the credentials and the database file from basic_gsc_pull.py. Set those first.

It writes one table, ai_search_daily, with one row for each day and value:
  - ai_clicks and ai_impressions are from scope=generativeAi.
  - all_clicks and all_impressions are from scope=overall, with the same dimensions.
The overall figures include the AI figures. So never add the two together.

The overall figures come from this request and not from the searchdata tables. The API
leaves out the anonymised queries when you ask for the query dimension, so a share of
those tables would be too high.

Limits of the data, from Google:
  - It starts on 18 May 2026.
  - AI Overviews and AI Mode are one figure.
  - It has no queries and no average position.
"""
import datetime as dt
import os
import sqlite3
from contextlib import closing

import basic_gsc_pull as settings
import import_log

# --- Change these settings ---
# The first day to get. Google has no data before 18 May 2026.
START_DATE = "2026-05-18"
# Optional "YYYY-MM-DD". An empty string means up to 3 days before today.
END_DATE = ""
# Add "webMultimodal" for Google Lens and Circle to Search, or "discover" for Discover.
SEARCH_TYPES = ("web",)

FIRST_DAY = "2026-05-18"
TABLE = "ai_search_daily"
SEARCH_TYPE_NATIVE = {"web": "WEB", "webMultimodal": "WEB_MULTIMODAL", "discover": "DISCOVER"}
DIMENSIONS = ("total", "country", "device", "page")
# Google refuses these, so the script does not ask for them.
NOT_AVAILABLE = {("discover", "device")}
# The number of days in one request. Pages use one day for each request, because the API
# has a limit on the rows for a day.
CHUNK_DAYS = 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_search_daily (
    data_date TEXT, site_url TEXT, search_type TEXT,
    -- 'total', 'country', 'device' or 'page'. The value is '' for 'total'.
    dimension TEXT, value TEXT,
    ai_clicks INTEGER, ai_impressions INTEGER,
    all_clicks INTEGER, all_impressions INTEGER,
    PRIMARY KEY (data_date, site_url, search_type, dimension, value)
);
"""


def download(client, first, last, api_search_type, dimension, scope):
    """Return {(day, value): (clicks, impressions)} and how Google added up the rows."""
    dimensions = ["date"] if dimension == "total" else ["date", dimension]
    results, aggregation, offset = {}, None, 0
    while True:
        response = client.searchanalytics().query(
            siteUrl=settings.SITE_URL,
            body={
                "startDate": first, "endDate": last, "dimensions": dimensions,
                "type": api_search_type, "scope": scope,
                "rowLimit": 25000, "startRow": offset, "dataState": "final",
            },
        ).execute()
        rows = response.get("rows", [])
        if rows:
            aggregation = response.get("responseAggregationType", aggregation)
        for row in rows:
            day, value = (row["keys"] + [""])[:2]
            results[(day, value)] = (int(row["clicks"]), int(row["impressions"]))
        if len(rows) < 25000:
            break
        offset += len(rows)
    return results, aggregation


def download_share(client, first, last, api_search_type, dimension):
    """Return the table rows for one dimension. The two scopes must be added up the same way."""
    ai, ai_aggregation = download(client, first, last, api_search_type, dimension, "generativeAi")
    overall, all_aggregation = download(client, first, last, api_search_type, dimension, "overall")
    if ai_aggregation and all_aggregation and ai_aggregation != all_aggregation:
        raise SystemExit(f"{dimension}: Google added up the AI figures {ai_aggregation} and the overall figures "
                         f"{all_aggregation}, so a share of one in the other is not correct. No data was written for these days.")
    if len(overall) >= import_log.API_ROW_CAP:
        print(f"WARNING {first} {api_search_type} {dimension}: {len(overall):,} rows is the API limit, "
              "so this day does not have every row.")
    rows = []
    for day, value in sorted(set(ai) | set(overall)):
        ai_clicks, ai_impressions = ai.get((day, value), (0, 0))
        # None shows that Google did not give an overall figure. It is not zero.
        all_clicks, all_impressions = overall.get((day, value), (None, None))
        rows.append((day, settings.SITE_URL, SEARCH_TYPE_NATIVE[api_search_type], dimension, value,
                     ai_clicks, ai_impressions, all_clicks, all_impressions))
    return rows


def days_to_get(db, native_type, start, end):
    """The days that are not in the log, and the latest days again because Google can change them."""
    logged = {row[0] for row in db.execute(
        "SELECT data_date FROM import_log WHERE table_name=? AND site_url=? AND search_type=?",
        (TABLE, settings.SITE_URL, native_type))}
    refresh_from = (dt.date.fromisoformat(max(logged)) - dt.timedelta(days=settings.REFRESH_DAYS - 1)
                    if logged else start)
    days = (start + dt.timedelta(days=offset) for offset in range((end - start).days + 1))
    return [day for day in days if day.isoformat() not in logged or day >= refresh_from]


def chunks(days):
    """Group the days into runs with no gaps, CHUNK_DAYS at the most."""
    group = []
    for day in days:
        if group and (len(group) == CHUNK_DAYS or day != group[-1] + dt.timedelta(days=1)):
            yield group
            group = []
        group.append(day)
    if group:
        yield group


def main():
    client = settings.connect_google()
    start = max(dt.date.fromisoformat(START_DATE), dt.date.fromisoformat(FIRST_DAY))
    end = dt.date.today() - dt.timedelta(days=3)
    if END_DATE:
        end = min(end, dt.date.fromisoformat(END_DATE))

    with closing(sqlite3.connect(settings.DB_FILE)) as db, db:      # the second db saves the changes
        os.chmod(settings.DB_FILE, 0o600)
        db.executescript(SCHEMA)
        import_log.ensure(db)
        for api_search_type in SEARCH_TYPES:
            native_type = SEARCH_TYPE_NATIVE[api_search_type]
            for group in chunks(days_to_get(db, native_type, start, end)):
                first, last = group[0].isoformat(), group[-1].isoformat()
                # The download comes before the delete, so a failed download leaves the
                # stored data in place.
                rows = []
                for dimension in DIMENSIONS:
                    if (api_search_type, dimension) in NOT_AVAILABLE:
                        continue
                    spans = [(day.isoformat(), day.isoformat()) for day in group] if dimension == "page" else [(first, last)]
                    for span in spans:
                        rows += download_share(client, *span, api_search_type, dimension)
                with db:
                    db.execute(f"DELETE FROM {TABLE} WHERE site_url=? AND search_type=? AND data_date BETWEEN ? AND ?",
                               (settings.SITE_URL, native_type, first, last))
                    db.executemany(f"INSERT INTO {TABLE} VALUES (?,?,?,?,?,?,?,?,?)", rows)
                    for day in group:
                        count = sum(row[0] == day.isoformat() for row in rows)
                        import_log.record_api(db, TABLE, day.isoformat(), settings.SITE_URL, native_type, count)
                print(f"{first} to {last} {native_type}: {len(rows)} rows")
                empty = [day.isoformat() for day in group if day.isoformat() not in {row[0] for row in rows}]
                if empty:
                    print(f"  Google gave no rows for {len(empty)} of these days (first: {empty[0]}). They are in the import "
                          f"log, so only the last {settings.REFRESH_DAYS} days are tried again. To try an older day again, delete it from import_log.")
            total = db.execute(f"SELECT SUM(ai_impressions) FROM {TABLE} WHERE site_url=? AND search_type=?",
                               (settings.SITE_URL, native_type)).fetchone()[0]
            if not total:
                print(f"WARNING {native_type}: Google gave no AI impressions at all. Do not read this as a 0% share. The property "
                      "can have too few of them for Google to report, or it can be opted out of Search generative AI features.")
    print("Done:", settings.DB_FILE)


if __name__ == "__main__":
    main()
