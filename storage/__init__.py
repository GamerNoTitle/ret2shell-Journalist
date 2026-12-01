"""SQLite outbox: remember each group's ACK separately across restarts."""

import sqlite3
from pathlib import Path


class NoticeStorage:
    def __init__(self, path: Path, scope: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.scope = scope
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS meta(scope TEXT, key TEXT, value TEXT, PRIMARY KEY(scope,key));
            CREATE TABLE IF NOT EXISTS events(scope TEXT, key TEXT, text TEXT, PRIMARY KEY(scope,key));
            CREATE TABLE IF NOT EXISTS deliveries(scope TEXT, key TEXT, group_id INTEGER, sent INTEGER DEFAULT 0,
                PRIMARY KEY(scope,key,group_id));
            CREATE TABLE IF NOT EXISTS bindings(
                student TEXT PRIMARY KEY,
                qq INTEGER NOT NULL UNIQUE,
                platform_id INTEGER NOT NULL UNIQUE,
                account TEXT,
                nickname TEXT,
                bound_at INTEGER NOT NULL);
        """)
        self.db.commit()
        # Bearer tokens are secrets; the DB must not be world-readable.
        path.chmod(0o600)

    def get(self, key):
        row = self.db.execute(
            "SELECT value FROM meta WHERE scope=? AND key=?", (self.scope, key)
        ).fetchone()
        return row[0] if row else None

    def set(self, key, value):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO meta VALUES (?,?,?)", (self.scope, key, value)
            )

    def get_token(self):
        return self.get("token")

    def set_token(self, token):
        self.set("token", token)

    def ingest(self, source, events, groups, replay=False):
        initial = self.get("initialized:" + source) is None
        with self.db:
            for key, text in events:
                cursor = self.db.execute(
                    "INSERT OR IGNORE INTO events VALUES (?,?,?)",
                    (self.scope, key, text),
                )
                # Empty text marks a state we have seen but must never deliver.
                if cursor.rowcount and text and (not initial or replay):
                    self.db.executemany(
                        "INSERT OR IGNORE INTO deliveries(scope,key,group_id) VALUES (?,?,?)",
                        [(self.scope, key, group) for group in groups],
                    )
            self.db.execute(
                "INSERT OR REPLACE INTO meta VALUES (?,?,?)",
                (self.scope, "initialized:" + source, "1"),
            )

    def pending(self, groups, limit=100):
        if not groups:
            return []
        placeholders = ",".join("?" for _ in groups)
        return self.db.execute(
            f"""SELECT d.key,d.group_id,e.text FROM deliveries d JOIN events e
            ON d.scope=e.scope AND d.key=e.key WHERE d.scope=? AND d.sent=0
            AND d.group_id IN ({placeholders}) ORDER BY d.rowid LIMIT ?""",
            (self.scope, *groups, limit),
        ).fetchall()

    def mark_sent(self, key, group):
        with self.db:
            self.db.execute(
                "UPDATE deliveries SET sent=1 WHERE scope=? AND key=? AND group_id=?",
                (self.scope, key, group),
            )

    # --- identity bindings: student id + QQ + platform account -------------

    def binding(self, student):
        return self.db.execute(
            "SELECT student,qq,platform_id,account,nickname,bound_at FROM bindings WHERE student=?",
            (student,),
        ).fetchone()

    def binding_by_qq(self, qq):
        return self.db.execute(
            "SELECT student,qq,platform_id,account,nickname,bound_at FROM bindings WHERE qq=?",
            (qq,),
        ).fetchone()

    def binding_by_platform(self, platform_id):
        return self.db.execute(
            "SELECT student,qq,platform_id,account,nickname,bound_at FROM bindings WHERE platform_id=?",
            (platform_id,),
        ).fetchone()

    def save_binding(self, student, qq, platform_id, account, nickname, bound_at):
        with self.db:
            self.db.execute(
                "INSERT INTO bindings VALUES (?,?,?,?,?,?)",
                (student, qq, platform_id, account, nickname, bound_at),
            )

    def search_bindings(self, keyword, limit=10):
        like = f"%{keyword}%"
        return self.db.execute(
            """SELECT student,qq,platform_id,account,nickname,bound_at FROM bindings
            WHERE student LIKE ? OR CAST(qq AS TEXT) LIKE ?
               OR account LIKE ? OR nickname LIKE ?
            ORDER BY bound_at DESC LIMIT ?""",
            (like, like, like, like, limit),
        ).fetchall()

    def has_event(self, key):
        return (
            self.db.execute(
                "SELECT 1 FROM events WHERE scope=? AND key=?", (self.scope, key)
            ).fetchone()
            is not None
        )

    def enqueue(self, key, text, groups):
        """Record an always-new notification and its per-group deliveries."""
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO events VALUES (?,?,?)", (self.scope, key, text)
            )
            self.db.executemany(
                "INSERT OR IGNORE INTO deliveries(scope,key,group_id) VALUES (?,?,?)",
                [(self.scope, key, group) for group in groups],
            )

    def close(self):
        self.db.close()
