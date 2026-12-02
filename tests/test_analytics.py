from datetime import date, datetime, timedelta, timezone

import pytest

from app.database import connect_db, initialize_database
from app.schemas import TimeWindow, utc_timestamp
from app.services.analytics import get_failure_analytics, resolve_window
from scripts.seed_database import DEFAULT_SEED_PATH, seed_database


@pytest.fixture
def seeded_db(tmp_path):
    db = tmp_path / "jobs.db"
    seed_database(DEFAULT_SEED_PATH, db)
    return db


def test_last_calendar_week(seeded_db):
    window = resolve_window(start=date(2026, 11, 20), end=date(2026, 11, 27))
    result = get_failure_analytics(window, seeded_db)

    assert (result.total_jobs, result.successful_jobs, result.failed_jobs) == (166, 124, 42)
    assert result.failure_rate_percent == 25.30
    assert {reason: stats.count for reason, stats in result.breakdown.items()} == {
        "clone_failed": 7,
        "private_repo": 7,
        "output_missing": 6,
        "site_too_large": 5,
        "too_large": 5,
        "build_error": 4,
        "install_timeout": 4,
        "too_many_files": 4,
    }
    assert result.breakdown["clone_failed"].failure_rate_percent == 4.22
    assert result.breakdown["clone_failed"].share_of_failures_percent == 16.67
    assert sum(stats.count for stats in result.breakdown.values()) == result.failed_jobs


def test_full_dataset(seeded_db):
    window = resolve_window(start=date(2026, 10, 27), end=date(2026, 11, 27))
    result = get_failure_analytics(window, seeded_db)

    assert (result.total_jobs, result.successful_jobs, result.failed_jobs) == (477, 400, 77)
    assert result.failure_rate_percent == 16.14
    assert {reason: stats.count for reason, stats in result.breakdown.items()} == {
        "private_repo": 14,
        "clone_failed": 10,
        "output_missing": 10,
        "too_large": 10,
        "build_error": 9,
        "site_too_large": 9,
        "too_many_files": 9,
        "install_timeout": 6,
    }


def test_empty_window(seeded_db):
    result = get_failure_analytics(
        resolve_window(start=date(2026, 12, 1), end=date(2026, 12, 2)), seeded_db
    )
    assert (result.total_jobs, result.successful_jobs, result.failed_jobs) == (0, 0, 0)
    assert result.failure_rate_percent == 0.0
    assert result.breakdown == {}


def insert_job(db, job_id, created_at, status="live", reason=None):
    with connect_db(db) as connection:
        connection.execute(
            "INSERT INTO build_jobs VALUES (?, ?, ?, ?, ?, ?)",
            (job_id, "acct_1", "git", status, reason, utc_timestamp(created_at)),
        )


@pytest.mark.parametrize("status, reason, expected_rate", [
    ("live", None, 0.0),
    ("failed", "build_error", 100.0),
])
def test_single_outcome(tmp_path, status, reason, expected_rate):
    db = tmp_path / "jobs.db"
    initialize_database(db)
    window = resolve_window(start=date(2026, 11, 20), end=date(2026, 11, 21))
    insert_job(db, "job_1", window.start, status, reason)

    result = get_failure_analytics(window, db)
    assert result.total_jobs == 1
    assert result.failure_rate_percent == expected_rate
    if status == "live":
        assert (result.successful_jobs, result.failed_jobs) == (1, 0)
        assert result.breakdown == {}
    else:
        assert (result.successful_jobs, result.failed_jobs) == (0, 1)
        assert result.breakdown[reason].model_dump() == {
            "count": 1,
            "failure_rate_percent": 100.0,
            "share_of_failures_percent": 100.0,
        }


def test_half_open_boundaries(tmp_path):
    db = tmp_path / "jobs.db"
    initialize_database(db)
    window = resolve_window(start=date(2026, 11, 20), end=date(2026, 11, 21))
    tick = timedelta(microseconds=1)

    insert_job(db, "before", window.start - tick)
    insert_job(db, "at_start", window.start, "failed", "build_error")
    insert_job(db, "before_end", window.end - tick)
    insert_job(db, "at_end", window.end, "failed", "clone_failed")

    result = get_failure_analytics(window, db)
    assert (result.total_jobs, result.successful_jobs, result.failed_jobs) == (2, 1, 1)
    assert list(result.breakdown) == ["build_error"]
    assert result.failure_rate_percent == 50.0


def test_rolling_and_default_window(seeded_db):
    now = datetime(2026, 11, 27, 5, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    window = resolve_window(days=7, now=now)

    assert window.start == datetime(2026, 11, 20, tzinfo=timezone.utc)
    assert window.end == datetime(2026, 11, 27, tzinfo=timezone.utc)
    assert resolve_window(now=now) == window
    assert get_failure_analytics(window, seeded_db).failed_jobs == 42


@pytest.mark.parametrize("params", [
    {"start": date(2026, 11, 20)},
    {"end": date(2026, 11, 27)},
    {"start": date(2026, 11, 20), "end": date(2026, 11, 27), "days": 7},
    {"start": date(2026, 11, 27), "end": date(2026, 11, 20)},
    {"start": date(2026, 11, 20), "end": date(2026, 11, 20)},
    {"days": 0},
    {"days": -7},
    {"days": 10**10},
    {"now": datetime(2026, 11, 27)},
])
def test_invalid_windows(params):
    with pytest.raises(ValueError):
        resolve_window(**params)


def test_naive_time_window_rejected():
    with pytest.raises(ValueError):
        TimeWindow(start=datetime(2026, 11, 20), end=datetime(2026, 11, 27))


def test_missing_database(tmp_path):
    db = tmp_path / "missing.db"
    with pytest.raises(FileNotFoundError):
        get_failure_analytics(resolve_window(days=7), db)
    assert not db.exists()