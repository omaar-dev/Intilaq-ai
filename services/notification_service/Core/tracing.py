
import functools
import inspect
import time
from typing import Any, Callable, Optional

from Core.logging.logger import get_logger


trace_logger = get_logger("execution")


def trace_calls(
    name: Optional[str] = None,
    *,
    log_start: bool = True,
):
    """
    Instrument sync and async function execution.

    Logs:
        - execution started
        - execution completed
        - execution failed
    """

    def decorator(func: Callable[..., Any]):
        if getattr(func, "__trace_calls_wrapped__", False):
            return func

        operation_name = name or func.__qualname__

        def log_started(execution_type: str) -> None:
            if log_start:
                trace_logger.debug(
                    "execution.started",
                    extra={
                        "operation": operation_name,
                        "execution_type": execution_type,
                    },
                )

        def log_completed(
            execution_type: str,
            duration_ms: float,
        ) -> None:
            trace_logger.info(
                "execution.completed",
                extra={
                    "operation": operation_name,
                    "execution_type": execution_type,
                    "duration_ms": round(duration_ms, 3),
                },
            )

        def log_failed(
            execution_type: str,
            duration_ms: float,
        ) -> None:
            trace_logger.exception(
                "execution.failed",
                extra={
                    "operation": operation_name,
                    "execution_type": execution_type,
                    "duration_ms": round(duration_ms, 3),
                },
            )

        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                started_at = time.perf_counter_ns()
                log_started("async")

                try:
                    result = await func(*args, **kwargs)

                except Exception:
                    duration_ms = (
                        time.perf_counter_ns() - started_at
                    ) / 1_000_000

                    log_failed("async", duration_ms)
                    raise

                duration_ms = (
                    time.perf_counter_ns() - started_at
                ) / 1_000_000

                log_completed("async", duration_ms)
                return result

            wrapper = async_wrapper

        else:

            @functools.wraps(func)
            def sync_wrapper(*args, **kwargs):
                started_at = time.perf_counter_ns()
                log_started("sync")

                try:
                    result = func(*args, **kwargs)

                except Exception:
                    duration_ms = (
                        time.perf_counter_ns() - started_at
                    ) / 1_000_000

                    log_failed("sync", duration_ms)
                    raise

                duration_ms = (
                    time.perf_counter_ns() - started_at
                ) / 1_000_000

                log_completed("sync", duration_ms)
                return result

            wrapper = sync_wrapper

        wrapper.__trace_calls_wrapped__ = True
        return wrapper

    return decorator
