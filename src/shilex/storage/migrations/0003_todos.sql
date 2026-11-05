-- Personal to-dos (separate from calendar events and from execution tasks).
-- Views (Inbox/Today/Upcoming) are derived from status + due_date at read time.

CREATE TABLE todos (
    id           TEXT PRIMARY KEY,
    owner_id     TEXT NOT NULL,
    title        TEXT NOT NULL,
    notes        TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'open',   -- open | waiting | completed
    due_date     TEXT,                           -- ISO date, local
    waiting_on   TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    completed_at TEXT,
    deleted_at   TEXT,
    rev          INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX idx_todos_owner ON todos(owner_id, status) WHERE deleted_at IS NULL;
