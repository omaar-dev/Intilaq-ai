from opentelemetry.instrumentation.pymongo import PymongoInstrumentor

_mongodb_instrumentor = PymongoInstrumentor()
_instrumented = False


def instrument_mongodb() -> None:
    global _instrumented

    if _instrumented:
        return

    _mongodb_instrumentor.instrument()
    _instrumented = True


def uninstrument_mongodb() -> None:
    global _instrumented

    if not _instrumented:
        return

    _mongodb_instrumentor.uninstrument()
    _instrumented = False
