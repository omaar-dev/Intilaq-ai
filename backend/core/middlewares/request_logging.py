
import re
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

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


class RequestLoggingMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = self._get_request_id(scope)
        context_tokens = set_request_context(
            request_id=request_id
        )

        start_time = time.perf_counter()
        status_code: int | None = None

        async def send_wrapper(message) -> None:
            nonlocal status_code

            if message["type"] == "http.response.start":
                status_code = message["status"]

            await send(message)

        try:
            logger.info(
                "HTTP request started | "
                "method=%s | path=%s",
                scope.get("method"),
                scope.get("path"),
            )

            await self.app(
                scope,
                receive,
                send_wrapper,
            )

            duration_ms = self._duration_ms(start_time)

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
            logger.exception(
                "HTTP request failed | "
                "method=%s | "
                "path=%s | "
                "duration_ms=%s",
                scope.get("method"),
                scope.get("path"),
                self._duration_ms(start_time),
            )
            raise

        finally:
            clear_request_context(context_tokens)

    @staticmethod
    def _duration_ms(start_time: float) -> float:
        return round(
            (time.perf_counter() - start_time) * 1000,
            3,
        )

    @staticmethod
    def _get_request_id(scope: Scope) -> str:
        request_id_headers = [
            value
            for name, value in scope.get("headers", [])
            if name.lower() == b"x-request-id"
        ]

        # Accept exactly one valid, bounded ASCII request ID.
        if len(request_id_headers) == 1:
            try:
                request_id = request_id_headers[0].decode("ascii")
            except UnicodeDecodeError:
                request_id = ""

            if _REQUEST_ID_PATTERN.fullmatch(request_id):
                return request_id

        return str(uuid4())
