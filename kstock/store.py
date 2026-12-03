"""The local SQLite database: ~/.kstock/kstock.db."""

import sqlite3

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    stock_code  TEXT PRIMARY KEY,          -- 6-digit KRX code
    corp_code   TEXT NOT NULL,             -- 8-digit DART code
    name        TEXT NOT NULL,
    market      TEXT,                      -- Y KOSPI | K KOSDAQ | N KONEX, from recent periodic reports
    active      INTEGER NOT NULL DEFAULT 0,-- 1 = filed a periodic report in the last ~6 months (still listed)
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_companies_name ON companies(name);
CREATE TABLE IF NOT EXISTS filings (
    rcept_no    TEXT PRIMARY KEY,
    rcept_dt    TEXT NOT NULL,             -- YYYY-MM-DD
    corp_code   TEXT, stock_code TEXT, corp_name TEXT NOT NULL,
    corp_cls    TEXT,                      -- Y KOSPI | K KOSDAQ
    report_nm   TEXT NOT NULL,
    flr_nm      TEXT, rm TEXT,
    tag         TEXT NOT NULL,             -- event type, 'other' if none
    level       INTEGER NOT NULL,          -- 3 large · 2 notable · 1 routine · 0 other
    corrected   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_filings_stock ON filings(stock_code, rcept_dt);
CREATE INDEX IF NOT EXISTS ix_filings_day ON filings(rcept_dt, level);
CREATE TABLE IF NOT EXISTS watchlist (
    stock_code  TEXT PRIMARY KEY,
    added_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE TABLE IF NOT EXISTS fetched_days (
    day         TEXT PRIMARY KEY,          -- a day whose full filing list is stored
    complete    INTEGER NOT NULL           -- 1 once fetched after the day ended (KST)
);
"""


def connect(path=None):
    db = sqlite3.connect(str(path or config.home() / "kstock.db"))
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db
