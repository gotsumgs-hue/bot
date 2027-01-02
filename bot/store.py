"""SQLite storage. Every number the guardrails use is derived from here, so a
restart can never reset the daily loss or the order count."""
import json
import sqlite3
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS trades(
 id INTEGER PRIMARY KEY, source TEXT, tf TEXT, slug TEXT, start INTEGER, side TEXT,
 qty REAL, entry REAL, cost REAL, fee_in REAL, ts_open REAL, day_open TEXT, slip REAL,
 rem REAL, proceeds REAL DEFAULT 0, fee_out REAL DEFAULT 0, best REAL,
 exit_px REAL, ts_close REAL, day TEXT, reason TEXT, status TEXT, pnl REAL, hold_pnl REAL,
 prob REAL, why TEXT, market TEXT, outcome TEXT, session TEXT);
CREATE TABLE IF NOT EXISTS orders(
 id INTEGER PRIMARY KEY, ts REAL, tf TEXT, slug TEXT, start INTEGER, side TEXT, price REAL,
 usd REAL, status TEXT);
CREATE TABLE IF NOT EXISTS rounds(
 slug TEXT PRIMARY KEY, tf TEXT, start INTEGER, market TEXT, line REAL, start_call TEXT,
 snap TEXT, outcome TEXT, session TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts REAL, kind TEXT, tf TEXT, msg TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE INDEX IF NOT EXISTS i_trades ON trades(status, day);
CREATE INDEX IF NOT EXISTS i_rounds ON rounds(outcome, start);
"""


class Store:
    def __init__(self, path):
        self.lock = threading.RLock()
        self.c = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.executescript(SCHEMA)
        have = {r["name"] for r in self.c.execute("PRAGMA table_info(trades)")}
        for col, kind in (("stop_px", "REAL"), ("take_px", "REAL"), ("rules", "TEXT")):      # added later: older databases get them here
            if col not in have:
                self.c.execute(f"ALTER TABLE trades ADD COLUMN {col} {kind}")

    def q(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.c.execute(sql, a).fetchall()]

    def one(self, sql, *a):
        r = self.q(sql, *a)
        return r[0] if r else None

    def val(self, sql, *a):
        with self.lock:
            r = self.c.execute(sql, a).fetchone()
        return r[0] if r and r[0] is not None else 0

    def insert(self, table, **kw):
        with self.lock:
            return self.c.execute(
                f"INSERT INTO {table}({','.join(kw)}) VALUES({','.join('?' * len(kw))})",
                tuple(kw.values())).lastrowid

    def update(self, table, key, keyval, **kw):
        with self.lock:
            self.c.execute(f"UPDATE {table} SET {','.join(k + '=?' for k in kw)} WHERE {key}=?",
                           (*kw.values(), keyval))

    def get(self, k, default=None):
        r = self.one("SELECT v FROM meta WHERE k=?", k)
        return json.loads(r["v"]) if r else default

    def put(self, k, v):
        with self.lock:
            self.c.execute("INSERT INTO meta VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                           (k, json.dumps(v)))
