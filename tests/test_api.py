"""HTTP integration tests using isolated SQLite databases."""

import sqlite3
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.database import connect_db
from app.main import create_app
from app.routes import analytics as analytics_route
from app.services.analytics import resolve_window
from scripts.seed_database import DEFAULT_SEED_PATH, seed_database

ENDPOINT = "/api/v1/analytics/failures"

WEEK = {
    "start": "2026-11-20",
    "end": "2026-11-27",
}

WEEK_COUNTS = {
    "clone_failed": 7,
    "private_repo": 7,
    "output_missing": 6,
    "site_too_large": 5,
    "too_large": 5,
    "build_error": 4,
    "install_timeout": 4,
    "too_many_files": 4,
}

@pytest.fixture
def seeded_db(tmp_path):
    db = tmp_path / "jobs.db"
    seed_database(DEFAULT_SEED_PATH, db)
    return db

@pytest.fixture
def client(seeded_db):
    with TestClient(create_app(seeded_db)) as test_client:
        yield test_client

def test_historical_window(client):
    response = client.get(ENDPOINT, params=WEEK)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")

    data = response.json()

    assert data["window"] == {
        "start": "2026-11-20T00:00:00Z",
        "end": "2026-11-27T00:00:00Z",
    }

    assert data["total_jobs"] == 166
    assert data["successful_jobs"] == 124
    assert data["failed_jobs"] == 42
    assert data["failure_rate_percent"] == 25.30

    assert data["breakdown"] == {
        reason: {
            "count": count,
            "failure_rate_percent": round(count * 100 / 166, 2),
            "share_of_failures_percent": round(count * 100 / 42, 2),
        }
        for reason, count in WEEK_COUNTS.items()
    }

def test_full_dataset(client):
    response = client.get(
        ENDPOINT,
        params={
            "start": "2026-10-27",
            "end": "2026-11-27",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_jobs"] == 477
    assert data["successful_jobs"] == 400
    assert data["failed_jobs"] == 77
    assert data["failure_rate_percent"] == 16.14

    assert sum(
        item["count"]
        for item in data["breakdown"].values()
    ) == 77

def test_empty_window(client):
    response = client.get(
        ENDPOINT,
        params={
            "start": "2026-12-01",
            "end": "2026-12-02",
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "window": {
            "start": "2026-12-01T00:00:00Z",
            "end": "2026-12-02T00:00:00Z",
        },
        "total_jobs": 0,
        "successful_jobs": 0,
        "failed_jobs": 0,
        "failure_rate_percent": 0.0,
        "breakdown": {},
    }

@pytest.mark.parametrize(
    "params",
    [
        {"days": 7},
        {},
    ],
)
def test_rolling_and_default_window(
    client,
    monkeypatch,
    params,
):
    fixed_now = datetime(
        2026, 11, 27,
        tzinfo=timezone.utc,
    )

    def fixed_resolver(**kwargs):
        return resolve_window(
            **kwargs,
            now=fixed_now,
        )

    monkeypatch.setattr(
        analytics_route,
        "resolve_window",
        fixed_resolver,
    )

    response = client.get(
        ENDPOINT,
        params=params,
    )

    historical = client.get(
        ENDPOINT,
        params=WEEK,
    )

    assert response.status_code == historical.status_code == 200
    assert response.json() == historical.json()
    assert response.json()["failed_jobs"] == 42

@pytest.mark.parametrize(
    "params",
    [
        {"days": -7},
        {"days": 0},
        {"days": "abc"},
        {"start": "2026-11-20"},
        {"end": "2026-11-27"},
        {
            "start": "2026-11-27",
            "end": "2026-11-20",
        },
        {
            "start": "2026-11-20",
            "end": "2026-11-20",
        },
        {
            "start": "20-11-2026",
            "end": "2026-11-27",
        },
        {
            "start": "2026-02-30",
            "end": "2026-11-27",
        },
        {
            "start": "2026-11-20",
            "end": "2026-11-27",
            "days": 7,
        },
        {"days": 10**10},
    ],
)
def test_invalid_query(client, params):
    response = client.get(
        ENDPOINT,
        params=params,
    )

    assert response.status_code == 422
    assert response.json()["detail"]

def test_openapi_and_swagger(client):
    assert client.get("/docs").status_code == 200

    response = client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    operation = schema["paths"][ENDPOINT]["get"]

    assert {
        param["name"]
        for param in operation["parameters"]
    } == {
        "start",
        "end",
        "days",
    }

    assert {
        "200",
        "422",
        "500",
        "503",
    } <= operation["responses"].keys()

def test_missing_database(tmp_path):
    db = tmp_path / "missing.db"

    with TestClient(create_app(db)) as client:
        response = client.get(
            ENDPOINT,
            params=WEEK,
        )

    assert response.status_code == 503

    assert response.json() == {
        "detail": "Analytics database is unavailable"
    }

    assert not db.exists()

def test_missing_table(tmp_path):
    db = tmp_path / "empty.db"

    with connect_db(db) as connection:
        connection.execute(
            "CREATE TABLE unrelated (id INTEGER)"
        )

    with TestClient(create_app(db)) as client:
        response = client.get(
            ENDPOINT,
            params=WEEK,
        )

    assert response.status_code == 500

    assert response.json() == {
        "detail": "Internal database error"
    }

def test_corrupt_database(tmp_path):
    db = tmp_path / "corrupt.db"

    db.write_bytes(
        b"not a valid SQLite database" * 20
    )

    with TestClient(create_app(db)) as client:
        response = client.get(
            ENDPOINT,
            params=WEEK,
        )

    assert response.status_code == 500

    assert response.json() == {
        "detail": "Internal database error"
    }

def test_locked_database(seeded_db, client):
    connection = sqlite3.connect(seeded_db)

    try:
        connection.execute("BEGIN EXCLUSIVE")

        response = client.get(
            ENDPOINT,
            params=WEEK,
        )

        assert response.status_code == 503

        assert response.json() == {
            "detail": "Analytics database is unavailable"
        }

    finally:
        connection.rollback()
        connection.close()

    assert client.get(
        ENDPOINT,
        params=WEEK,
    ).status_code == 200

def test_get_does_not_modify_jobs(seeded_db, client):

    def snapshot():
        with connect_db(seeded_db) as connection:
            return [
                tuple(row)
                for row in connection.execute(
                    "SELECT * FROM build_jobs ORDER BY id"
                )
            ]

    before = snapshot()

    assert len(before) == 477

    assert client.get(
        ENDPOINT,
        params=WEEK,
    ).status_code == 200

    assert client.get(
        ENDPOINT,
        params=WEEK,
    ).status_code == 200

    assert snapshot() == before