"""SQLite-backed implementations of persistence contracts."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from shilex.core.ids import new_id
from shilex.safety.audit import ToolAuditRecord
from shilex.safety.confirmation import ConfirmationSnapshot
from shilex.storage.database import Database
from shilex.tasks.model import TaskSnapshot


class SqliteTaskSink:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def save(self, task: TaskSnapshot) -> None:
        def write(conn: Any) -> None:
            with conn:
                conn.execute("BEGIN")
                conn.execute(
                    "INSERT OR REPLACE INTO tasks(id, title, tool_id, state, correlation_id, error,"
                    " created_at, finished_at) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        task.id,
                        task.title,
                        task.tool_id,
                        task.state.value,
                        task.correlation_id,
                        task.error,
                        task.created_at.isoformat(),
                        task.finished_at.isoformat() if task.finished_at else None,
                    ),
                )
                conn.execute("DELETE FROM task_steps WHERE task_id = ?", (task.id,))
                conn.executemany(
                    "INSERT INTO task_steps(task_id, position, label, state, detail, started_at,"
                    " finished_at) VALUES (?,?,?,?,?,?,?)",
                    [
                        (
                            task.id,
                            s.position,
                            s.label,
                            s.state.value,
                            s.detail,
                            s.started_at.isoformat() if s.started_at else None,
                            s.finished_at.isoformat() if s.finished_at else None,
                        )
                        for s in task.steps
                    ],
                )

        await self._db.run(write)


class SqliteAudit:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def record_tool_call(self, record: ToolAuditRecord) -> None:
        await self._db.execute(
            "INSERT INTO audit_log(id, ts, tool_id, decision, outcome, duration_ms,"
            " args_redacted, detail) VALUES (?,?,?,?,?,?,?,?)",
            (
                new_id("aud"),
                record.ts.isoformat(),
                record.tool_id,
                record.decision,
                record.outcome,
                record.duration_ms,
                record.args_redacted,
                record.detail,
            ),
        )

    async def record_confirmation(
        self, snapshot: ConfirmationSnapshot, args_digest: str, evidence: dict[str, Any] | None
    ) -> None:
        await self._db.execute(
            "INSERT OR REPLACE INTO confirmations(id, task_id, tool_id, risk, title, args_digest,"
            " state, origin, evidence, created_at, resolved_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                snapshot.id,
                snapshot.task_id,
                snapshot.tool_id,
                snapshot.risk.name,
                snapshot.preview.title,
                args_digest,
                snapshot.state.value,
                snapshot.resolved_by.value if snapshot.resolved_by else None,
                json.dumps(evidence) if evidence else None,
                snapshot.created_at.isoformat(),
                datetime.now(snapshot.created_at.tzinfo).isoformat(),
            ),
        )


class TranscriptStore:
    def __init__(self, db: Database, owner_id: str) -> None:
        self._db = db
        self._owner_id = owner_id

    async def add(self, role: str, text: str, at: datetime) -> None:
        await self._db.execute(
            "INSERT INTO transcript_turns(id, owner_id, role, text, created_at) VALUES (?,?,?,?,?)",
            (new_id("tr"), self._owner_id, role, text, at.isoformat()),
        )

    async def recent(self, limit: int = 60) -> list[dict[str, str]]:
        """Last saved turns, oldest first (shown in the conversation panel at start)."""
        rows = await self._db.fetch_all(
            "SELECT role, text, created_at FROM transcript_turns WHERE owner_id=?"
            " AND role IN ('user','assistant') ORDER BY created_at DESC LIMIT ?",
            (self._owner_id, limit),
        )
        return [
            {"role": r["role"], "text": r["text"], "at": r["created_at"]} for r in reversed(rows)
        ]

    async def search(
        self, words: list[str], since: datetime, limit: int = 12
    ) -> list[dict[str, str]]:
        """Turns since ``since`` containing any of ``words`` (most matches first, then
        newest), each with the reply that followed it."""
        if not words:
            return []
        hits = " + ".join("(instr(lower(text), ?) > 0)" for _ in words)
        rows = await self._db.fetch_all(
            f"SELECT created_at, role, text, {hits} AS score FROM transcript_turns"  # noqa: S608
            " WHERE owner_id=? AND role IN ('user','assistant') AND created_at>=?"
            " AND score > 0 ORDER BY score DESC, created_at DESC LIMIT ?",
            (*[w.lower() for w in words], self._owner_id, since.isoformat(), limit),
        )
        found = []
        for r in rows:
            reply = await self._db.fetch_one(
                "SELECT text FROM transcript_turns WHERE owner_id=? AND created_at>?"
                " AND role=? ORDER BY created_at LIMIT 1",
                (self._owner_id, r["created_at"], "assistant" if r["role"] == "user" else "user"),
            )
            found.append(
                {
                    "at": str(r["created_at"])[:16].replace("T", " "),
                    "who": "user" if r["role"] == "user" else "you",
                    "text": str(r["text"])[:400],
                    "next": str(reply["text"])[:300] if reply else "",
                }
            )
        return found

    def recent_brief_sync(self, since: datetime, before: datetime, budget: int = 6_000) -> str:
        """Earlier conversation for session instructions: newest turns within budget,
        oldest first, each clipped. Only turns between ``since`` and ``before``."""
        rows = self._db.run_sync(
            lambda c: c.execute(
                "SELECT role, text, created_at FROM transcript_turns WHERE owner_id=?"
                " AND role IN ('user','assistant') AND created_at>=? AND created_at<?"
                " ORDER BY created_at DESC LIMIT 200",
                (self._owner_id, since.isoformat(), before.isoformat()),
            ).fetchall()
        )
        lines: list[str] = []
        used = 0
        for role, text, at in rows:
            who, clip = ("User", 240) if role == "user" else ("You", 160)
            line = (
                f"[{str(at)[5:16].replace('T', ' ')}] {who}: {' '.join(str(text).split())[:clip]}"
            )
            if used + len(line) > budget:
                break
            lines.append(line)
            used += len(line)
        return "\n".join(reversed(lines))

    async def prune(self, retention_days: int, now: datetime) -> None:
        if retention_days <= 0:
            await self._db.execute("DELETE FROM transcript_turns")
            return
        cutoff = (now - timedelta(days=retention_days)).isoformat()
        await self._db.execute("DELETE FROM transcript_turns WHERE created_at < ?", (cutoff,))


class MetaStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get_sync(self, key: str) -> str | None:
        row = self._db.run_sync(
            lambda c: c.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
        )
        return None if row is None else str(row[0])

    def set_sync(self, key: str, value: str) -> None:
        self._db.run_sync(
            lambda c: c.execute(
                "INSERT OR REPLACE INTO app_meta(key, value) VALUES (?, ?)", (key, value)
            )
        )
