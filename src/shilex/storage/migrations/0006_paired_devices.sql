-- Phones paired for remote control. Only a SHA-256 of each device token is
-- stored; the token itself lives on the phone.

CREATE TABLE paired_devices (
    id           TEXT PRIMARY KEY,
    owner_id     TEXT NOT NULL,
    name         TEXT NOT NULL,
    token_hash   TEXT NOT NULL UNIQUE,
    created_at   TEXT NOT NULL,
    last_seen_at TEXT,
    revoked_at   TEXT
);
CREATE INDEX idx_paired_devices_owner ON paired_devices(owner_id);
