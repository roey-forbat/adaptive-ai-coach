-- 0011: the reps of an interval session (v3-7), read from the activity's original FIT file
-- (GET /download-service/files/activity/{activityId}, verified in the Personal API spec on
-- 2026-12-19). One row per activity, also when there was nothing to read, so a file is
-- downloaded at most once. `reps_json` holds only lap numbers (distance, time, heart rate),
-- never GPS or names.

CREATE TABLE activity_intervals (
    activity_id  INTEGER PRIMARY KEY REFERENCES activities (id),
    status       TEXT    NOT NULL CHECK (status IN ('ok', 'no_structure', 'not_fit', 'error')),
    reps_json    TEXT    NOT NULL DEFAULT 'null' CHECK (json_valid(reps_json)),
    fetched_utc  TEXT    NOT NULL
) STRICT;
