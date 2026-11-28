from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from backend.core.bootstrap.di_setup import make_container
from backend.core.config import settings
from backend.core.observability.tracing import configure_tracing
from backend.core.providers.domain_providers import auth_providers, cv_providers, home_providers, hr_dashboard_service_provider, hr_providers, interview_providers, refresh_token_provider, token_provider, user_provider
from backend.core.providers.data_access_providers import cv_providers as data_cv_providers
from backend.core.providers.data_access_providers import home_providers as data_home_providers
from backend.core.providers.data_access_providers import hr_providers as data_hr_providers
from backend.core.providers.data_access_providers import interview_providers as data_interview_providers
from backend.core.providers.data_access_providers import session_providers 
from backend.utils.exception_handlers import register_exception_handlers
from backend.core.middlewares.db_transaction import DBTransactionMiddleware
from backend.core.middlewares.auth_logging import AuthenticationMiddleware
from backend.core.middlewares.request_logging import RequestLoggingMiddleware
from backend.database.models import cv_models, hr_models  # noqa: F401
from backend.database.models.base import Base
import sqlalchemy as sa
from backend.core.providers.domain_providers import snapshot_builder_provider
from backend.core.bootstrap.mongo_indexes import initialize
import asyncio
import time
from backend.core.observability.instrumentation.sqlalchemy import (
    instrument_sqlalchemy,
)
from backend.core.observability.instrumentation.httpx import (
    instrument_httpx,
)
from backend.core.logging.logging_config import configure_logging
from backend.core.observability.instrumentation.mongodb import instrument_mongodb
from backend.core.observability.instrumentation.redis import instrument_redis
from backend.core.observability.metrics import (
    active_request,
    configure_metrics,
    record_http_request,
    shutdown_metrics,
)
from backend.core.observability.redis_streams_metrics import (
    RedisStreamSpec,
    RedisStreamsMetricsObserver,
)

async def create_tables(container):
    engine = container.infra.sqlalchemy_engine()
    async with engine.begin() as conn:
        await conn.execute(sa.text("CREATE SCHEMA IF NOT EXISTS hr_section"))
        await conn.run_sync(Base.metadata.create_all)               



@asynccontextmanager
async def lifespan(app: FastAPI):
    container = app.state.container

    await container.init_resources()
    await initialize(container)

    app.state.session_factory = container.infra.async_session_factory()

    scheduler = container.background.outbox_scheduler()
    redis_observer = RedisStreamsMetricsObserver(
        redis=container.infra.redis_client(),
        streams=(
            RedisStreamSpec(
                stream=settings.REDIS_STREAM_AI,
                group=settings.REDIS_CONSUMER_GROUP_AI,
                dlq_stream=f"{settings.REDIS_STREAM_AI}:dlq",
            ),
            RedisStreamSpec(
                stream=settings.redis_stream_notification,
                group=settings.REDIS_CONSUMER_GROUP_NOTIFICATION,
                dlq_stream=f"{settings.redis_stream_notification}:dlq",
            ),
            RedisStreamSpec(
                stream=settings.redis_stream_document,
                group=settings.REDIS_CONSUMER_GROUP_DOCUMENT,
                dlq_stream=f"{settings.redis_stream_document}:dlq",
            ),
        ),
    )

    scheduler_task = asyncio.create_task(
        scheduler.run()
    )
    redis_metrics_task = asyncio.create_task(redis_observer.run())

    try:
        yield

    finally:
        scheduler_task.cancel()
        redis_metrics_task.cancel()

        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass

        try:
            await redis_metrics_task
        except asyncio.CancelledError:
            pass

        try:
            app.state.tracer_provider.shutdown()
        finally:
            shutdown_metrics()
            await container.shutdown_resources()

   


def create_app() -> FastAPI:
    configure_logging(
        service_name=settings.SERVICE_NAME
    )
    container = make_container()
    container.wire(modules = [auth_providers ,
                              cv_providers , 
                              home_providers , hr_providers 
                               ,hr_dashboard_service_provider ,
                                interview_providers , 
                                 token_provider ,
                                  user_provider ,
                                  data_cv_providers ,
                                  data_home_providers,
                                  data_hr_providers,
                                  data_interview_providers ,
                                session_providers,
                                
                                refresh_token_provider ,
                                
                                snapshot_builder_provider,
                                


                                  
                                    ])

    app = FastAPI(lifespan=lifespan)
    app.state.container = container
    app.state.meter_provider = configure_metrics()

    allowed_origins = [
        origin.strip()
        for origin in settings.FRONTEND_ORIGINS.split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=[
            "GET",
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
            "OPTIONS",
        ],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
            "Origin",
        ],
    )

    @app.middleware("http")
    async def metrics_middleware(request, call_next):
        start = time.perf_counter()
        active_request(1)
        response = None
        try:
            response = await call_next(request)
            return response
        finally:
            active_request(-1)
            route = request.scope.get("route")
            route_path = getattr(route, "path", request.url.path)
            record_http_request(
                method=request.method,
                route=route_path,
                status_code=response.status_code if response else 500,
                duration_ms=(time.perf_counter() - start) * 1000,
            )
   


    from backend.api.cv_api import all_routers as cv_routers
    from backend.api.auth_api.auth import all_routers as auth_routers
    from backend.api.auth_api.auth_hr import all_routers as hr_auth_routers
    from backend.api.home_api import all_routers as home_routers
    from backend.api.interview_api import all_routers as interview_routers
    from backend.api.hr_interview_api import all_routers as hr_routers

    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(AuthenticationMiddleware)
    app.add_middleware(DBTransactionMiddleware)

    for router_group in [
        cv_routers,
        auth_routers,
        home_routers,
        interview_routers,
        hr_auth_routers,
        hr_routers,
    ]:
        for router in router_group:
            app.include_router(router)

    
    register_exception_handlers(app)
    app.state.tracer_provider = configure_tracing(app)
        # Instrument the existing SQLAlchemy AsyncEngine.
    engine = container.infra.sqlalchemy_engine()
    instrument_mongodb()
    instrument_redis()
    instrument_sqlalchemy(engine)
    instrument_httpx()
    
    return app

