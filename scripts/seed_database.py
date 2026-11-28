"""Validate and import the supplied build-job dataset into SQLite."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import NamedTuple

from app.database import (
    DEFAULT_DB_PATH,
    PROJECT_ROOT,
    connect_db,
    initialize_database,
)

from app.schemas import BuildJob, validate_job


DEFAULT_SEED_PATH = (
    PROJECT_ROOT / "data" / "build_jobs_seed.json"
)


INSERT_JOB = """
INSERT INTO build_jobs (
    id,
    account_id,
    source,
    status,
    reason_code,
    created_at
)
VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT(id) DO NOTHING
"""


SELECT_JOB = """
SELECT
    id,
    account_id,
    source,
    status,
    reason_code,
    created_at
FROM build_jobs
WHERE id = ?
"""


class ImportResult(NamedTuple):
    read: int
    inserted: int
    unchanged: int
    total: int


def load_jobs(seed_path: Path) -> list[BuildJob]:

    with seed_path.open(encoding="utf-8") as file:
        events = json.load(file)

    if not isinstance(events, list):
        raise ValueError(
            "seed data must be a JSON array"
        )

    jobs = []
    seen_ids = set()

    for index, event in enumerate(events, start=1):

        try:
            job = validate_job(event)

            if job.id in seen_ids:
                raise ValueError(
                    f"duplicate job id: {job.id}"
                )

        except ValueError as exc:
            raise ValueError(
                f"event #{index}: {exc}"
            ) from exc

        seen_ids.add(job.id)
        jobs.append(job)

    return jobs


def seed_database(
    seed_path: Path = DEFAULT_SEED_PATH,
    db_path: Path = DEFAULT_DB_PATH,
) -> ImportResult:

    jobs = load_jobs(seed_path)

    initialize_database(db_path)

    inserted = 0

    with connect_db(db_path) as connection:

        for job in jobs:

            cursor = connection.execute(
                INSERT_JOB,
                job,
            )

            if cursor.rowcount == 1:
                inserted += 1

            else:
                existing = connection.execute(
                    SELECT_JOB,
                    (job.id,),
                ).fetchone()

                if existing is None or tuple(existing) != job:
                    raise ValueError(
                        f"conflicting existing job id: {job.id}"
                    )

        total = connection.execute(
            "SELECT COUNT(*) FROM build_jobs"
        ).fetchone()[0]

    return ImportResult(
        len(jobs),
        inserted,
        len(jobs) - inserted,
        total,
    )


def main() -> int:

    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--seed",
        type=Path,
        default=DEFAULT_SEED_PATH,
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
    )

    args = parser.parse_args()

    try:
        result = seed_database(
            args.seed,
            args.db,
        )

    except (OSError, ValueError, sqlite3.Error) as exc:

        print(
            f"Import failed: {exc}",
            file=sys.stderr,
        )

        return 1

    print(f"Database: {args.db.resolve()}")
    print(f"Events read: {result.read}")
    print(f"Inserted: {result.inserted}")
    print(f"Already present: {result.unchanged}")
    print(f"Total stored: {result.total}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())