"""HTTP endpoints for deployment failure analytics."""

import logging
import sqlite3
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import ValidationError

from app.schemas import FailureAnalytics
from app.services.analytics import (
    get_failure_analytics,
    resolve_window,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
)


@router.get(
    "/failures",
    response_model=FailureAnalytics,
    summary="Get deployment failure analytics",
    description=(
        "Return deployment counts and failure rates by reason. "
        "Use explicit UTC dates (start inclusive, end exclusive), "
        "or a rolling window specified by days. Defaults to seven days."
    ),
    responses={
        422: {"description": "Invalid time-window parameters"},
        503: {"description": "Database unavailable"},
        500: {"description": "Internal database error"},
    },
)
def failure_analytics(
    request: Request,
    start: Annotated[
        str | None,
        Query(
            pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$",
            description="Inclusive UTC date (YYYY-MM-DD).",
        ),
    ] = None,
    end: Annotated[
        str | None,
        Query(
            pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$",
            description="Exclusive UTC date (YYYY-MM-DD).",
        ),
    ] = None,
    days: Annotated[
        int | None,
        Query(
            ge=1,
            description=(
                "Rolling window in days; defaults to 7 "
                "if dates are omitted."
            ),
        ),
    ] = None,
) -> FailureAnalytics:
    """Validate the request and delegate calculations to the service."""

    try:
        window = resolve_window(
            start=date.fromisoformat(start) if start is not None else None,
            end=date.fromisoformat(end) if end is not None else None,
            days=days,
        )

    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=exc.errors()[0]["msg"],
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    try:
        return get_failure_analytics(
            window,
            request.app.state.db_path,
        )

    except FileNotFoundError as exc:
        logger.exception("Analytics database is missing")

        raise HTTPException(
            status_code=503,
            detail="Analytics database is unavailable",
        ) from exc

    except sqlite3.Error as exc:
        logger.exception("Analytics database query failed")

        error_code = getattr(exc, "sqlite_errorcode", 0) & 0xFF

        if error_code in (
            sqlite3.SQLITE_BUSY,
            sqlite3.SQLITE_LOCKED,
            sqlite3.SQLITE_CANTOPEN,
        ):
            raise HTTPException(
                status_code=503,
                detail="Analytics database is unavailable",
            ) from exc

        raise HTTPException(
            status_code=500,
            detail="Internal database error",
        ) from exc