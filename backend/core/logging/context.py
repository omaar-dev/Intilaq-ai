# backend/core/logging/context.py

import time

from contextvars import ContextVar
from typing import Optional

from opentelemetry import trace


# Application Context

service_name_var: ContextVar[str] = ContextVar(
    "service_name",
    default="-",
)

environment_var: ContextVar[str] = ContextVar(
    "environment",
    default="-",
)


# Request Context

request_id_var: ContextVar[Optional[str]] = ContextVar(
    "request_id",
    default=None,
)

logical_start_time_var: ContextVar[Optional[float]] = ContextVar(
    "logical_start_time",
    default=None,
)


# Service Context

def set_service_context(
    service_name: str,
    environment: str,
) -> None:

    service_name_var.set(service_name)
    environment_var.set(environment)


def get_service_name() -> str:
    return service_name_var.get()


def get_environment() -> str:
    return environment_var.get()


# Request Context

def set_request_context(
    request_id: Optional[str] = None,
) -> str:

    if not request_id:
        import uuid

        request_id = str(uuid.uuid4())

    request_id_var.set(request_id)

    logical_start_time_var.set(
        time.perf_counter()
    )

    return request_id


def clear_request_context() -> None:

    request_id_var.set(None)

    logical_start_time_var.set(None)


def get_request_id() -> Optional[str]:
    return request_id_var.get()


def get_logical_time_ms() -> Optional[float]:

    start = logical_start_time_var.get()

    if start is None:
        return None

    return round(
        (
            time.perf_counter() - start
        ) * 1000,
        3,
    )


# OpenTelemetry Trace Context

def get_trace_id() -> str:

    span = trace.get_current_span()

    if span is None:
        return "-"

    span_context = span.get_span_context()

    if not span_context.is_valid:
        return "-"

    return format(
        span_context.trace_id,
        "032x",
    )


def get_span_id() -> str:

    span = trace.get_current_span()

    if span is None:
        return "-"

    span_context = span.get_span_context()

    if not span_context.is_valid:
        return "-"

    return format(
        span_context.span_id,
        "016x",
    )