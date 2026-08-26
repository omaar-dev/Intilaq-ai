# backend/core/middlewares/request_logging.py

import time
from uuid import uuid4

from starlette.types import (
    ASGIApp,
    Receive,
    Scope,
    Send,
)

from backend.core.logging.logger import get_logger
from backend.core.logging.context import (
    set_request_context,
    clear_request_context,
)


logger = get_logger("http")


class RequestLoggingMiddleware:

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ):
        if scope["type"] != "http":
            await self.app(
                scope,
                receive,
                send,
            )
            return

        request_id = self._get_request_id(scope)

        set_request_context(
            request_id=request_id
        )

        start_time = time.perf_counter()

        status_code = None

        async def send_wrapper(message):
            nonlocal status_code

            if message["type"] == "http.response.start":
                status_code = message[
                    "status"
                ]

            await send(message)

        logger.info(
            "HTTP request started | "
            "method=%s | "
            "path=%s",
            scope.get("method"),
            scope.get("path"),
        )

        try:
            await self.app(
                scope,
                receive,
                send_wrapper,
            )

            duration_ms = round(
                (
                    time.perf_counter()
                    - start_time
                ) * 1000,
                3,
            )

            logger.info(
                "HTTP request completed | "
                "method=%s | "
                "path=%s | "
                "status_code=%s | "
                "duration_ms=%s",
                scope.get("method"),
                scope.get("path"),
                status_code,
                duration_ms,
            )

        except Exception:

            duration_ms = round(
                (
                    time.perf_counter()
                    - start_time
                ) * 1000,
                3,
            )

            logger.exception(
                "HTTP request failed | "
                "method=%s | "
                "path=%s | "
                "duration_ms=%s",
                scope.get("method"),
                scope.get("path"),
                duration_ms,
            )

            raise

        finally:
            clear_request_context()

    @staticmethod
    def _get_request_id(
        scope: Scope,
    ) -> str:

        headers = dict(
            scope.get("headers", [])
        )

        request_id = headers.get(
            b"x-request-id"
        )

        if request_id:
            return request_id.decode()

        return str(uuid4())