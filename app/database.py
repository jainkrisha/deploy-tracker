"""SQLite configuration and schema."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "build_jobs.db"


SCHEMA = """
CREATE TABLE IF NOT EXISTS build_jobs (
    id TEXT PRIMARY KEY NOT NULL,
    account_id TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('git', 'zip')),
    status TEXT NOT NULL CHECK (status IN ('live', 'failed')),
    reason_code TEXT,
    created_at TEXT NOT NULL,
    CHECK (
        (status = 'live' AND reason_code IS NULL)
        OR
        (status = 'failed' AND reason_code IS NOT NULL AND reason_code IN (
            'install_timeout', 'output_missing', 'too_large', 'clone_failed',
            'private_repo', 'too_many_files', 'build_error', 'site_too_large'
        ))
    )
);

CREATE INDEX IF NOT EXISTS idx_build_jobs_created_at
    ON build_jobs (created_at);
"""


@contextmanager
def connect_db(
    db_path: Path = DEFAULT_DB_PATH,
) -> Iterator[sqlite3.Connection]:
    """Commit on success, roll back on error, and always close."""

    connection = sqlite3.connect(db_path, timeout=5.0)
    connection.row_factory = sqlite3.Row

    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database(
    db_path: Path = DEFAULT_DB_PATH,
) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with connect_db(db_path) as connection:
        connection.executescript(SCHEMA)