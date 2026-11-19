
import time

from contextvars import ContextVar, Token
from typing import NamedTuple, Optional
from uuid import uuid4

from opentelemetry import trace


# ==========================================
# Application Context
# ==========================================

service_name_var: ContextVar[str] = ContextVar(
    "service_name",
    default="-",
)

environment_var: ContextVar[str] = ContextVar(
    "environment",
    default="-",
)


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


# ==========================================
# Request Context
# ==========================================

request_id_var: ContextVar[Optional[str]] = ContextVar(
    "request_id",
    default=None,
)

logical_start_time_var: ContextVar[Optional[float]] = ContextVar(
    "logical_start_time",
    default=None,
)


class RequestContextTokens(NamedTuple):
    request_id: Token[Optional[str]]
    logical_start_time: Token[Optional[float]]


def set_request_context(
    request_id: Optional[str] = None,
) -> RequestContextTokens:

    resolved_request_id = request_id or str(uuid4())

    request_id_token = request_id_var.set(
        resolved_request_id
    )

    start_time_token = logical_start_time_var.set(
        time.perf_counter()
    )

    return RequestContextTokens(
        request_id=request_id_token,
        logical_start_time=start_time_token,
    )


def clear_request_context(
    tokens: RequestContextTokens,
) -> None:

    logical_start_time_var.reset(
        tokens.logical_start_time
    )

    request_id_var.reset(
        tokens.request_id
    )


def get_request_id() -> Optional[str]:
    return request_id_var.get()


def get_logical_time_ms() -> Optional[float]:

    start_time = logical_start_time_var.get()

    if start_time is None:
        return None

    return round(
        (time.perf_counter() - start_time) * 1000,
        3,
    )


# ==========================================
# Message Context
# ==========================================

correlation_id_var: ContextVar[Optional[str]] = ContextVar(
    "correlation_id",
    default=None,
)


class MessageContextTokens(NamedTuple):
    correlation_id: Token[Optional[str]]
    request_id: Token[Optional[str]]
    logical_start_time: Token[Optional[float]]


def set_message_context(
    correlation_id: Optional[str] = None,
    request_id: Optional[str] = None,
) -> MessageContextTokens:

    correlation_token = correlation_id_var.set(
        correlation_id
    )

    request_token = request_id_var.set(
        request_id
    )

    start_time_token = logical_start_time_var.set(
        None
    )

    return MessageContextTokens(
        correlation_id=correlation_token,
        request_id=request_token,
        logical_start_time=start_time_token,
    )


def clear_message_context(
    tokens: MessageContextTokens,
) -> None:

    logical_start_time_var.reset(
        tokens.logical_start_time
    )

    request_id_var.reset(
        tokens.request_id
    )

    correlation_id_var.reset(
        tokens.correlation_id
    )


def get_correlation_id() -> Optional[str]:
    return correlation_id_var.get()


# ==========================================
# OpenTelemetry Trace Context Access
# ==========================================

def get_trace_id() -> str:

    span = trace.get_current_span()
    span_context = span.get_span_context()

    if not span_context.is_valid:
        return "-"

    return format(
        span_context.trace_id,
        "032x",
    )


def get_span_id() -> str:

    span = trace.get_current_span()
    span_context = span.get_span_context()

    if not span_context.is_valid:
        return "-"

    return format(
        span_context.span_id,
        "016x",
    )
