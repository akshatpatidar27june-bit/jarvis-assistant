-- Routines: a name, the phrases that start it, and plain-language steps the
-- assistant carries out with its normal tools (approvals still apply).

CREATE TABLE routines (
    id         TEXT PRIMARY KEY,
    owner_id   TEXT NOT NULL,
    name       TEXT NOT NULL,
    phrases    TEXT NOT NULL,  -- JSON list
    steps      TEXT NOT NULL,  -- JSON list
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    rev        INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX idx_routines_owner ON routines(owner_id) WHERE deleted_at IS NULL;
