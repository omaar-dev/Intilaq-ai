
from __future__ import annotations

from threading import Lock
from typing import Optional

from opentelemetry import trace
from opentelemetry.trace import Tracer

from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from Core.config import settings


_provider: Optional[TracerProvider] = None
_provider_lock = Lock()
_provider_shutdown = False


def initialize_tracing() -> TracerProvider:
    global _provider

    with _provider_lock:

        if _provider is not None:
            if _provider_shutdown:
                raise RuntimeError(
                    "Tracing provider has already been shut down."
                )

            return _provider

        resource = Resource.create({
            "service.name": settings.SERVICE_NAME,
            "service.version": settings.SERVICE_VERSION,
            "service.namespace": "intilaq-ai",
            "deployment.environment.name": (
                settings.DEPLOYMENT_ENVIRONMENT
            ),
        })

        provider = TracerProvider(
            resource=resource,
        )

        exporter = OTLPSpanExporter(
            endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT,
            insecure=settings.OTEL_EXPORTER_OTLP_INSECURE,
            timeout=settings.OTEL_BSP_EXPORT_TIMEOUT / 1000,
        )

        span_processor = BatchSpanProcessor(
            span_exporter=exporter,
            max_queue_size=settings.OTEL_BSP_MAX_QUEUE_SIZE,
            max_export_batch_size=(
                settings.OTEL_BSP_MAX_EXPORT_BATCH_SIZE
            ),
            schedule_delay_millis=(
                settings.OTEL_BSP_SCHEDULE_DELAY
            ),
            export_timeout_millis=(
                settings.OTEL_BSP_EXPORT_TIMEOUT
            ),
        )

        provider.add_span_processor(span_processor)

        trace.set_tracer_provider(provider)

        if trace.get_tracer_provider() is not provider:
            provider.shutdown()

            raise RuntimeError(
                "Unable to register TracerProvider. "
                "Another TracerProvider may already be configured."
            )

        _provider = provider

        return provider


def get_tracer(name: str) -> Tracer:

    with _provider_lock:

        if _provider is None:
            raise RuntimeError(
                "Tracing is not initialized. "
                "Call initialize_tracing() first."
            )

        if _provider_shutdown:
            raise RuntimeError(
                "Tracing provider has already been shut down."
            )

        return _provider.get_tracer(name)


def force_flush(timeout_millis: int = 10000) -> bool:

    with _provider_lock:

        if _provider is None or _provider_shutdown:
            return True

        provider = _provider

    return provider.force_flush(
        timeout_millis=timeout_millis
    )


def shutdown_tracing() -> None:
    global _provider_shutdown

    with _provider_lock:

        if _provider is None or _provider_shutdown:
            return

        provider = _provider
        _provider_shutdown = True

    provider.shutdown()
