
import functools
import inspect
import pprint
import time

from backend.core.logging.logger import get_trace_logger


trace_logger = get_trace_logger()


def _safe_repr(
    obj,
    max_len: int = 1000,
):
    try:
        value = pprint.pformat(obj)

    except Exception:
        try:
            value = repr(obj)

        except Exception:
            value = "<unrepresentable>"

    if len(value) > max_len:
        return (
            value[:max_len]
            + "...(truncated)"
        )

    return value


def trace_calls(name=None):

    def decorator(func):

        func_name = (
            name
            or func.__qualname__
        )

        # ASYNC

        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(
                *args,
                **kwargs,
            ):

                start = time.perf_counter()

                # Arguments

                try:
                    bound = (
                        inspect.signature(func)
                        .bind_partial(
                            *args,
                            **kwargs,
                        )
                    )

                    bound.apply_defaults()

                    bound_arguments = dict(
                        bound.arguments
                    )

                except Exception as e:

                    bound_arguments = {
                        "__bind_error": repr(e),
                        "args": _safe_repr(
                            args,
                            400,
                        ),
                        "kwargs": _safe_repr(
                            kwargs,
                            400,
                        ),
                    }

                trace_logger.info(
                    "[TRACE] Calling async %s()",
                    func_name,
                )

                trace_logger.info(
                    "[TRACE] Arguments: %s",
                    _safe_repr(
                        bound_arguments,
                        800,
                    ),
                )

                # Execute

                try:

                    result = await func(
                        *args,
                        **kwargs,
                    )

                    duration = (
                        time.perf_counter()
                        - start
                    )

                    trace_logger.info(
                        "[TRACE] %s() executed "
                        "in %.4f sec",
                        func_name,
                        duration,
                    )

                    trace_logger.info(
                        "[TRACE] Returned: %s",
                        _safe_repr(
                            result,
                            800,
                        ),
                    )

                    return result

                except Exception as e:

                    trace_logger.exception(
                        "[TRACE] %s() raised %s",
                        func_name,
                        repr(e),
                    )

                    raise

            return async_wrapper

        # SYNC

        @functools.wraps(func)
        def sync_wrapper(
            *args,
            **kwargs,
        ):

            start = time.perf_counter()

            # Arguments

            try:
                bound = (
                    inspect.signature(func)
                    .bind_partial(
                        *args,
                        **kwargs,
                    )
                )

                bound.apply_defaults()

                bound_arguments = dict(
                    bound.arguments
                )

            except Exception as e:

                bound_arguments = {
                    "__bind_error": repr(e),
                    "args": _safe_repr(
                        args,
                        400,
                    ),
                    "kwargs": _safe_repr(
                        kwargs,
                        400,
                    ),
                }

            trace_logger.info(
                "[TRACE] Calling sync %s()",
                func_name,
            )

            trace_logger.info(
                "[TRACE] Arguments: %s",
                _safe_repr(
                    bound_arguments,
                    800,
                ),
            )

            # ----------------------------------
            # Execute
            # ----------------------------------

            try:

                result = func(
                    *args,
                    **kwargs,
                )

                duration = (
                    time.perf_counter()
                    - start
                )

                trace_logger.info(
                    "[TRACE] %s() executed "
                    "in %.4f sec",
                    func_name,
                    duration,
                )

                trace_logger.info(
                    "[TRACE] Returned: %s",
                    _safe_repr(
                        result,
                        800,
                    ),
                )

                return result

            except Exception as e:

                trace_logger.exception(
                    "[TRACE] %s() raised %s",
                    func_name,
                    repr(e),
                )

                raise

        return sync_wrapper

    return decorator