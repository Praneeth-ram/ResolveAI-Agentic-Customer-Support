
from contextlib import asynccontextmanager
from commerce.routes.customers import router as customer_router
from fastapi import FastAPI
from common.routing import LoggingRoute
from common.exceptions import register_exception_handlers
from common.logging import configure_logging, get_logger
from common.middleware import RequestLoggingMiddleware
from commerce.routes.products import router as product_router
from commerce.config import get_settings
from commerce.database import close_database
from commerce.routes.health import router as health_router
from commerce.routes.inventory import router as inventory_router
from commerce.routes.orders import router as order_router
from commerce.routes.payments import router as payments_router
from commerce.routes.shipments import router as shipments_router
from commerce.routes.returns import router as returns_router
from commerce.routes.refunds import router as refunds_router
from commerce.routes.auth import router as auth_router
from commerce.security import get_security_settings
from commerce.routes.business import router as business_router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):

    settings = app.state.settings

    logger.info("NovaCart application started")

    logger.info(
        "Environment: %s",
        settings.environment,
    )

    try:
        yield

    finally:

        close_database()

        logger.info(
            "NovaCart application shutting down"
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
            "Simulated E-commerce Business Backend "
            "for ResolveAI"
        ),
        version=settings.app_version,
        debug=False,
        lifespan=lifespan,
    )
    app.router.route_class = LoggingRoute
    app.state.settings = settings

    app.add_middleware(
        RequestLoggingMiddleware
    )

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(customer_router)
    app.include_router(product_router)
    app.include_router(inventory_router)
    app.include_router(order_router)
    app.include_router(payments_router)
    app.include_router(shipments_router)
    app.include_router(returns_router)
    app.include_router(refunds_router)
    app.include_router(auth_router)
    app.include_router(business_router)

    @app.get("/")
    def root():

        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "status": "running",
        }

    return app


app = create_app()
get_security_settings()