import logging


APPLICATION_LOGGER_NAME = "intilaqai"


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
