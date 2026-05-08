from __future__ import annotations

import logging
import sys
from typing import Any

from pythonjsonlogger import jsonlogger

from src.api.middleware import get_request_id


class RequestContextFormatter(jsonlogger.JsonFormatter):
    """JSON formatter that injects the active request_id from contextvars.

    Ensures logs emitted *inside* a request (use cases, repositories, routers)
    are correlatable with the access log line, even when the caller didn't
    pass ``extra={"request_id": ...}`` explicitly.
    """

    def add_fields(
        self,
        log_record: dict[str, Any],
        record: logging.LogRecord,
        message_dict: dict[str, Any],
    ) -> None:
        super().add_fields(log_record, record, message_dict)
        if "request_id" not in log_record:
            rid = get_request_id()
            if rid:
                log_record["request_id"] = rid


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output."""
    handler = logging.StreamHandler(sys.stdout)
    formatter: logging.Formatter = RequestContextFormatter(  # type: ignore[no-untyped-call]
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        rename_fields={"asctime": "timestamp", "levelname": "level", "name": "logger"},
    )
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    for noisy in ("uvicorn.access",):
        logging.getLogger(noisy).setLevel(logging.WARNING)
