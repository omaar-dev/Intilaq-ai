import logging
import os
import sys

from backend.core.logging.filters import ContextFilter
from backend.core.logging.formatter import IntilaqFormatter
from backend.core.logging.context import set_service_context


def configure_logging(
    service_name: str,
    environment: str = "development",
    level: str = "INFO",
) -> None:

    log_level = getattr(
        logging,
        level.upper(),
        logging.INFO,
    )

    # Global context

    set_service_context(
        service_name=service_name,
        environment=environment,
    )

    # Root logger

    root_logger = logging.getLogger()

    root_logger.setLevel(log_level)

    # Prevent duplicate handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
        handler.close()

    # Formatter

    formatter = IntilaqFormatter(
        datefmt="%Y-%m-%d %H:%M:%S,%f",
    )

    # Console handler

    console_handler = logging.StreamHandler(
        sys.stdout
    )

    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(
        ContextFilter()
    )

    root_logger.addHandler(
        console_handler
    )

    # File handler

    os.makedirs(
        "logs",
        exist_ok=True,
    )

    file_handler = logging.FileHandler(
        "logs/intilaqai.log",
        encoding="utf-8",
    )

    file_handler.setLevel(log_level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(
        ContextFilter()
    )

    root_logger.addHandler(
        file_handler
    )

    # Trace logger

    trace_logger = logging.getLogger(
        "intilaqai.trace"
    )

    trace_logger.setLevel(log_level)

    # IMPORTANT:
    # Do not add another handler here.
    #
    # It propagates to root logger.
    trace_logger.propagate = True