from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from coach.db import connect, migrate
from coach.db.migrate import MigrationError, applied_versions, discover

EXPECTED_TABLES = {
    "athlete_profile", "goals", "activities", "exercises", "strength_sessions",
    "strength_sets", "daily_wellness", "feedback", "sync_state", "audit_log",
    "schema_migrations", "planned_workouts", "calendar_events", "coach_outputs", "chat_messages",
    "proposals", "push_subscriptions", "programs", "plan_updates", "injury_periods",
    "activity_intervals", "activity_details", "strength_exercises",
}  # fmt: skip


def _tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {r[0] for r in rows}


def test_fresh_database_gets_full_schema() -> None:
    conn = connect(":memory:")
    assert migrate(conn) == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]
    assert _tables(conn) >= EXPECTED_TABLES
    assert conn.execute("SELECT COUNT(*) FROM exercises").fetchone()[0] > 0
    conn.close()


def test_migrate_is_idempotent(conn: sqlite3.Connection) -> None:
    assert migrate(conn) == []
    assert applied_versions(conn) == {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13}


def test_file_database_uses_wal_and_foreign_keys(tmp_path: Path) -> None:
    db = tmp_path / "nested" / "coach.sqlite"
    conn = connect(db)
    migrate(conn)
    assert db.exists()
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    conn.close()


def test_failed_migration_rolls_back(tmp_path: Path) -> None:
    (tmp_path / "0001_ok.sql").write_text("CREATE TABLE a (x INTEGER) STRICT;", encoding="utf-8")
    (tmp_path / "0002_broken.sql").write_text(
        "CREATE TABLE b (x INTEGER) STRICT;\nTHIS IS NOT SQL;", encoding="utf-8"
    )
    conn = connect(":memory:")
    with pytest.raises(MigrationError, match="0002_broken"):
        migrate(conn, tmp_path)
    assert "a" in _tables(conn)
    assert "b" not in _tables(conn)  # partial work from the failed file was rolled back
    assert applied_versions(conn) == {1}
    conn.close()


@pytest.mark.parametrize("bad_name", ["1_short.sql", "0001-Dash.sql", "0001_UPPER.sql"])
def test_badly_named_migration_rejected(tmp_path: Path, bad_name: str) -> None:
    (tmp_path / bad_name).write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(MigrationError, match="badly named"):
        discover(tmp_path)


def test_duplicate_versions_rejected(tmp_path: Path) -> None:
    (tmp_path / "0001_a.sql").write_text("SELECT 1;", encoding="utf-8")
    (tmp_path / "0001_b.sql").write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(MigrationError, match="duplicate"):
        discover(tmp_path)


def test_audit_log_is_append_only(conn: sqlite3.Connection) -> None:
    conn.execute(
        "INSERT INTO audit_log (ts_utc, actor, action, entity) VALUES ('t', 'system', 'x', 'y')"
    )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE audit_log SET action = 'z'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("DELETE FROM audit_log")


def test_check_constraints_reject_bad_rows(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO activities (source, source_id, sport, start_utc, duration_s, avg_hr, "
            "created_utc, updated_utc) VALUES ('synthetic', 'x', 'run', 't', 60, 400, 't', 't')"
        )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO activities (source, source_id, sport, start_utc, duration_s, "
            "created_utc, updated_utc) VALUES ('scraper', 'x', 'run', 't', 60, 't', 't')"
        )


def test_0007_keeps_proposals_and_allows_the_effort_rule(tmp_path: Path) -> None:
    import shutil

    src = Path(__file__).resolve().parents[2] / "src" / "coach" / "db" / "migrations"
    old = tmp_path / "up_to_6"
    old.mkdir()
    for f in sorted(src.glob("000[1-6]_*.sql")):
        shutil.copy(f, old / f.name)
    conn = connect(":memory:")
    migrate(conn, old)
    insert = (
        "INSERT INTO proposals (key, rule, day, status, title, reason, change_json, created_utc)"
        " VALUES (?, ?, '2026-12-02', ?, 't', 'r', '{}', '2026-12-01T00:00:00Z')"
    )
    conn.execute(insert, ("a", "cap_long_run", "dismissed"))
    conn.execute(insert, ("b", "ease_quality", "pending"))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert, ("c", "ease_after_effort", "pending"))
    assert migrate(conn) == [7, 8, 9, 10, 11, 12, 13]
    rows = conn.execute("SELECT id, key, status FROM proposals ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [(1, "a", "dismissed"), (2, "b", "pending")]
    conn.execute(insert, ("c", "ease_after_effort", "pending"))
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    assert "idx_proposals_status_day" in names and "proposals_new" not in _tables(conn)
    conn.close()


class _FakePg:
    """Records statements like a Postgres connection would receive them."""

    def __init__(self, fail_on: str | None = None) -> None:
        self.log: list[str] = []
        self.fail_on = fail_on
        self.in_transaction = False

    def execute(self, sql: str, params: object = None) -> _FakePg:
        self.log.append(sql.split("(")[0].strip() if "advisory" not in sql else sql)
        self.in_transaction = True
        return self

    def executescript(self, sql: str) -> None:
        if self.fail_on and self.fail_on in sql:
            self.in_transaction = True  # a failed statement leaves the transaction open
            raise sqlite3.OperationalError("boom")
        self.log.append("DDL")
        self.in_transaction = True

    def fetchall(self) -> list[object]:
        return []

    def __iter__(self) -> object:
        return iter([])

    def commit(self) -> None:
        self.in_transaction = False

    def rollback(self) -> None:
        self.log.append("ROLLBACK")
        self.in_transaction = False


def test_postgres_migrations_run_under_one_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib

    m = importlib.import_module("coach.db.migrate")

    monkeypatch.setattr(m, "dialect", lambda conn: "postgres")
    fake = _FakePg()
    assert m.migrate(fake) == [v.version for v in discover()]  # type: ignore[arg-type]
    lock, unlock = (
        f"SELECT pg_advisory_lock({m.LOCK_KEY})",
        f"SELECT pg_advisory_unlock({m.LOCK_KEY})",
    )
    assert fake.log[0] == lock and fake.log[-1] == unlock
    assert fake.log[1] == "CREATE TABLE IF NOT EXISTS schema_migrations"  # read after the lock


def test_the_postgres_lock_is_released_after_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib

    m = importlib.import_module("coach.db.migrate")

    monkeypatch.setattr(m, "dialect", lambda conn: "postgres")
    fake = _FakePg(fail_on="injury_periods")
    with pytest.raises(MigrationError, match="0010_injury_periods"):
        m.migrate(fake)  # type: ignore[arg-type]
    assert fake.log[-1] == f"SELECT pg_advisory_unlock({m.LOCK_KEY})"
    assert "ROLLBACK" in fake.log


@pytest.mark.postgres
def test_concurrent_postgres_migrations_do_not_clash(pg_url: str) -> None:
    from concurrent.futures import ThreadPoolExecutor

    def run() -> list[int]:
        conn = connect(pg_url)
        try:
            return migrate(conn)
        finally:
            conn.close()

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: run(), range(2)))
    assert sorted(results, key=len) == [[], [v.version for v in discover()]]
