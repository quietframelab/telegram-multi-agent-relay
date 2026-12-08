"""SQLite state (inbox, context, approval queue, counters) and the append-only audit log."""

import contextlib
import datetime
import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS inbox (update_id INTEGER PRIMARY KEY, body TEXT, status TEXT, attempts INTEGER DEFAULT 0,
                                  next_try REAL DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS ctx (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, who TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS queue (id INTEGER PRIMARY KEY AUTOINCREMENT, update_id INTEGER UNIQUE, chat_id INTEGER,
                                  source TEXT, requester TEXT, text TEXT, note TEXT, status TEXT, created TEXT,
                                  decided TEXT);
"""


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


class Store:
    def __init__(self, data_dir):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.dir / "relay.db"
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextlib.contextmanager
    def _db(self):
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    # key/value
    def get(self, key, default=None):
        with self._db() as db:
            row = db.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
        return json.loads(row["v"]) if row else default

    def put(self, key, value):
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (key, json.dumps(value, ensure_ascii=False)))

    # inbox: a message is written to disk before anything is done with it
    def seen(self, update_id):
        with self._db() as db:
            return db.execute("SELECT 1 FROM inbox WHERE update_id=?", (update_id,)).fetchone() is not None

    def inbox_add(self, update_id, body, status="pending"):
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO inbox (update_id, body, status, created) VALUES (?,?,?,?)",
                       (update_id, json.dumps(body, ensure_ascii=False) if body else None, status, time.time()))

    def inbox_due(self, at):
        with self._db() as db:
            rows = db.execute("SELECT * FROM inbox WHERE status='pending' AND next_try<=? ORDER BY update_id",
                              (at,)).fetchall()
        return [(r["update_id"], json.loads(r["body"]), r["attempts"]) for r in rows]

    def inbox_save(self, update_id, body):
        with self._db() as db:
            db.execute("UPDATE inbox SET body=? WHERE update_id=?", (json.dumps(body, ensure_ascii=False), update_id))

    def inbox_close(self, update_id, status):
        # Text is dropped once handled. A failed message keeps it, so that `relay retry` can try again.
        with self._db() as db:
            db.execute("UPDATE inbox SET status=?, body=CASE WHEN ?='failed' THEN body ELSE NULL END "
                       "WHERE update_id=?", (status, status, update_id))

    def retry_failed(self):
        with self._db() as db:
            return db.execute("UPDATE inbox SET status='pending', attempts=0, next_try=0 "
                              "WHERE status='failed' AND body IS NOT NULL").rowcount

    def inbox_retry(self, update_id, attempts, next_try):
        with self._db() as db:
            db.execute("UPDATE inbox SET attempts=?, next_try=? WHERE update_id=?", (attempts, next_try, update_id))

    def inbox_count(self, status):
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM inbox WHERE status=?", (status,)).fetchone()[0]

    def purge(self, older_than_days=7):
        with self._db() as db:
            db.execute("DELETE FROM inbox WHERE status!='pending' AND created<?",
                       (time.time() - older_than_days * 86400,))

    # conversation context
    def ctx_add(self, chat_id, who, text, keep):
        with self._db() as db:
            cur = db.execute("INSERT INTO ctx (chat_id, who, text) VALUES (?,?,?)", (chat_id, who, text[:600]))
            db.execute("DELETE FROM ctx WHERE chat_id=? AND id NOT IN "
                       "(SELECT id FROM ctx WHERE chat_id=? ORDER BY id DESC LIMIT ?)", (chat_id, chat_id, keep * 2))
            return cur.lastrowid

    def ctx_before(self, chat_id, ctx_id, limit):
        with self._db() as db:
            rows = db.execute("SELECT who, text FROM ctx WHERE chat_id=? AND id<? ORDER BY id DESC LIMIT ?",
                              (chat_id, ctx_id, limit)).fetchall()
        return [(r["who"], r["text"]) for r in reversed(rows)]

    # approval queue
    def queue_add(self, update_id, chat_id, source, requester, text, note):
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO queue (update_id, chat_id, source, requester, text, note, status, created)"
                       " VALUES (?,?,?,?,?,?,'pending',?)", (update_id, chat_id, source, requester, text, note, now()))
            return db.execute("SELECT id FROM queue WHERE update_id=?", (update_id,)).fetchone()["id"]

    def queue_list(self, include_all=False):
        sql = "SELECT * FROM queue" + ("" if include_all else " WHERE status IN ('pending','approved')") + " ORDER BY id"
        with self._db() as db:
            return [dict(r) for r in db.execute(sql).fetchall()]

    def queue_get(self, item_id):
        with self._db() as db:
            row = db.execute("SELECT * FROM queue WHERE id=?", (item_id,)).fetchone()
        return dict(row) if row else None

    def queue_set(self, item_id, status):
        with self._db() as db:
            db.execute("UPDATE queue SET status=?, decided=? WHERE id=?", (status, now(), item_id))


class Audit:
    """One JSON object per line. Text is masked before it is written. The program only ever appends."""

    def __init__(self, data_dir, redactor):
        self.path = Path(data_dir) / "audit.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.redact = redactor

    def __call__(self, event, **fields):
        row = {"ts": now(), "event": event}
        for key, value in fields.items():
            row[key] = self.redact(value) if isinstance(value, str) else value
        with open(self.path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
