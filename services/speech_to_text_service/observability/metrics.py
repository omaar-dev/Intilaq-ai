from __future__ import annotations

from opentelemetry import metrics
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk.metrics import Counter, Histogram, MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource

from Core.config import settings

_provider: MeterProvider | None = None
_events: Counter | None = None
_duration: Histogram | None = None
_idempotency_checks: Counter | None = None
_idempotency_duplicates: Counter | None = None
_idempotency_conflicts: Counter | None = None
_workflow_started: Counter | None = None
_workflow_completed: Counter | None = None
_workflow_failed: Counter | None = None
_workflow_duration: Histogram | None = None
_domain_failures: Counter | None = None


def initialize_metrics() -> MeterProvider:
    global _provider, _events, _duration
    global _idempotency_checks, _idempotency_duplicates, _idempotency_conflicts
    global _workflow_started, _workflow_completed, _workflow_failed, _workflow_duration
    global _domain_failures
    if _provider is not None:
        return _provider
    resource = Resource.create({
        "service.name": settings.SERVICE_NAME,
        "service.version": settings.SERVICE_VERSION,
        "deployment.environment.name": settings.DEPLOYMENT_ENVIRONMENT,
    })
    exporter = OTLPMetricExporter(
        endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT,
        insecure=settings.OTEL_EXPORTER_OTLP_INSECURE,
        timeout=settings.OTEL_BSP_EXPORT_TIMEOUT / 1000,
    )
    reader = PeriodicExportingMetricReader(
        exporter,
        export_interval_millis=settings.OTEL_BSP_SCHEDULE_DELAY,
        export_timeout_millis=settings.OTEL_BSP_EXPORT_TIMEOUT,
    )
    _provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(_provider)
    meter = _provider.get_meter("intilaqai.speech_to_text")
    _events = meter.create_counter("intilaq.events", description="Speech-to-text worker events")
    _duration = meter.create_histogram("intilaq.event.processing.duration", unit="ms")
    _idempotency_checks = meter.create_counter("intilaq.idempotency.checks")
    _idempotency_duplicates = meter.create_counter("intilaq.idempotency.duplicates")
    _idempotency_conflicts = meter.create_counter("intilaq.idempotency.conflicts")
    _workflow_started = meter.create_counter("intilaq.workflow.started")
    _workflow_completed = meter.create_counter("intilaq.workflow.completed")
    _workflow_failed = meter.create_counter("intilaq.workflow.failed")
    _workflow_duration = meter.create_histogram("intilaq.workflow.duration", unit="ms")
    _domain_failures = meter.create_counter("intilaq.domain.failures")
    return _provider


def record_event(event_name: str, status: str, duration_ms: float | None = None) -> None:
    if _events is None:
        return
    attributes = {"event_name": event_name, "status": status, "service": settings.SERVICE_NAME}
    _events.add(1, attributes)
    if duration_ms is not None and _duration is not None:
        _duration.record(duration_ms, attributes)


def record_idempotency_check(operation: str, result: str) -> None:
    attributes = {
        "operation": operation,
        "result": result,
        "service": settings.SERVICE_NAME,
    }
    if _idempotency_checks is not None:
        _idempotency_checks.add(1, attributes)
    if result == "hit" and _idempotency_duplicates is not None:
        _idempotency_duplicates.add(1, attributes)
    if result == "conflict" and _idempotency_conflicts is not None:
        _idempotency_conflicts.add(1, attributes)


def record_workflow_started(workflow: str) -> None:
    if _workflow_started is not None:
        _workflow_started.add(1, {"workflow": workflow, "service": settings.SERVICE_NAME})


def record_workflow_result(workflow: str, result: str, duration_ms: float) -> None:
    attributes = {"workflow": workflow, "result": result, "service": settings.SERVICE_NAME}
    if result == "completed" and _workflow_completed is not None:
        _workflow_completed.add(1, attributes)
    elif result == "failed" and _workflow_failed is not None:
        _workflow_failed.add(1, attributes)
    if _workflow_duration is not None:
        _workflow_duration.record(duration_ms, attributes)


def record_domain_failure(operation: str, failure_type: str) -> None:
    if _domain_failures is not None:
        _domain_failures.add(
            1,
            {
                "operation": operation,
                "failure_type": failure_type,
                "service": settings.SERVICE_NAME,
            },
        )


def shutdown_metrics() -> None:
    if _provider is not None:
        _provider.shutdown()
