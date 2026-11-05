-- Local contact book. Same sync conventions as other user-owned tables.

CREATE TABLE contacts (
    id           TEXT PRIMARY KEY,
    owner_id     TEXT NOT NULL,
    display_name TEXT NOT NULL,
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    deleted_at   TEXT,
    rev          INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX idx_contacts_owner ON contacts(owner_id) WHERE deleted_at IS NULL;

CREATE TABLE contact_aliases (
    contact_id TEXT NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    alias      TEXT NOT NULL,
    normalized TEXT NOT NULL,
    PRIMARY KEY (contact_id, normalized)
);
CREATE INDEX idx_alias_normalized ON contact_aliases(normalized);

CREATE TABLE contact_identities (
    contact_id TEXT NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL,
    value      TEXT NOT NULL,
    label      TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (contact_id, kind, value)
);
CREATE INDEX idx_identity_value ON contact_identities(kind, value);
