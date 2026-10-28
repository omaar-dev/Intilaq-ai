from opentelemetry.instrumentation.redis import RedisInstrumentor

_redis_instrumentor = RedisInstrumentor()
_instrumented = False


def instrument_redis() -> None:
    global _instrumented

    if _instrumented:
        return

    _redis_instrumentor.instrument()
    _instrumented = True