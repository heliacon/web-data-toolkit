"""The local database's schema: which version it has, whether the tables are the ones that the reports read, and how to bring it up to date.

The version is SQLite's user_version. Databases from before v1.5.1 have no number there, which is 0. Their tables are the ones of version 1."""
import contextlib
import os
import pathlib
import sqlite3

from .demo import schema
from .environment import Problem

SCHEMA_VERSION = 1
MIGRATIONS = {}                                           # {version: [the SQL that takes the version before it to this one]}


def read_only(path):
    """The address of a database for a connection that can't write."""
    return pathlib.Path(path).resolve().as_uri() + "?mode=ro"


def columns(db):
    """{table: its columns} of the tables that the pull scripts make."""
    return {table: {row[1] for row in db.execute(f"PRAGMA table_info({table})")} for table in ("searchdata_site_impression", "searchdata_url_impression")}


def examine(path):
    """(the schema version, the first day, the last day) of a database, or a Problem."""
    if not os.path.exists(path):
        raise Problem("WDT202", "the database in the configuration is not there", "Run a pull first, or correct sqlite_db in the configuration")
    with contextlib.closing(sqlite3.connect(":memory:")) as empty:
        empty.executescript(schema())
        needed = columns(empty)
    try:
        with contextlib.closing(sqlite3.connect(read_only(path), uri=True)) as db:
            version = max(db.execute("PRAGMA user_version").fetchone()[0], 1)
            if version > SCHEMA_VERSION:
                raise Problem("WDT205", f"the database has schema version {version} and this release knows version {SCHEMA_VERSION}", "Use the newer release of the toolkit that made it")
            missing = {table: names - columns(db)[table] for table, names in needed.items()}
            # an older version is allowed to miss columns, because its migration adds them
            if version == SCHEMA_VERSION and any(missing.values()):
                raise Problem("WDT204", "the database has no " + " and no ".join(f"{', '.join(sorted(names))} in {table}" for table, names in missing.items() if names),
                              "Correct sqlite_db in the configuration, or pull the data into a new database")
            first, last = db.execute("SELECT MIN(data_date), MAX(data_date) FROM searchdata_site_impression").fetchone()
            return version, first, last
    except sqlite3.Error as error:
        raise Problem("WDT203", f"the database can't be read ({error})", "Close the programs that use it, or put back a copy of it")


def migrate(path, backup):
    """Brings a database up to SCHEMA_VERSION. It writes a copy to `backup` first, and a step that fails changes nothing."""
    version = examine(path)[0]
    if version == SCHEMA_VERSION:
        return version
    with contextlib.closing(sqlite3.connect(path, isolation_level=None)) as db:
        with contextlib.closing(sqlite3.connect(backup)) as copy:
            db.backup(copy)
        try:
            db.execute("BEGIN IMMEDIATE")
            for step in range(version + 1, SCHEMA_VERSION + 1):
                for statement in MIGRATIONS[step]:
                    db.execute(statement)
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            db.execute("COMMIT")
        except sqlite3.Error as error:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise Problem("WDT206", f"the database could not be migrated ({error}). It is as it was", f"Keep the copy at {backup} and report this message")
    return SCHEMA_VERSION
