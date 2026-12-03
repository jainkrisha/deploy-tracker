# Deploy Job Tracker

A lightweight REST API for analyzing deployment failures over configurable time windows.

Developed as part of the Software Engineer Intern technical assignment for Digital Vault Technologies.

## Overview

The service imports completed build-job records from the supplied JSON dataset into SQLite and exposes an API for analyzing deployment outcomes.

It answers the following questions:

- How many deployments occurred within a given time window?
- How many deployments succeeded or failed?
- What was the overall failure rate?
- Which failure reasons occurred, and how frequently?
- What percentage of all deployments and failed deployments does each reason represent?

The service is intentionally small and focuses on correctness, reproducibility, data integrity, and maintainability.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.11+ | Application development |
| FastAPI | REST API and request validation |
| Pydantic | Response models and validation |
| SQLite | Persistent storage and SQL aggregation |
| Uvicorn | ASGI application server |
| Pytest | Automated testing |
| HTTPX | HTTP integration testing |

SQLite was selected because the application has a small, structured dataset and a read-oriented analytical workload. It provides persistence, transactions, indexing, and aggregation without requiring a separate database server.

## Architecture

```mermaid
flowchart TD
    A[Seed JSON Dataset] --> B[Validation and Ingestion]
    B --> C[(SQLite Database)]

    D[HTTP Client / Swagger UI] --> E[FastAPI Router]
    E --> F[Analytics Service]
    F --> C
    C --> F
    F --> G[Pydantic Response Model]
    G --> H[JSON Response]
```

The application separates HTTP request handling, business logic, validation, and database access.

- The ingestion script validates and normalizes the source data.
- SQLite stores completed deployment records.
- The analytics service handles time windows, SQL aggregation, and failure-rate calculations.
- The API router handles HTTP parameters and translates known errors into appropriate HTTP responses.

## Project Structure

```text
deploy-tracker/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── database.py
│   ├── schemas.py
│   ├── routes/
│   │   ├── __init__.py
│   │   └── analytics.py
│   └── services/
│       ├── __init__.py
│       └── analytics.py
├── data/
│   └── build_jobs_seed.json
├── scripts/
│   ├── __init__.py
│   └── seed_database.py
├── tests/
│   ├── test_ingestion.py
│   ├── test_analytics.py
│   └── test_api.py
├── .gitignore
├── requirements.txt
├── README.md
└── DESIGN.md
```

The SQLite database is generated during ingestion and is excluded from version control.

## Getting Started

### Prerequisites

- Python 3.11 or later
- Git

No external database server, Docker installation, API keys, or environment variables are required.

### 1. Clone the Repository

```bash
git clone https://github.com/jainkrisha/deploy-tracker.git
cd deploy-tracker
```

### 2. Create a Virtual Environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

On Windows, if PowerShell prevents activation, the virtual environment's Python executable can be used directly:

```powershell
.\.venv\Scripts\python.exe
```

### 3. Install Dependencies

```bash
python -m pip install -r requirements.txt
python -m pip check
```

### 4. Initialize and Seed the Database

```bash
python -m scripts.seed_database
```

Expected output on the first import:

```text
Database: .../data/build_jobs.db
Events read: 477
Inserted: 477
Already present: 0
Total stored: 477
```

The ingestion operation is idempotent. Running the same command again produces:

```text
Events read: 477
Inserted: 0
Already present: 477
Total stored: 477
```

Identical existing records are skipped. Conflicting records with the same job ID cause the import transaction to fail rather than silently overwrite historical data.

### 5. Start the API Server

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The API is available at:

http://127.0.0.1:8000

Interactive documentation:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- OpenAPI specification: http://127.0.0.1:8000/openapi.json

The database must be seeded before normal analytics requests can be served.

## API Reference

### Get Deployment Failure Analytics

```http
GET /api/v1/analytics/failures
```

Returns deployment counts, overall failure rate, and a breakdown of failures grouped by reason code.

### Query Parameters

| Parameter | Type | Required | Description |
|---|---|---|---|
| `start` | String (YYYY-MM-DD) | Conditional | Inclusive UTC start date |
| `end` | String (YYYY-MM-DD) | Conditional | Exclusive UTC end date |
| `days` | Positive integer | No | Rolling window in 24-hour days |

Supported time-window modes:

1. Explicit date range using both `start` and `end`.
2. Relative time window using `days`.
3. Default rolling seven-day window when no parameters are supplied.

Explicit dates and `days` cannot be combined.

All time windows use an inclusive start and exclusive end.

### Example 1: Historical Time Window

```bash
curl "http://127.0.0.1:8000/api/v1/analytics/failures?start=2026-11-20&end=2026-11-27"
```

On Windows PowerShell, use `curl.exe` instead of `curl` if necessary.

This request includes all deployments created from 20 November through 26 November 2026 (UTC).

Response: `200 OK`

```json
{
  "window": {
    "start": "2026-11-20T00:00:00Z",
    "end": "2026-11-27T00:00:00Z"
  },
  "total_jobs": 166,
  "successful_jobs": 124,
  "failed_jobs": 42,
  "failure_rate_percent": 25.3,
  "breakdown": {
    "clone_failed": {
      "count": 7,
      "failure_rate_percent": 4.22,
      "share_of_failures_percent": 16.67
    },
    "private_repo": {
      "count": 7,
      "failure_rate_percent": 4.22,
      "share_of_failures_percent": 16.67
    },
    "output_missing": {
      "count": 6,
      "failure_rate_percent": 3.61,
      "share_of_failures_percent": 14.29
    },
    "site_too_large": {
      "count": 5,
      "failure_rate_percent": 3.01,
      "share_of_failures_percent": 11.9
    },
    "too_large": {
      "count": 5,
      "failure_rate_percent": 3.01,
      "share_of_failures_percent": 11.9
    },
    "build_error": {
      "count": 4,
      "failure_rate_percent": 2.41,
      "share_of_failures_percent": 9.52
    },
    "install_timeout": {
      "count": 4,
      "failure_rate_percent": 2.41,
      "share_of_failures_percent": 9.52
    },
    "too_many_files": {
      "count": 4,
      "failure_rate_percent": 2.41,
      "share_of_failures_percent": 9.52
    }
  }
}
```

### Example 2: Rolling Time Window

```bash
curl "http://127.0.0.1:8000/api/v1/analytics/failures?days=7"
```

The rolling window is calculated relative to the current UTC time.

Since the supplied dataset is historical, this query may return fewer records or no records as time passes. Explicit date ranges are recommended for reproducible demonstrations.

### Example 3: Full Dataset

```bash
curl "http://127.0.0.1:8000/api/v1/analytics/failures?start=2026-10-27&end=2026-11-27"
```

Expected summary:

| Metric | Value |
|---|---:|
| Total jobs | 477 |
| Successful jobs | 400 |
| Failed jobs | 77 |
| Failure rate | 16.14% |

### Example 4: Empty Time Window

```bash
curl "http://127.0.0.1:8000/api/v1/analytics/failures?start=2026-12-01&end=2026-12-02"
```

Response: `200 OK`

```json
{
  "window": {
    "start": "2026-12-01T00:00:00Z",
    "end": "2026-12-02T00:00:00Z"
  },
  "total_jobs": 0,
  "successful_jobs": 0,
  "failed_jobs": 0,
  "failure_rate_percent": 0.0,
  "breakdown": {}
}
```

## Failure Rate Definitions

The assignment does not prescribe a specific denominator for the failure-rate breakdown. The API therefore returns both useful interpretations.

| Metric | Calculation |
|---|---|
| Overall failure rate | Failed jobs / Total jobs × 100 |
| Failure rate by reason | Jobs failed for that reason / Total jobs × 100 |
| Share of failures | Jobs failed for that reason / Total failed jobs × 100 |

Percentages are rounded independently to two decimal places. Integer counts remain the authoritative values.

When a denominator is zero, the API returns `0.0` as a documented convention. The accompanying job counts distinguish an empty window from one containing successful deployments.

## Error Handling

| Status Code | Description |
|---|---|
| 200 | Successful analytics request, including empty windows |
| 422 | Invalid or conflicting time-window parameters |
| 503 | Database missing or temporarily unavailable |
| 500 | Unexpected internal database error |

Example invalid request:

```bash
curl "http://127.0.0.1:8000/api/v1/analytics/failures?start=2026-11-20"
```

Response: `422 Unprocessable Entity`

```json
{
  "detail": "start and end must be provided together"
}
```

Database exceptions are logged server-side. Internal SQL and filesystem details are not returned to clients.

## Database Design

The application uses a single `build_jobs` table.

| Column | Type | Constraint |
|---|---|---|
| id | TEXT | Primary key, not null |
| account_id | TEXT | Not null |
| source | TEXT | git or zip |
| status | TEXT | live or failed |
| reason_code | TEXT | Null for live jobs; recognized code for failed jobs |
| created_at | TEXT | Not null |

An index on `created_at` supports time-window queries.

All timestamps are normalized to fixed-width UTC ISO 8601 text before storage.

The analytics service uses a single parameterized SQL aggregation query:

```sql
SELECT status, reason_code, COUNT(*) AS job_count
FROM build_jobs
WHERE created_at >= ? AND created_at < ?
GROUP BY status, reason_code
ORDER BY job_count DESC, reason_code ASC;
```

Performing aggregation in SQLite avoids transferring every matching deployment record into Python.

A single aggregation statement also ensures that the totals and breakdown are derived from the same statement-level view of the database.

## Dataset Summary

The supplied dataset contains 477 unique completed deployment records across 25 customer accounts.

| Metric | Value |
|---|---:|
| Total deployments | 477 |
| Successful deployments | 400 |
| Failed deployments | 77 |
| Customer accounts | 25 |
| Overall failure rate | 16.14% |
| Distinct failure reasons | 8 |

Dataset period: 27 October to 26 November 2026 (UTC).

The original seed dataset is preserved without modification.

## Testing

Run the complete automated test suite:

```bash
python -m pytest -q
```

Run individual test modules:

```bash
python -m pytest tests/test_ingestion.py -v
python -m pytest tests/test_analytics.py -v
python -m pytest tests/test_api.py -v
```

Test suite:

| Test Module | Cases |
|---|---:|
| Ingestion and database tests | 17 |
| Analytics tests | 18 |
| HTTP integration tests | 22 |
| Total | 57 |

All 57 tests passed in the local Windows development environment using Python 3.11.9.

The tests cover input validation, duplicate handling, transaction rollback, UTC normalization, time-window boundaries, failure calculations, HTTP request validation, missing and corrupted databases, database locking, and recovery.

Tests use isolated temporary SQLite databases and do not modify the main application database.

The database-locking test intentionally waits for the configured SQLite connection timeout, so the test suite may take several seconds to complete.

A non-blocking AnyIO deprecation warning from Starlette's TestClient was observed in the local environment. All tests passed despite the warning.

## Assumptions and Design Decisions

- The supplied JSON dataset is the source of truth. It contains 477 records rather than the 416 stated in the seed-data section of the brief.
- Each unique job ID represents one completed deployment attempt.
- Only `live` and `failed` outcomes and the documented failure reasons are supported.
- Deployment sources are limited to the observed values `git` and `zip`.
- Successful deployments may have a missing or null failure reason.
- Completed deployment records are treated as immutable.
- Invalid events, duplicate IDs within the source file, unexpected fields, and conflicting existing records cause ingestion to fail rather than silently discard or overwrite data.
- Analytics are based on `created_at`, since no completion or failure timestamp is supplied.
- Explicit date ranges are interpreted in UTC with an inclusive start and exclusive end.
- Relative windows use the current UTC clock rather than the latest timestamp in the dataset.
- Failure reasons with zero occurrences are omitted from the breakdown.
- The database is explicitly initialized through the seed script rather than automatically populated during API startup.

## Scope and Limitations

The application is intended as a small, locally runnable analytics service.

Authentication, authorization, frontend interfaces, live event ingestion, automated retention, and production-scale infrastructure are deliberately outside the current implementation.

The service uses synchronous SQLite operations and a new database connection for each analytics operation. Production throughput and concurrent workloads have not been benchmarked.

Storage retention and account-level anomaly detection are discussed as proposed production strategies in [DESIGN.md](DESIGN.md), rather than implemented as additional features.

## System Design

See [DESIGN.md](DESIGN.md) for the discussion of storage at scale and account-level abuse/anomaly detection.