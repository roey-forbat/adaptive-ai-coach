-- 0008: phone notifications (v2-4, Web Push). One row per phone/browser that turned
-- notifications on. `endpoint` is the push service URL for that phone (a capability: anyone
-- holding it and the keys could message the phone), so it is never logged. `p256dh` and
-- `auth` are the phone's public encryption key and auth secret (RFC 8291).

CREATE TABLE push_subscriptions (
    id           INTEGER PRIMARY KEY,
    endpoint     TEXT    NOT NULL UNIQUE CHECK (endpoint LIKE 'https://%'),
    p256dh       TEXT    NOT NULL,
    auth         TEXT    NOT NULL,
    created_utc  TEXT    NOT NULL,
    last_ok_utc  TEXT,
    failures     INTEGER NOT NULL DEFAULT 0 CHECK (failures >= 0)
) STRICT;
