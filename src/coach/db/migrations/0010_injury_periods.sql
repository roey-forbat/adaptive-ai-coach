-- 0010: injury periods (v3-7). The athlete says "injured from A, back around B"; the app then
-- shows cross-training instead of runs until B, and two return weeks after it (engine.injury).
-- One row per period; changing the dates updates the row; "cancelled" keeps it for history.
-- Only the athlete writes here, from the app (POST /api/injury*). Nothing is ever deleted.

CREATE TABLE injury_periods (
    id           INTEGER PRIMARY KEY,
    start_date   TEXT    NOT NULL CHECK (length(start_date) = 10),
    end_date     TEXT    NOT NULL CHECK (length(end_date) = 10),
    note         TEXT    NOT NULL DEFAULT '' CHECK (length(note) <= 120),
    status       TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cancelled')),
    created_utc  TEXT    NOT NULL,
    updated_utc  TEXT    NOT NULL,
    CHECK (end_date >= start_date)
) STRICT;
