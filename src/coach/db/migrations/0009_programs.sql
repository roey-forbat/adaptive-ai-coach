-- 0009: the training plan in the database (v3-2c), so an approved plan update can replace it
-- without editing files or secrets.
--
-- `programs` is append-only: the active plan is the newest row; every earlier version stays,
-- so going back is one more row (source 'restore'). With no rows, the app keeps reading
-- COACH_PROGRAM_FILE as before.
--
-- `plan_updates` holds what the re-plan rules proposed (engine.replan). `key` identifies one
-- situation (rules, week, fitness, volume, and the plan it was made from), so a dismissed or
-- applied update never returns. `base_hash` is the plan it was computed from: applying is
-- refused if the active plan changed since. `program_json` is JSON null for advice only.

CREATE TABLE programs (
    id            INTEGER PRIMARY KEY,
    source        TEXT    NOT NULL CHECK (source IN ('file', 'generated', 'replan', 'restore')),
    note          TEXT    NOT NULL,
    program_json  TEXT    NOT NULL CHECK (json_valid(program_json)),
    created_utc   TEXT    NOT NULL
) STRICT;

CREATE TABLE plan_updates (
    id            INTEGER PRIMARY KEY,
    key           TEXT    NOT NULL UNIQUE,
    base_hash     TEXT    NOT NULL,
    from_week     INTEGER NOT NULL CHECK (from_week >= 1),
    status        TEXT    NOT NULL DEFAULT 'pending'
                          CHECK (status IN ('pending', 'applied', 'dismissed', 'expired')),
    summary_json  TEXT    NOT NULL CHECK (json_valid(summary_json)),
    program_json  TEXT    NOT NULL CHECK (json_valid(program_json)),
    created_utc   TEXT    NOT NULL,
    decided_utc   TEXT
) STRICT;
CREATE INDEX idx_plan_updates_status ON plan_updates (status);
