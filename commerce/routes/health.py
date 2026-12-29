
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from common.routing import LoggingRoute
from common.logging import get_logger
from commerce.database import check_database


logger = get_logger(__name__)


router = APIRouter(
    prefix="/health",
    tags=["Health"],
    route_class=LoggingRoute,
)


@router.get("/live")
def liveness():

    return {"status": "alive"}


@router.get("/ready")
def readiness():

    try:

        check_database()

        return {
            "status": "ready",
            "database": "connected",
        }

    except SQLAlchemyError as exc:

        logger.warning(
            "Commerce database readiness check failed",
            extra={
                "exception_type": type(exc).__name__,
                "error_code": "DATABASE_UNAVAILABLE",
            },
        )

        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "not_ready",
                "database": "disconnected",
            },
        )
