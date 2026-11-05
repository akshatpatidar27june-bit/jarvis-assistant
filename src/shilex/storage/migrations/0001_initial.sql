-- Milestone 1 schema.
-- Conventions for user-owned (future-syncable) tables:
--   id TEXT (UUIDv7 hex), owner_id, created_at, updated_at, deleted_at (tombstone), rev.

CREATE TABLE app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE tasks (
    id             TEXT PRIMARY KEY,
    title          TEXT NOT NULL,
    tool_id        TEXT,
    state          TEXT NOT NULL,
    correlation_id TEXT,
    error          TEXT,
    created_at     TEXT NOT NULL,
    finished_at    TEXT
);
CREATE INDEX idx_tasks_created ON tasks(created_at);

CREATE TABLE task_steps (
    task_id     TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    label       TEXT NOT NULL,
    state       TEXT NOT NULL,
    detail      TEXT,
    started_at  TEXT,
    finished_at TEXT,
    PRIMARY KEY (task_id, position)
);

CREATE TABLE confirmations (
    id           TEXT PRIMARY KEY,
    task_id      TEXT,
    tool_id      TEXT NOT NULL,
    risk         TEXT NOT NULL,
    title        TEXT NOT NULL,
    args_digest  TEXT NOT NULL,
    state        TEXT NOT NULL,
    origin       TEXT,
    evidence     TEXT,
    created_at   TEXT NOT NULL,
    resolved_at  TEXT
);

CREATE TABLE audit_log (
    id           TEXT PRIMARY KEY,
    ts           TEXT NOT NULL,
    tool_id      TEXT NOT NULL,
    decision     TEXT NOT NULL,
    outcome      TEXT NOT NULL,
    duration_ms  INTEGER,
    args_redacted TEXT,
    detail       TEXT
);
CREATE INDEX idx_audit_ts ON audit_log(ts);

CREATE TABLE app_aliases (
    id          TEXT PRIMARY KEY,
    owner_id    TEXT NOT NULL,
    alias       TEXT NOT NULL,
    target      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    deleted_at  TEXT,
    rev         INTEGER NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX idx_alias_owner ON app_aliases(owner_id, alias) WHERE deleted_at IS NULL;

CREATE TABLE transcript_turns (
    id          TEXT PRIMARY KEY,
    owner_id    TEXT NOT NULL,
    role        TEXT NOT NULL,
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX idx_transcript_created ON transcript_turns(created_at);
