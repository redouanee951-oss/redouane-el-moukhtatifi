"""SQLite adapter. All SQL, schema changes and multi-table transactions live here."""

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from agent.core import Problem
from agent.core.models import (
    Archive,
    ArchiveChat,
    ArchiveMessage,
    FileInput,
    FileMove,
    FileSave,
    MemoryInput,
    Preferences,
    Run,
    TaskInput,
    validate_path,
)
from agent.core.security import check_text, digest, new_id

SCHEMA = """
CREATE TABLE IF NOT EXISTS preferences(singleton INTEGER PRIMARY KEY CHECK (singleton=1), body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, title TEXT NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK(role IN ('user','assistant')), content TEXT NOT NULL, created INTEGER NOT NULL,
  run_id TEXT, attachment TEXT);
CREATE INDEX IF NOT EXISTS messages_by_chat ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS runs(
  id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  status TEXT NOT NULL, body TEXT NOT NULL, updated INTEGER NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON runs(conversation_id)
  WHERE status IN ('queued','running','waiting');
CREATE TABLE IF NOT EXISTS memories(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL, kind TEXT NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, details TEXT NOT NULL, status TEXT NOT NULL,
  priority TEXT NOT NULL, updated INTEGER NOT NULL,
  conversation_id TEXT REFERENCES conversations(id) ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS files(
  path TEXT PRIMARY KEY, content TEXT NOT NULL, revision TEXT NOT NULL, size INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, event TEXT NOT NULL, outcome TEXT NOT NULL, run_id TEXT, created INTEGER NOT NULL);
PRAGMA user_version = 1;
"""


def now():
    return time.time_ns() // 1_000_000


def require(row):
    if row is None:
        raise Problem("not_found", 404)
    return dict(row)


def require_changed(cur):
    if cur.rowcount != 1:
        raise Problem("not_found", 404)


class SQLiteStore:
    def __init__(self, root: Path, defaults: Preferences):
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = root / "workspace.sqlite3"
        if not self.path.exists():
            self.path.touch(mode=0o600, exist_ok=True)
        if os.name == "posix":
            self.path.chmod(0o600)
        with self.transaction() as db:
            db.execute("PRAGMA journal_mode=WAL")
            if db.execute("PRAGMA user_version").fetchone()[0] > 1:
                raise Problem("newer_schema", 500)
            db.executescript(SCHEMA)
            db.execute("INSERT OR IGNORE INTO preferences VALUES (1,?)", (defaults.model_dump_json(),))
        # No replay of suspended operations after restart (the side effect could already exist).
        for row in self.rows("SELECT body FROM runs WHERE status IN ('queued','waiting','running')"):
            run = Run.model_validate_json(row["body"])
            run.status = "failed"
            run.error = "interrupted"
            self.save_run(run, finish=True)
            self.audit("run.interrupted", "failed", run.id)

    @contextmanager
    def transaction(self):
        conn = sqlite3.connect(self.path, timeout=3)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            with conn:
                yield conn
        finally:
            conn.close()

    def rows(self, sql: str, params=()) -> list[dict]:
        with self.transaction() as db:
            return [dict(row) for row in db.execute(sql, params)]

    def one(self, sql: str, params=()):
        with self.transaction() as db:
            return require(db.execute(sql, params).fetchone())

    def prefs(self):
        return Preferences.model_validate_json(self.one("SELECT body FROM preferences")["body"])

    def update_prefs(self, prefs: Preferences):
        with self.transaction() as db:
            db.execute("UPDATE preferences SET body=? WHERE singleton=1", (prefs.model_dump_json(),))

    def audit(self, event: str, outcome="ok", run_id: str | None = None):
        # Metadata only. Do not pass user arguments, file contents, keys or HTTP responses.
        with self.transaction() as db:
            db.execute(
                "INSERT INTO audit(event,outcome,run_id,created) VALUES(?,?,?,?)",
                (event, outcome, run_id, now()),
            )
            db.execute("DELETE FROM audit WHERE id <= (SELECT max(id)-2000 FROM audit)")

    def events(self):
        return self.rows("SELECT * FROM audit ORDER BY id DESC LIMIT 100")

    def conversations(self):
        return self.rows("""SELECT c.*,r.id active_run,r.status AS status FROM conversations c
          LEFT JOIN runs r ON r.conversation_id=c.id AND r.status IN ('queued','running','waiting')
          ORDER BY c.updated DESC, c.rowid DESC""")

    def chat(self, cid):
        result = self.one("SELECT * FROM conversations WHERE id=?", (cid,))
        result["messages"] = self.rows(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (cid,)
        )
        result["runs"] = [
            Run.model_validate_json(r["body"])
            for r in self.rows("SELECT body FROM runs WHERE conversation_id=? ORDER BY rowid", (cid,))
        ]
        return result

    def recent(self, conversation_id: str, limit: int):
        return self.rows(
            "SELECT role,content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
            (conversation_id, limit),
        )[::-1]

    def rename_chat(self, cid, title):
        check_text(title)
        with self.transaction() as db:
            require_changed(
                db.execute("UPDATE conversations SET title=?, updated=? WHERE id=?", (title, now(), cid))
            )

    def delete_chat(self, cid):
        with self.transaction() as db:
            if db.execute(
                "SELECT 1 FROM runs WHERE conversation_id=? AND status IN ('queued','running','waiting')",
                (cid,),
            ).fetchone():
                raise Problem("busy", 409)
            require_changed(db.execute("DELETE FROM conversations WHERE id=?", (cid,)))

    def start(self, run: Run, attachment: str | None, create_chat: bool):
        cid = run.conversation_id
        stamp = now()
        with self.transaction() as db:
            if create_chat:
                title = " ".join(run.message.split())[:70]
                db.execute("INSERT INTO conversations VALUES(?,?,?)", (cid, title, stamp))
            else:
                require_changed(
                    db.execute("UPDATE conversations SET updated=? WHERE id=?", (stamp, cid))
                )
            if run.task_id:
                require_changed(
                    db.execute(
                        "UPDATE tasks SET status='doing',conversation_id=?,updated=? WHERE id=?",
                        (cid, stamp, run.task_id),
                    )
                )
            db.execute(
                "INSERT INTO messages(conversation_id,role,content,created,run_id,attachment) VALUES(?,?,?,?,?,?)",
                (cid, "user", run.message, stamp, run.id, attachment),
            )
            try:
                db.execute(
                    "INSERT INTO runs VALUES(?,?,?,?,?)",
                    (run.id, cid, run.status, run.model_dump_json(), stamp),
                )
            except sqlite3.IntegrityError as exc:
                raise Problem("busy", 409) from exc

    def run(self, rid: str):
        return Run.model_validate_json(self.one("SELECT body FROM runs WHERE id=?", (rid,))["body"])

    def waiting(self) -> list[Run]:
        return [
            Run.model_validate_json(row["body"])
            for row in self.rows("SELECT body FROM runs WHERE status='waiting'")
        ]

    def save_run(self, run: Run, *, finish=False, answer=None):
        if finish:
            run.preview = run.challenge = None
            run.expires = 0
            run.message = ""
            # Only a compact step history survives. An approval or original attachment cannot be replayed.
            for step in run.steps:
                step.text = step.output = step.target = ""
                if step.status in ("running", "waiting", "pending"):
                    step.status = (
                        "failed"
                        if run.status == "failed" and step is run.steps[run.cursor]
                        else "cancelled"
                    )
        stamp = now()
        with self.transaction() as db:
            require_changed(
                db.execute(
                    "UPDATE runs SET status=?,body=?,updated=? WHERE id=?",
                    (run.status, run.model_dump_json(), stamp, run.id),
                )
            )
            if finish:
                if answer:
                    db.execute(
                        "INSERT INTO messages(conversation_id,role,content,created,run_id) VALUES(?,?,?,?,?)",
                        (run.conversation_id, "assistant", answer[:145000], stamp, run.id),
                    )
                db.execute("UPDATE conversations SET updated=? WHERE id=?", (stamp, run.conversation_id))

    def memories(self):
        return self.rows("SELECT * FROM memories ORDER BY updated DESC,rowid DESC")

    def save_memory(self, data: MemoryInput, mid: str | None = None):
        check_text(data.title + "\n" + data.content)
        args = (data.title, data.content, data.kind, now())
        with self.transaction() as db:
            if mid:
                require_changed(
                    db.execute(
                        "UPDATE memories SET title=?,content=?,kind=?,updated=? WHERE id=?", (*args, mid)
                    )
                )
            else:
                mid = new_id()
                db.execute("INSERT INTO memories VALUES(?,?,?,?,?)", (mid, *args))
        return self.one("SELECT * FROM memories WHERE id=?", (mid,))

    def delete_memory(self, mid):
        with self.transaction() as db:
            require_changed(db.execute("DELETE FROM memories WHERE id=?", (mid,)))

    def tasks(self):
        return self.rows("SELECT * FROM tasks ORDER BY updated DESC,rowid DESC")

    def save_task(self, data: TaskInput, tid: str | None = None):
        check_text(data.title + "\n" + data.details)
        args = (data.title, data.details, data.status, data.priority, now())
        with self.transaction() as db:
            if tid:
                require_changed(
                    db.execute(
                        "UPDATE tasks SET title=?,details=?,status=?,priority=?,updated=? WHERE id=?",
                        (*args, tid),
                    )
                )
            else:
                tid = new_id()
                db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,NULL)", (tid, *args))
        return self.one("SELECT * FROM tasks WHERE id=?", (tid,))

    def delete_task(self, tid):
        with self.transaction() as db:
            require_changed(db.execute("DELETE FROM tasks WHERE id=?", (tid,)))

    def files(self):
        return self.rows("SELECT path,revision,size,updated FROM files ORDER BY path")

    def file(self, path: str):
        return self.one("SELECT * FROM files WHERE path=?", (validate_path(path),))

    @staticmethod
    def _insert_file(db, data: FileInput):
        check_text(data.path + "\n" + data.content)
        db.execute(
            "INSERT INTO files VALUES(?,?,?,?,?)",
            (data.path, data.content, digest(data.content), len(data.content.encode()), now()),
        )

    def save_file(self, data: FileSave):
        check_text(data.path + "\n" + data.content)
        with self.transaction() as db:
            current = db.execute("SELECT revision FROM files WHERE path=?", (data.path,)).fetchone()
            if (current["revision"] if current else None) != data.revision:
                raise Problem("file_conflict", 409)
            if current:
                db.execute("DELETE FROM files WHERE path=?", (data.path,))
            self._insert_file(db, data)
        return self.file(data.path)

    def save_project(self, files: list[FileInput]):
        with self.transaction() as db:
            for f in files:
                try:
                    self._insert_file(db, f)
                except sqlite3.IntegrityError as e:
                    raise Problem("file_conflict", 409) from e
        return [self.file(f.path) for f in files]

    def move_file(self, data: FileMove):
        with self.transaction() as db:
            try:
                cur = db.execute(
                    "UPDATE files SET path=?,updated=? WHERE path=? AND revision=?",
                    (data.destination, now(), data.path, data.revision),
                )
            except sqlite3.IntegrityError as e:
                raise Problem("file_conflict", 409) from e
            if cur.rowcount != 1:
                raise Problem("file_conflict", 409)
        return self.file(data.destination)

    def delete_file(self, path, revision):
        with self.transaction() as db:
            if (
                db.execute("DELETE FROM files WHERE path=? AND revision=?", (path, revision)).rowcount
                != 1
            ):
                raise Problem("file_conflict", 409)

    def export(self):
        chats = [
            ArchiveChat(
                title=c["title"],
                messages=[
                    ArchiveMessage(**m)
                    for m in self.rows(
                        "SELECT role,content FROM messages WHERE conversation_id=? ORDER BY id",
                        (c["id"],),
                    )
                ],
            )
            for c in self.conversations()
        ]
        return Archive(
            version=1,
            memories=self.rows("SELECT title,kind,content FROM memories"),
            tasks=self.rows("SELECT title,details,status,priority FROM tasks"),
            files=self.rows("SELECT path,content FROM files"),
            conversations=chats,
        )

    def restore(self, data: Archive):
        """Merge transaction: fresh IDs, no overwrites or executable state. No preference escalation."""
        check_text(data.model_dump_json())
        stamp = now()
        stats = {"memories": 0, "tasks": 0, "files": 0, "conversations": 0, "skipped": 0}
        with self.transaction() as db:
            for item in data.memories:
                if db.execute(
                    "SELECT 1 FROM memories WHERE title=? AND content=? AND kind=?",
                    (item.title, item.content, item.kind),
                ).fetchone():
                    stats["skipped"] += 1
                    continue
                db.execute(
                    "INSERT INTO memories VALUES(?,?,?,?,?)",
                    (new_id(), item.title, item.content, item.kind, stamp),
                )
                stats["memories"] += 1
            for task in data.tasks:
                if db.execute(
                    "SELECT 1 FROM tasks WHERE title=? AND details=?", (task.title, task.details)
                ).fetchone():
                    stats["skipped"] += 1
                    continue
                db.execute(
                    "INSERT INTO tasks VALUES(?,?,?,?,?,?,NULL)",
                    (new_id(), task.title, task.details, task.status, task.priority, stamp),
                )
                stats["tasks"] += 1
            for f in data.files:
                if db.execute("SELECT 1 FROM files WHERE path=?", (f.path,)).fetchone():
                    stats["skipped"] += 1
                    continue
                self._insert_file(db, f)
                stats["files"] += 1
            for chat in data.conversations:
                cid = new_id()
                db.execute("INSERT INTO conversations VALUES(?,?,?)", (cid, chat.title, stamp))
                db.executemany(
                    "INSERT INTO messages(conversation_id,role,content,created) VALUES(?,?,?,?)",
                    [(cid, m.role, m.content, stamp) for m in chat.messages],
                )
                stats["conversations"] += 1
        return stats
