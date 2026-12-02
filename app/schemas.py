# """Seed-event validation and UTC timestamp normalization."""

# from datetime import datetime, timezone
# from typing import NamedTuple


# REASON_CODES = (
#     "install_timeout",
#     "output_missing",
#     "too_large",
#     "clone_failed",
#     "private_repo",
#     "too_many_files",
#     "build_error",
#     "site_too_large",
# )

# REQUIRED_FIELDS = {
#     "id",
#     "account_id",
#     "source",
#     "status",
#     "created_at",
# }

# ALLOWED_FIELDS = REQUIRED_FIELDS | {"reason_code"}


# class BuildJob(NamedTuple):
#     id: str
#     account_id: str
#     source: str
#     status: str
#     reason_code: str | None
#     created_at: str


# def utc_timestamp(value: datetime) -> str:
#     """Return fixed-width UTC text, suitable for SQLite range comparisons."""

#     if value.utcoffset() is None:
#         raise ValueError("timestamp must include a timezone")

#     return value.astimezone(timezone.utc).isoformat(
#         timespec="microseconds"
#     ).replace("+00:00", "Z")


# def validate_job(event: object) -> BuildJob:

#     if not isinstance(event, dict):
#         raise ValueError("each event must be a JSON object")

#     missing = REQUIRED_FIELDS - event.keys()

#     if missing:
#         raise ValueError(
#             f"missing fields: {', '.join(sorted(missing))}"
#         )

#     unknown = event.keys() - ALLOWED_FIELDS

#     if unknown:
#         raise ValueError(
#             f"unexpected fields: {', '.join(sorted(unknown))}"
#         )

#     for field in ("id", "account_id"):
#         value = event[field]

#         if (
#             not isinstance(value, str)
#             or not value
#             or value != value.strip()
#         ):
#             raise ValueError(
#                 f"{field} must be a non-empty, trimmed string"
#             )

#     source = event["source"]
#     status = event["status"]
#     reason = event.get("reason_code")

#     if source not in ("git", "zip"):
#         raise ValueError("source must be git or zip")

#     if status not in ("live", "failed"):
#         raise ValueError("status must be live or failed")

#     if status == "live" and reason is not None:
#         raise ValueError(
#             "live jobs must not have a failure reason"
#         )

#     if status == "failed" and reason not in REASON_CODES:
#         raise ValueError(
#             "failed jobs must have a recognized reason_code"
#         )

#     raw_timestamp = event["created_at"]

#     if not isinstance(raw_timestamp, str):
#         raise ValueError(
#             "created_at must be an ISO 8601 timestamp string"
#         )

#     try:
#         created_at = utc_timestamp(
#             datetime.fromisoformat(raw_timestamp)
#         )
#     except (ValueError, OverflowError) as exc:
#         raise ValueError(
#             "created_at must be a valid timezone-aware timestamp"
#         ) from exc

#     return BuildJob(
#         event["id"],
#         event["account_id"],
#         source,
#         status,
#         reason,
#         created_at,
#     )




"""Seed-event validation and analytics response models."""

from datetime import datetime, timezone
from typing import NamedTuple

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator


REASON_CODES = (
    "install_timeout",
    "output_missing",
    "too_large",
    "clone_failed",
    "private_repo",
    "too_many_files",
    "build_error",
    "site_too_large",
)

REQUIRED_FIELDS = {
    "id",
    "account_id",
    "source",
    "status",
    "created_at",
}

ALLOWED_FIELDS = REQUIRED_FIELDS | {"reason_code"}


class BuildJob(NamedTuple):
    id: str
    account_id: str
    source: str
    status: str
    reason_code: str | None
    created_at: str


def utc_timestamp(value: datetime) -> str:
    """Return fixed-width UTC text, suitable for SQLite range comparisons."""
    if value.utcoffset() is None:
        raise ValueError("timestamp must include a timezone")

    return value.astimezone(timezone.utc).isoformat(
        timespec="microseconds"
    ).replace("+00:00", "Z")


def validate_job(event: object) -> BuildJob:
    if not isinstance(event, dict):
        raise ValueError("each event must be a JSON object")

    missing = REQUIRED_FIELDS - event.keys()
    if missing:
        raise ValueError(
            f"missing fields: {', '.join(sorted(missing))}"
        )

    unknown = event.keys() - ALLOWED_FIELDS
    if unknown:
        raise ValueError(
            f"unexpected fields: {', '.join(sorted(unknown))}"
        )

    for field in ("id", "account_id"):
        value = event[field]
        if (
            not isinstance(value, str)
            or not value
            or value != value.strip()
        ):
            raise ValueError(
                f"{field} must be a non-empty, trimmed string"
            )

    source = event["source"]
    status = event["status"]
    reason = event.get("reason_code")

    if source not in ("git", "zip"):
        raise ValueError("source must be git or zip")

    if status not in ("live", "failed"):
        raise ValueError("status must be live or failed")

    if status == "live" and reason is not None:
        raise ValueError("live jobs must not have a failure reason")

    if status == "failed" and reason not in REASON_CODES:
        raise ValueError("failed jobs must have a recognized reason_code")

    raw_timestamp = event["created_at"]
    if not isinstance(raw_timestamp, str):
        raise ValueError("created_at must be an ISO 8601 timestamp string")

    try:
        created_at = utc_timestamp(datetime.fromisoformat(raw_timestamp))
    except (ValueError, OverflowError) as exc:
        raise ValueError(
            "created_at must be a valid timezone-aware timestamp"
        ) from exc

    return BuildJob(
        event["id"],
        event["account_id"],
        source,
        status,
        reason,
        created_at,
    )


class TimeWindow(BaseModel):
    """An inclusive start and exclusive end, both in UTC."""

    start: AwareDatetime
    end: AwareDatetime

    @field_validator("start", "end")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_order(self) -> "TimeWindow":
        if self.start >= self.end:
            raise ValueError("start must be earlier than end")
        return self


class FailureReasonStats(BaseModel):
    count: int = Field(ge=1)
    failure_rate_percent: float = Field(ge=0, le=100)
    share_of_failures_percent: float = Field(ge=0, le=100)


class FailureAnalytics(BaseModel):
    window: TimeWindow
    total_jobs: int = Field(ge=0)
    successful_jobs: int = Field(ge=0)
    failed_jobs: int = Field(ge=0)
    failure_rate_percent: float = Field(ge=0, le=100)
    breakdown: dict[str, FailureReasonStats]