import json
import sqlite3
from pathlib import Path

import pytest

from app.database import connect_db

from scripts.seed_database import (
    DEFAULT_SEED_PATH,
    seed_database,
)


def event(**overrides):

    return {
        "id": "job_1",
        "account_id": "acct_1",
        "source": "git",
        "status": "live",
        "reason_code": None,
        "created_at": "2026-11-20T05:30:00+05:30",
        **overrides,
    }


def write_seed(
    path: Path,
    events: object,
) -> Path:

    path.write_text(
        json.dumps(events),
        encoding="utf-8",
    )

    return path


def test_actual_dataset(tmp_path):

    db = tmp_path / "jobs.db"

    result = seed_database(
        DEFAULT_SEED_PATH,
        db,
    )

    assert result == (477, 477, 0, 477)

    with connect_db(db) as connection:

        counts = dict(
            connection.execute(
                """
                SELECT status, COUNT(*)
                FROM build_jobs
                GROUP BY status
                """
            ).fetchall()
        )

        accounts = connection.execute(
            """
            SELECT COUNT(DISTINCT account_id)
            FROM build_jobs
            """
        ).fetchone()[0]

    assert counts == {
        "live": 400,
        "failed": 77,
    }

    assert accounts == 25


def test_normalization_and_repeat_import(tmp_path):

    live = event()

    del live["reason_code"]

    seed = write_seed(
        tmp_path / "seed.json",
        [
            live,
            event(
                id="job_2",
                status="failed",
                reason_code="build_error",
            ),
        ],
    )

    db = tmp_path / "jobs.db"

    assert seed_database(seed, db) == (2, 2, 0, 2)

    assert seed_database(seed, db) == (2, 0, 2, 2)

    with connect_db(db) as connection:

        row = connection.execute(
            """
            SELECT created_at, reason_code
            FROM build_jobs
            WHERE id = ?
            """,
            ("job_1",),
        ).fetchone()

    assert tuple(row) == (
        "2026-11-20T00:00:00.000000Z",
        None,
    )


@pytest.mark.parametrize(
    "invalid_event",
    [
        event(status="queued"),
        event(status="failed"),
        event(
            status="failed",
            reason_code="unknown",
        ),
        event(reason_code="build_error"),
        event(
            created_at="2026-11-20T00:00:00"
        ),
        event(created_at="not-a-date"),
        event(source="unknown"),
        event(id=""),
        event(extra="unexpected"),
        {"id": "job_1"},
    ],
)
def test_invalid_event_does_not_import(
    tmp_path,
    invalid_event,
):

    seed = write_seed(
        tmp_path / "seed.json",
        [
            event(id="valid"),
            invalid_event,
        ],
    )

    db = tmp_path / "jobs.db"

    with pytest.raises(
        ValueError,
        match="event #2",
    ):
        seed_database(seed, db)

    assert not db.exists()


def test_duplicate_in_seed(tmp_path):

    seed = write_seed(
        tmp_path / "seed.json",
        [
            event(),
            event(),
        ],
    )

    with pytest.raises(
        ValueError,
        match="duplicate job id",
    ):
        seed_database(
            seed,
            tmp_path / "jobs.db",
        )


def test_conflict_rolls_back_new_rows(tmp_path):

    db = tmp_path / "jobs.db"

    seed = write_seed(
        tmp_path / "seed.json",
        [event()],
    )

    seed_database(seed, db)

    write_seed(
        seed,
        [
            event(id="job_2"),
            event(account_id="different"),
        ],
    )

    with pytest.raises(
        ValueError,
        match="conflicting existing job id",
    ):
        seed_database(seed, db)

    with connect_db(db) as connection:

        rows = connection.execute(
            """
            SELECT id, account_id
            FROM build_jobs
            """
        ).fetchall()

    assert [tuple(row) for row in rows] == [
        ("job_1", "acct_1")
    ]


def test_invalid_root(tmp_path):

    seed = write_seed(
        tmp_path / "seed.json",
        {},
    )

    with pytest.raises(
        ValueError,
        match="JSON array",
    ):
        seed_database(
            seed,
            tmp_path / "jobs.db",
        )


def test_empty_seed(tmp_path):

    seed = write_seed(
        tmp_path / "seed.json",
        [],
    )

    assert seed_database(
        seed,
        tmp_path / "jobs.db",
    ) == (0, 0, 0, 0)


def test_database_rejects_failed_job_without_reason(
    tmp_path,
):

    db = tmp_path / "jobs.db"

    seed = write_seed(
        tmp_path / "seed.json",
        [],
    )

    seed_database(seed, db)

    with pytest.raises(sqlite3.IntegrityError):

        with connect_db(db) as connection:

            connection.execute(
                """
                INSERT INTO build_jobs
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "job_1",
                    "acct_1",
                    "git",
                    "failed",
                    None,
                    "2026-11-20T00:00:00.000000Z",
                ),
            )