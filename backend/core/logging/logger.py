import logging


APPLICATION_LOGGER_NAME = "intilaqai"
# TRACE_LOGGER_NAME = "intilaqai.trace"


def get_logger(
    name: str | None = None,
) -> logging.Logger:

    if name:
        return logging.getLogger(
            f"{APPLICATION_LOGGER_NAME}.{name}"
        )

    return logging.getLogger(
        APPLICATION_LOGGER_NAME
    )


# def get_trace_logger() -> logging.Logger:
#     return logging.getLogger(
#         TRACE_LOGGER_NAME
#     )