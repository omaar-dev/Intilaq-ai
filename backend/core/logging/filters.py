import logging

from backend.core.logging.context import (
    get_environment,
    get_logical_time_ms,
    get_request_id,
    get_correlation_id,
    get_service_name,
    get_span_id,
    get_trace_id,
)


class ContextFilter(logging.Filter):

    def filter(
        self,
        record: logging.LogRecord,
    ) -> bool:

        record.service_name = get_service_name()

        record.environment = get_environment()

        record.request_id = (
            get_request_id() or "-"
        )
        record.correlation_id = get_correlation_id() or "-"

        record.trace_id = get_trace_id()

        record.span_id = get_span_id()

        logical_time = get_logical_time_ms()

        record.logical_time_ms = (
            f"{logical_time:.3f}"
            if logical_time is not None
            else "-"
        )

        return True