-- 0013: what was lifted, per exercise (v3-8b), from Garmin's own summary of a gym activity
-- (`summarizedExerciseSets`). Replaced with every sync of the session, so a weight corrected
-- in Garmin Connect afterwards comes through. Garmin's exercise codes and numbers only.

CREATE TABLE strength_exercises (
    session_id  INTEGER NOT NULL REFERENCES strength_sessions (id) ON DELETE CASCADE,
    position    INTEGER NOT NULL CHECK (position >= 0),
    category    TEXT    NOT NULL,
    exercise    TEXT,
    sets        INTEGER NOT NULL CHECK (sets BETWEEN 1 AND 200),
    reps        INTEGER NOT NULL CHECK (reps BETWEEN 0 AND 5000),
    max_kg      REAL    CHECK (max_kg > 0),
    volume_kg   REAL    NOT NULL CHECK (volume_kg >= 0),
    duration_s  REAL    CHECK (duration_s >= 0),
    PRIMARY KEY (session_id, position)
) STRICT;
