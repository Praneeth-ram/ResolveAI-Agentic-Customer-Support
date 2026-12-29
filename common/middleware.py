
import logging

from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders

from common.logging import request_id_context


logger = logging.getLogger(__name__)


class RequestLoggingMiddleware:

    def __init__(self, app):
        self.app = app

    async def __call__(
        self,
        scope,
        receive,
        send,
    ):

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid4())

        token = request_id_context.set(request_id)

        state = scope.setdefault("state", {})
        state["request_id"] = request_id

        start_time = perf_counter()

        method = scope.get("method", "UNKNOWN")
        status_code = 500

        async def send_wrapper(message):

            nonlocal status_code

            if message["type"] == "http.response.start":

                status_code = message["status"]

                headers = MutableHeaders(
                    scope=message
                )

                headers["X-Request-ID"] = request_id

            await send(message)

        try:

            await self.app(
                scope,
                receive,
                send_wrapper,
            )

        finally:

            try:

                duration_ms = round(
                    (perf_counter() - start_time) * 1000,
                    2,
                )

                route = scope.get("route")

                path = state.get(
                    "route_template"
                ) or getattr(
                    route,
                    "path",
                    "<unmatched>",
                )

                if status_code >= 500:
                    level = logging.ERROR

                elif status_code >= 400:
                    level = logging.WARNING

                else:
                    level = logging.INFO

                logger.log(
                    level,
                    "HTTP request completed",
                    extra={
                        "request_id": request_id,
                        "method": method,
                        "path": path,
                        "status_code": status_code,
                        "duration_ms": duration_ms,
                    },
                )

            finally:

                request_id_context.reset(token)
