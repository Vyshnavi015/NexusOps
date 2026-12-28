"""FastAPI application entry point for NexusOps."""

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.api.analytics import router as analytics_router
from app.api.assistant import router as assistant_router
from app.api.deployments import router as deployments_router
from app.api.health import router as health_router
from app.api.monitoring import router as monitoring_router
from app.api.services import router as services_router
from app.core.config import get_settings
from app.core.database import init_database
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.metrics import MetricsCollector, create_metrics_middleware

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize logging and SQLite storage during startup."""
    settings = get_settings()
    configure_logging(settings.log_level)
    init_database(settings.resolved_db_path)
    logger.info(
        "NexusOps backend started",
        extra={
            "app_version": settings.app_version,
            "environment": settings.app_env,
            "db_path": settings.sqlite_db_path,
        },
    )
    yield
    logger.info("NexusOps backend shutting down")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    application = FastAPI(
        title=f"{settings.app_name} API",
        description=(
            "Agentic AI-Native Internal Developer Platform backend. "
            "Phase 1 provides the Service Catalog and live GitHub REST API integration."
        ),
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    application.state.metrics = MetricsCollector()
    application.middleware("http")(create_metrics_middleware(application.state.metrics))
    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(monitoring_router)
    application.include_router(services_router, prefix=settings.api_prefix)
    application.include_router(analytics_router, prefix=settings.api_prefix)
    application.include_router(assistant_router, prefix=settings.api_prefix)
    application.include_router(deployments_router, prefix=settings.api_prefix)
    return application


app = create_app()
