
from opentelemetry.instrumentation.httpx import (
    HTTPXClientInstrumentor,
)

_httpx_instrumentor = HTTPXClientInstrumentor()
_instrumented = False


def instrument_httpx() -> None:
    global _instrumented

    if _instrumented:
        return

    _httpx_instrumentor.instrument()
    _instrumented = True


def uninstrument_httpx() -> None:
    global _instrumented

    if not _instrumented:
        return

    _httpx_instrumentor.uninstrument()
    _instrumented = False
