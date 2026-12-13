# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Local manuscript storage, separate from window preferences."""
import sqlite3
from datetime import datetime


def display_title(title, body):
    first = next((s.strip() for s in body.splitlines() if s.strip()), "")
    return title.strip() or first[:36] or "未命名文稿"


class Library:
    def __init__(self, path):
        path.parent.mkdir(exist_ok=True, parents=True)
        self.db = sqlite3.connect(path, timeout=1)
        self.db.row_factory = sqlite3.Row
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS scripts (
                id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL,
                modified TEXT NOT NULL, sentence INTEGER NOT NULL DEFAULT 0,
                archived INTEGER NOT NULL DEFAULT 0)""")

    def add(self, title="", body=""):
        with self.db:
            return self.db.execute("INSERT INTO scripts(title,body,modified) VALUES(?,?,?)",
                                   (title, body, datetime.now().isoformat())).lastrowid

    def get(self, key):
        return self.db.execute("SELECT * FROM scripts WHERE id=?", (key,)).fetchone()

    def listing(self, archived=False, query=""):
        rows = self.db.execute("SELECT * FROM scripts WHERE archived=? ORDER BY modified DESC,id DESC",
                               (int(archived),))
        q = query.casefold().strip()
        return [r for r in rows if not q or q in r['title'].casefold() or q in r['body'].casefold()]

    def save(self, key, title, body, sentence):
        with self.db:
            self.db.execute("""UPDATE scripts SET sentence=?,
                modified=CASE WHEN title<>? OR body<>? THEN ? ELSE modified END,
                title=?,body=? WHERE id=?""",
                (sentence,title,body,datetime.now().isoformat(),title,body,key))

    def archive(self, key, archived=True):
        with self.db:
            self.db.execute("UPDATE scripts SET archived=? WHERE id=?", (int(archived),key))

    def close(self):
        self.db.close()
