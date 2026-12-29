
import json
import logging
import sys

from contextvars import ContextVar
from datetime import datetime, timezone
from http import HTTPStatus

from rich.console import Console
from rich.logging import RichHandler
from rich.text import Text


request_id_context: ContextVar[str] = ContextVar(
    "request_id",
    default="-",
)


class JSONFormatter(logging.Formatter):

    def __init__(self, service_name: str):
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:

        log_data = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=timezone.utc,
            ).isoformat(),
            "level": record.levelname,
            "service": self.service_name,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(
                record,
                "request_id",
                request_id_context.get(),
            ),
        }

        extra_fields = (
            "method",
            "path",
            "status_code",
            "duration_ms",
            "error_code",
            "exception_type",
        )

        for field in extra_fields:
            if hasattr(record, field):
                log_data[field] = getattr(record, field)

        return json.dumps(
            log_data,
            ensure_ascii=False,
            default=str,
        )


class ConsoleLogHandler(RichHandler):

    def render_message(
        self,
        record: logging.LogRecord,
        message: str,
    ) -> Text:

        if hasattr(record, "method"):

            status_code = getattr(
                record,
                "status_code",
                500,
            )

            if status_code >= 500:
                status_color = "red"

            elif status_code >= 400:
                status_color = "yellow"

            elif status_code >= 300:
                status_color = "cyan"

            else:
                status_color = "green"

            try:
                status_phrase = HTTPStatus(
                    status_code
                ).phrase

            except ValueError:
                status_phrase = ""

            output = Text()

            output.append(
                f"{record.method:<7}",
                style="bold cyan",
            )

            output.append(
                getattr(record, "path", "<unmatched>"),
                style="white",
            )

            output.append("  |  ", style="dim")

            output.append(
                f"{status_code} {status_phrase}",
                style=f"bold {status_color}",
            )

            output.append("  |  ", style="dim")

            duration = getattr(
                record,
                "duration_ms",
                0,
            )

            output.append(
                f"{duration:.2f} ms",
                style="bright_black",
            )

            request_id = getattr(
                record,
                "request_id",
                request_id_context.get(),
            )

            output.append(
                f"  |  req={request_id[:8]}",
                style="dim",
            )

            return output

        output = Text(message)

        error_code = getattr(
            record,
            "error_code",
            None,
        )

        if error_code:
            output.append(
                f"  |  {error_code}",
                style="yellow",
            )

        exception_type = getattr(
            record,
            "exception_type",
            None,
        )

        if exception_type:
            output.append(
                f"  |  {exception_type}",
                style="red",
            )

        request_id = getattr(
            record,
            "request_id",
            request_id_context.get(),
        )

        if request_id != "-":
            output.append(
                f"  |  req={request_id[:8]}",
                style="dim",
            )

        return output


def configure_logging(
    service_name: str,
    log_level: str = "INFO",
    log_format: str = "console",
) -> None:

    if log_format == "json":

        handler = logging.StreamHandler(
            sys.stdout
        )

        handler.setFormatter(
            JSONFormatter(service_name)
        )

    else:

        handler = ConsoleLogHandler(
            console=Console(file=sys.stdout),
            show_time=True,
            show_level=True,
            show_path=False,
            markup=False,
            rich_tracebacks=False,
            log_time_format="%H:%M:%S",
            omit_repeated_times=False,
        )

        handler.setFormatter(
            logging.Formatter("%(message)s")
        )

    root_logger = logging.getLogger()

    for existing_handler in root_logger.handlers[:]:
        root_logger.removeHandler(existing_handler)
        existing_handler.close()

    root_logger.addHandler(handler)
    root_logger.setLevel(log_level)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
