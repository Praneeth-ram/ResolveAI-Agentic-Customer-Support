
from contextlib import asynccontextmanager

from fastapi import FastAPI
from common.routing import LoggingRoute
from common.exceptions import register_exception_handlers
from common.logging import configure_logging, get_logger
from common.middleware import RequestLoggingMiddleware

from support.config import get_settings
from support.database import close_database
from support.routes.health import router as health_router


logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):

    settings = app.state.settings

    logger.info("ResolveAI application started")

    logger.info(
        "Environment: %s",
        settings.environment,
    )

    try:
        yield

    finally:

        close_database()

        logger.info(
            "ResolveAI application shutting down"
        )


def create_app() -> FastAPI:

    settings = get_settings()

    configure_logging(
    service_name=settings.app_name,
    log_level=settings.log_level,
    log_format=settings.log_format,
    )

    app = FastAPI(
        title=settings.app_name,
        description=(
            "Agentic Customer Support and "
            "Autonomous Ticket Resolution Platform"
        ),
        version=settings.app_version,
        debug=False,
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.router.route_class = LoggingRoute
    app.add_middleware(
        RequestLoggingMiddleware
    )

    register_exception_handlers(app)

    app.include_router(health_router)

    @app.get("/")
    def root():

        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "status": "running",
        }

    return app


app = create_app()
