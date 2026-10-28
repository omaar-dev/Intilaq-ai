
import logging
import sys

from backend.core.logging.context import set_service_context
from backend.core.logging.filters import ContextFilter
from backend.core.logging.formatter import IntilaqFormatter


def configure_logging(
    service_name: str,
    environment: str = "development",
    level: str = "INFO",
) -> None:
    log_level = getattr(logging, level.upper(), None)

    if not isinstance(log_level, int):
        raise ValueError(f"Invalid logging level: {level}")

    # Initialize application context
    set_service_context(
        service_name=service_name,
        environment=environment,
    )

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Remove existing root handlers to prevent duplicate logs
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
        handler.close()

    formatter = IntilaqFormatter()
    context_filter = ContextFilter()

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(context_filter)

    root_logger.addHandler(console_handler)
