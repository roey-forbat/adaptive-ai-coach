-- 0007: a fourth proposal rule, ease_after_effort (v2-3d: check-in effort feeds the plan).
-- SQLite can't change a CHECK constraint in place, so the table is rebuilt and its rows
-- copied. Ids are renumbered (not copied) so Postgres's identity sequence stays in step;
-- they are only held briefly by the app, which reloads its list after a deploy.

CREATE TABLE proposals_new (
    id           INTEGER PRIMARY KEY,
    key          TEXT    NOT NULL UNIQUE,
    rule         TEXT    NOT NULL CHECK (rule IN ('ease_quality', 'cap_long_run', 'pain_long_run',
                                                  'ease_after_effort')),
    day          TEXT    NOT NULL,  -- the session's date (athlete-local YYYY-MM-DD)
    status       TEXT    NOT NULL DEFAULT 'pending'
                         CHECK (status IN ('pending', 'applied', 'dismissed', 'expired')),
    title        TEXT    NOT NULL,
    reason       TEXT    NOT NULL,
    change_json  TEXT    NOT NULL CHECK (json_valid(change_json)),
    created_utc  TEXT    NOT NULL,
    decided_utc  TEXT
) STRICT;
INSERT INTO proposals_new (key, rule, day, status, title, reason, change_json, created_utc,
                           decided_utc)
    SELECT key, rule, day, status, title, reason, change_json, created_utc, decided_utc
    FROM proposals ORDER BY id;
DROP TABLE proposals;
ALTER TABLE proposals_new RENAME TO proposals;
CREATE INDEX idx_proposals_status_day ON proposals (status, day);
