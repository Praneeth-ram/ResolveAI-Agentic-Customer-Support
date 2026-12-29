
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException


logger = logging.getLogger(__name__)


class AppError(Exception):

    status_code = 500
    error_code = "APPLICATION_ERROR"
    default_message = "An application error occurred"

    def __init__(
        self,
        message: str | None = None,
    ):
        self.message = message or self.default_message
        super().__init__(self.message)


class BadRequestError(AppError):

    status_code = 400
    error_code = "BAD_REQUEST"
    default_message = "Invalid request"


class UnauthorizedError(AppError):

    status_code = 401
    error_code = "UNAUTHORIZED"
    default_message = "Authentication required"


class ForbiddenError(AppError):

    status_code = 403
    error_code = "FORBIDDEN"
    default_message = "Access denied"


class NotFoundError(AppError):

    status_code = 404
    error_code = "RESOURCE_NOT_FOUND"
    default_message = "Resource not found"


class ConflictError(AppError):

    status_code = 409
    error_code = "RESOURCE_CONFLICT"
    default_message = "Resource conflict"


class ServiceUnavailableError(AppError):

    status_code = 503
    error_code = "SERVICE_UNAVAILABLE"
    default_message = "Service temporarily unavailable"


def error_response(
    request: Request,
    status_code: int,
    error_code: str,
    message: str,
    headers: dict | None = None,
) -> JSONResponse:

    request_id = getattr(
        request.state,
        "request_id",
        "-",
    )

    response_headers = dict(headers or {})

    response_headers["X-Request-ID"] = request_id

    return JSONResponse(
        status_code=status_code,
        headers=response_headers,
        content={
            "error": {
                "code": error_code,
                "message": message,
                "request_id": request_id,
            }
        },
    )


async def app_error_handler(
    request: Request,
    exc: AppError,
) -> JSONResponse:

    logger.log(
        logging.ERROR
        if exc.status_code >= 500
        else logging.WARNING,
        "Application error",
        extra={
            "error_code": exc.error_code,
            "status_code": exc.status_code,
        },
    )

    headers = (
        {"WWW-Authenticate": "Bearer"}
        if exc.status_code == 401
        else None
    )

    return error_response(
        request=request,
        status_code=exc.status_code,
        error_code=exc.error_code,
        message=exc.message,
        headers=headers,
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:

    return error_response(
        request=request,
        status_code=422,
        error_code="VALIDATION_ERROR",
        message="Request validation failed",
    )


async def http_error_handler(
    request: Request,
    exc: HTTPException,
) -> JSONResponse:

    messages = {
        400: "Invalid request",
        401: "Authentication required",
        403: "Access denied",
        404: "Resource not found",
        405: "Method not allowed",
        429: "Too many requests",
    }

    return error_response(
        request=request,
        status_code=exc.status_code,
        error_code=f"HTTP_{exc.status_code}",
        message=messages.get(
            exc.status_code,
            "Request could not be completed",
        ),
        headers=exc.headers,
    )


async def unexpected_error_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:

    logger.error(
        "Unexpected application error",
        extra={
            "error_code": "INTERNAL_SERVER_ERROR",
            "exception_type": type(exc).__name__,
            "request_id": getattr(
            request.state,
            "request_id",
            "-",
            ),
        },
    )

    return error_response(
        request=request,
        status_code=500,
        error_code="INTERNAL_SERVER_ERROR",
        message="An unexpected error occurred",
    )


def register_exception_handlers(
    app: FastAPI,
) -> None:

    app.add_exception_handler(
        AppError,
        app_error_handler,
    )

    app.add_exception_handler(
        RequestValidationError,
        validation_error_handler,
    )

    app.add_exception_handler(
        HTTPException,
        http_error_handler,
    )

    app.add_exception_handler(
        Exception,
        unexpected_error_handler,
    )
