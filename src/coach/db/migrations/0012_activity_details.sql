-- 0012: one run in detail (v3-8a), computed from the activity's original FIT file: km splits,
-- time in the watch's own heart-rate zones, heart-rate drift and a thinned series for the
-- charts. One row per activity, also when there was nothing to read, so a file is downloaded
-- for this at most once. `detail_json` holds only numbers (distance, time, heart rate,
-- altitude), never GPS positions or names.

CREATE TABLE activity_details (
    activity_id  INTEGER PRIMARY KEY REFERENCES activities (id),
    status       TEXT    NOT NULL CHECK (status IN ('ok', 'no_track', 'not_fit', 'error')),
    detail_json  TEXT    NOT NULL DEFAULT 'null' CHECK (json_valid(detail_json)),
    fetched_utc  TEXT    NOT NULL
) STRICT;
