
from sqlalchemy.ext.asyncio import AsyncEngine
from opentelemetry.instrumentation.sqlalchemy import (
    SQLAlchemyInstrumentor,
)

_sqlalchemy_instrumentor = SQLAlchemyInstrumentor()
_instrumented_engine_ids: set[int] = set()


def instrument_sqlalchemy(engine: AsyncEngine) -> None:
    engine_id = id(engine.sync_engine)

    if engine_id in _instrumented_engine_ids:
        return

    _sqlalchemy_instrumentor.instrument(
        engine=engine.sync_engine,
    )
    _instrumented_engine_ids.add(engine_id)
