"""Download the full daily totals of a property: every click and impression, also from the queries Google does not name.

basic_gsc_pull.py asks for queries, so Google leaves out the ones that too few people searched for. This script asks for
the date only, so nothing is left out. It uses the property, the credentials, the dates and the database file from
basic_gsc_pull.py. Set those first. It takes one request for each search type.

It writes one table, search_totals_daily, with one row for each day and search type. The forecast uses it, and the
coverage report shows how much of the total your named queries hold. The BigQuery export already has every click, so you
don't need this script for it.
"""
import datetime as dt
import os
import sqlite3
from contextlib import closing

import basic_gsc_pull as settings
import import_log

# --- Change this setting ---
SEARCH_TYPES = ("web",)

TABLE = "search_totals_daily"
# Google keeps about 16 months. It gives an error for a start date it does not like, so the script does not go further back.
MONTHS_KEPT = 16

SCHEMA = """
CREATE TABLE IF NOT EXISTS search_totals_daily (
    data_date TEXT, site_url TEXT, search_type TEXT,
    clicks INTEGER, impressions INTEGER,
    -- NULL for Discover and Google News, which have no position.
    position REAL,
    PRIMARY KEY (data_date, site_url, search_type)
);
"""


def download(client, start, end, api_search_type):
    native = settings.SEARCH_TYPE_NATIVE[api_search_type]
    response = client.searchanalytics().query(siteUrl=settings.SITE_URL, body={
        "startDate": start, "endDate": end, "dimensions": ["date"], "type": api_search_type,
        "rowLimit": 25000, "dataState": "final"}).execute()
    return [(row["keys"][0], settings.SITE_URL, native, int(row["clicks"]), int(row["impressions"]), row.get("position"))
            for row in response.get("rows", [])]


def main():
    client = settings.connect_google()
    today = dt.date.today()
    month = today.year * 12 + today.month - 1 - MONTHS_KEPT
    start = max(settings.START_DATE, dt.date(month // 12, month % 12 + 1, min(today.day, 28)).isoformat())
    end = (today - dt.timedelta(days=3)).isoformat()
    if settings.END_DATE:
        end = min(end, settings.END_DATE)
    with closing(sqlite3.connect(settings.DB_FILE)) as db, db:      # the second db saves the changes
        os.chmod(settings.DB_FILE, 0o600)
        db.executescript(SCHEMA)
        import_log.ensure(db)
        for api_search_type in SEARCH_TYPES:
            rows = download(client, start, end, api_search_type)
            native = settings.SEARCH_TYPE_NATIVE[api_search_type]
            with db:
                db.executemany(f"INSERT OR REPLACE INTO {TABLE} VALUES (?,?,?,?,?,?)", rows)
                for row in rows:
                    import_log.record_api(db, TABLE, row[0], settings.SITE_URL, native, 1)
            print(f"{native}: {len(rows)} days" + (f", {rows[0][0]} to {rows[-1][0]}, {sum(row[3] for row in rows):,} clicks" if rows else ""))
    print("Done:", settings.DB_FILE)


if __name__ == "__main__":
    main()
