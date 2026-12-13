"""Optional persistent generation quota. Store aggregate counters only."""
import sqlite3
from contextlib import closing
from time import time


class DailyQuota:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS daily (day TEXT PRIMARY KEY, requests INTEGER, tokens INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS cooldown (id INTEGER PRIMARY KEY, until REAL)")
            db.execute("INSERT OR IGNORE INTO cooldown VALUES (1, 0)")

    def connect(self):
        return sqlite3.connect(self.path, timeout=0.25)

    def reserve(self, day, reserve, requests, tokens):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM daily WHERE day < date(?, '-2 days')", (day,))
            until = db.execute("SELECT until FROM cooldown WHERE id=1").fetchone()[0]
            if until > time():
                return "provider_rate_limited", max(1, int(until - time() + .999))
            db.execute("INSERT OR IGNORE INTO daily VALUES (?, 0, 0)", (day,))
            used_requests, used_tokens = db.execute("SELECT requests, tokens FROM daily WHERE day=?", (day,)).fetchone()
            if used_requests >= requests or used_tokens + reserve > tokens:
                return "provider_budget_exhausted", None
            db.execute("UPDATE daily SET requests=requests+1, tokens=tokens+? WHERE day=?", (reserve, day))
        return None, None

    def settle(self, day, delta=0, cooldown=0):
        with closing(self.connect()) as db, db:
            if delta:
                db.execute("UPDATE daily SET tokens=max(0, tokens+?) WHERE day=?", (delta, day))
            if cooldown:
                db.execute("UPDATE cooldown SET until=max(until, ?) WHERE id=1", (time() + cooldown,))
