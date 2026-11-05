-- Local copy of the user's Google Contacts (read-only mirror, wiped on disconnect)
-- and how often the user reaches each phone number / email through the assistant.

CREATE TABLE google_contacts (
    resource_name TEXT PRIMARY KEY,
    owner_id      TEXT NOT NULL,
    display_name  TEXT NOT NULL,
    data          TEXT NOT NULL,  -- JSON: {"aliases": [...], "phones": [...], "emails": [...]}
    updated_at    TEXT NOT NULL
);
CREATE INDEX idx_google_contacts_owner ON google_contacts(owner_id);

CREATE TABLE contact_usage (
    owner_id     TEXT NOT NULL,
    identity     TEXT NOT NULL,  -- "phone:<last 10 digits>" or "email:<address>"
    score        REAL NOT NULL,  -- uses, halving every 60 days without contact
    uses         INTEGER NOT NULL,
    last_used_at TEXT NOT NULL,
    PRIMARY KEY (owner_id, identity)
);
