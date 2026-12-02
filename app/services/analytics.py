"""Time-window resolution and deployment failure analytics."""

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from app.database import DEFAULT_DB_PATH, connect_db
from app.schemas import (
    FailureAnalytics,
    FailureReasonStats,
    TimeWindow,
    utc_timestamp,
)


DEFAULT_WINDOW_DAYS = 7

AGGREGATE_JOBS = """
SELECT status, reason_code, COUNT(*) AS job_count
FROM build_jobs
WHERE created_at >= ? AND created_at < ?
GROUP BY status, reason_code
ORDER BY job_count DESC, reason_code ASC
"""


def resolve_window(
    *,
    start: date | None = None,
    end: date | None = None,
    days: int | None = None,
    now: datetime | None = None,
) -> TimeWindow:
    """Resolve explicit UTC dates or a rolling window of 24-hour days."""
    if start is not None or end is not None:
        if days is not None:
            raise ValueError("provide either start/end or days, not both")
        if start is None or end is None:
            raise ValueError("start and end must be provided together")

        return TimeWindow(
            start=datetime.combine(start, time.min, tzinfo=timezone.utc),
            end=datetime.combine(end, time.min, tzinfo=timezone.utc),
        )

    days = DEFAULT_WINDOW_DAYS if days is None else days
    if type(days) is not int or days < 1:
        raise ValueError("days must be a positive integer")

    current = datetime.now(timezone.utc) if now is None else now
    if current.utcoffset() is None:
        raise ValueError("now must include a timezone")

    try:
        window_end = current.astimezone(timezone.utc)
        window_start = window_end - timedelta(days=days)
    except OverflowError as exc:
        raise ValueError("days is outside the supported date range") from exc

    return TimeWindow(start=window_start, end=window_end)


def percentage(numerator: int, denominator: int) -> float:
    """Calculate a percentage rounded to two decimal places."""
    if denominator == 0:
        return 0.0
    return round(numerator * 100 / denominator, 2)


def get_failure_analytics(
    window: TimeWindow,
    db_path: Path = DEFAULT_DB_PATH,
) -> FailureAnalytics:
    """Aggregate completed jobs within a half-open UTC interval."""
    if not db_path.is_file():
        raise FileNotFoundError(f"database not found: {db_path}")

    with connect_db(db_path) as connection:
        rows = connection.execute(
            AGGREGATE_JOBS,
            (utc_timestamp(window.start), utc_timestamp(window.end)),
        ).fetchall()

    successful_jobs = 0
    reason_counts: dict[str, int] = {}

    for row in rows:
        if row["status"] == "live":
            successful_jobs += row["job_count"]
        else:
            reason_counts[row["reason_code"]] = row["job_count"]

    failed_jobs = sum(reason_counts.values())
    total_jobs = successful_jobs + failed_jobs

    breakdown = {
        reason: FailureReasonStats(
            count=count,
            failure_rate_percent=percentage(count, total_jobs),
            share_of_failures_percent=percentage(count, failed_jobs),
        )
        for reason, count in reason_counts.items()
    }

    return FailureAnalytics(
        window=window,
        total_jobs=total_jobs,
        successful_jobs=successful_jobs,
        failed_jobs=failed_jobs,
        failure_rate_percent=percentage(failed_jobs, total_jobs),
        breakdown=breakdown,
    )