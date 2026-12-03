"""FastAPI application entry point."""

from pathlib import Path

from fastapi import FastAPI

from app.database import DEFAULT_DB_PATH
from app.routes.analytics import router as analytics_router


def create_app(
    db_path: Path = DEFAULT_DB_PATH,
) -> FastAPI:
    """Create an application with an injectable SQLite database path."""

    application = FastAPI(
        title="Deploy Job Tracker",
        description=(
            "Deployment failure analytics for completed build jobs."
        ),
        version="1.0.0",
    )

    application.state.db_path = db_path

    application.include_router(
        analytics_router,
        prefix="/api/v1",
    )

    return application


app = create_app()