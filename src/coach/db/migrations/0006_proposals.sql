-- 0006: plan-change proposals (v2-3c). The engine proposes; the athlete applies or dismisses.
-- `key` identifies one proposal (rule + day + the proposed change), so a dismissed or applied
-- proposal is never shown again, while a changed situation gets a new key.
-- Applying writes to Google Calendar only through services.calendar_write after a preview.

CREATE TABLE proposals (
    id           INTEGER PRIMARY KEY,
    key          TEXT    NOT NULL UNIQUE,
    rule         TEXT    NOT NULL CHECK (rule IN ('ease_quality', 'cap_long_run', 'pain_long_run')),
    day          TEXT    NOT NULL,  -- the session's date (athlete-local YYYY-MM-DD)
    status       TEXT    NOT NULL DEFAULT 'pending'
                         CHECK (status IN ('pending', 'applied', 'dismissed', 'expired')),
    title        TEXT    NOT NULL,
    reason       TEXT    NOT NULL,
    change_json  TEXT    NOT NULL CHECK (json_valid(change_json)),
    created_utc  TEXT    NOT NULL,
    decided_utc  TEXT
) STRICT;
CREATE INDEX idx_proposals_status_day ON proposals (status, day);
