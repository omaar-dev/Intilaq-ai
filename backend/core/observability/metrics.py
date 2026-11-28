from __future__ import annotations

from opentelemetry import metrics
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk.metrics import Counter, Histogram, MeterProvider, UpDownCounter
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource

from backend.core.config import settings

_provider: MeterProvider | None = None
_http_requests: Counter | None = None
_http_duration: Histogram | None = None
_http_active: UpDownCounter | None = None
_outbox_pending: UpDownCounter | None = None
_outbox_oldest_age: UpDownCounter | None = None
_outbox_retrying: UpDownCounter | None = None
_outbox_published: Counter | None = None
_outbox_failed: Counter | None = None
_outbox_retries: Counter | None = None
_outbox_publish_duration: Histogram | None = None
_outbox_batch_size: Histogram | None = None
_outbox_batch_failed: Counter | None = None
_redis_stream_length: UpDownCounter | None = None
_redis_stream_pending: UpDownCounter | None = None
_redis_stream_lag: UpDownCounter | None = None
_redis_stream_consumers: UpDownCounter | None = None
_redis_stream_dlq: UpDownCounter | None = None
_redis_stream_errors: Counter | None = None
_outbox_previous_pending = 0
_outbox_previous_oldest_age = 0.0
_outbox_previous_retrying = 0
_redis_previous_values: dict[tuple[str, str, str], float] = {}


def configure_metrics() -> MeterProvider:
    global _provider, _http_requests, _http_duration, _http_active
    global _outbox_pending, _outbox_oldest_age, _outbox_retrying
    global _outbox_published, _outbox_failed, _outbox_retries
    global _outbox_publish_duration, _outbox_batch_size, _outbox_batch_failed
    global _redis_stream_length, _redis_stream_pending, _redis_stream_lag
    global _redis_stream_consumers, _redis_stream_dlq, _redis_stream_errors

    if _provider is not None:
        return _provider

    resource = Resource.create(
        {
            "service.name": settings.SERVICE_NAME,
            "service.version": settings.SERVICE_VERSION,
            "deployment.environment.name": settings.ENVIRONMENT,
        }
    )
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
    meter = _provider.get_meter("intilaqai.api")
    _http_requests = meter.create_counter(
        "intilaq.http.requests",
        description="HTTP requests handled by the API",
    )
    _http_duration = meter.create_histogram(
        "intilaq.http.request.duration",
        unit="ms",
        description="HTTP request duration",
    )
    _http_active = meter.create_up_down_counter(
        "intilaq.http.requests.active",
        description="HTTP requests currently in progress",
    )
    _outbox_pending = meter.create_up_down_counter(
        "intilaq.outbox.pending",
        description="Outbox events waiting to be published",
    )
    _outbox_oldest_age = meter.create_up_down_counter(
        "intilaq.outbox.oldest.age",
        unit="s",
        description="Age of the oldest pending outbox event",
    )
    _outbox_retrying = meter.create_up_down_counter(
        "intilaq.outbox.retrying",
        description="Outbox events that have failed at least once",
    )
    _outbox_published = meter.create_counter(
        "intilaq.outbox.published",
        description="Outbox events published successfully",
    )
    _outbox_failed = meter.create_counter(
        "intilaq.outbox.failed",
        description="Outbox event publish attempts that failed",
    )
    _outbox_retries = meter.create_counter(
        "intilaq.outbox.retries",
        description="Outbox events processed after a previous failure",
    )
    _outbox_publish_duration = meter.create_histogram(
        "intilaq.outbox.publish.duration",
        unit="ms",
        description="Duration of an outbox publish attempt",
    )
    _outbox_batch_size = meter.create_histogram(
        "intilaq.outbox.batch.size",
        description="Number of events processed in an outbox batch",
    )
    _outbox_batch_failed = meter.create_counter(
        "intilaq.outbox.batch.failed",
        description="Outbox batches containing failed events",
    )
    _redis_stream_length = meter.create_up_down_counter(
        "intilaq.redis.stream.length",
        description="Current Redis Stream length",
    )
    _redis_stream_pending = meter.create_up_down_counter(
        "intilaq.redis.stream.pending",
        description="Pending messages in a Redis consumer group",
    )
    _redis_stream_lag = meter.create_up_down_counter(
        "intilaq.redis.stream.consumer.lag",
        description="Redis consumer group lag",
    )
    _redis_stream_consumers = meter.create_up_down_counter(
        "intilaq.redis.stream.consumers",
        description="Consumers in a Redis consumer group",
    )
    _redis_stream_dlq = meter.create_up_down_counter(
        "intilaq.redis.stream.dlq",
        description="Current Redis dead-letter stream length",
    )
    _redis_stream_errors = meter.create_counter(
        "intilaq.redis.stream.collection.errors",
        description="Redis Stream metrics collection errors",
    )
    return _provider


def record_http_request(
    method: str,
    route: str,
    status_code: int,
    duration_ms: float,
) -> None:
    if _http_requests is None or _http_duration is None:
        return
    attributes = {
        "http.request.method": method,
        "http.route": route,
        "http.response.status_code": status_code,
    }
    _http_requests.add(1, attributes)
    _http_duration.record(duration_ms, attributes)


def active_request(delta: int) -> None:
    if _http_active is not None:
        _http_active.add(delta)


def record_outbox_state(
    pending: int,
    oldest_age_seconds: float,
    retrying: int,
) -> None:
    global _outbox_previous_pending, _outbox_previous_oldest_age
    global _outbox_previous_retrying
    if _outbox_pending is None or _outbox_oldest_age is None or _outbox_retrying is None:
        return
    _outbox_pending.add(pending - _outbox_previous_pending)
    _outbox_oldest_age.add(oldest_age_seconds - _outbox_previous_oldest_age)
    _outbox_retrying.add(retrying - _outbox_previous_retrying)
    _outbox_previous_pending = pending
    _outbox_previous_oldest_age = oldest_age_seconds
    _outbox_previous_retrying = retrying


def record_outbox_result(event_name: str, result: str) -> None:
    attributes = {"event_name": event_name, "service": settings.SERVICE_NAME}
    if result == "published" and _outbox_published is not None:
        _outbox_published.add(1, attributes)
    elif result == "failed" and _outbox_failed is not None:
        _outbox_failed.add(1, attributes)


def record_outbox_retry(event_name: str) -> None:
    if _outbox_retries is not None:
        _outbox_retries.add(
            1,
            {"event_name": event_name, "service": settings.SERVICE_NAME},
        )


def record_outbox_publish_duration(
    event_name: str,
    duration_ms: float,
    result: str,
) -> None:
    if _outbox_publish_duration is not None:
        _outbox_publish_duration.record(
            duration_ms,
            {
                "event_name": event_name,
                "result": result,
                "service": settings.SERVICE_NAME,
            },
        )


def record_outbox_batch(size: int, failed: int) -> None:
    if _outbox_batch_size is not None:
        _outbox_batch_size.record(size, {"service": settings.SERVICE_NAME})
    if failed and _outbox_batch_failed is not None:
        _outbox_batch_failed.add(1, {"service": settings.SERVICE_NAME})


def record_redis_stream_state(
    *,
    stream: str,
    group: str,
    length: int,
    pending: int,
    lag: int,
    consumers: int,
    dlq: int,
) -> None:
    attributes = {"stream": stream, "consumer_group": group}
    values = {
        "length": float(length),
        "pending": float(pending),
        "lag": float(lag),
        "consumers": float(consumers),
        "dlq": float(dlq),
    }
    instruments = {
        "length": _redis_stream_length,
        "pending": _redis_stream_pending,
        "lag": _redis_stream_lag,
        "consumers": _redis_stream_consumers,
        "dlq": _redis_stream_dlq,
    }
    for name, value in values.items():
        instrument = instruments[name]
        if instrument is None:
            continue
        key = (stream, group, name)
        previous = _redis_previous_values.get(key, 0.0)
        instrument.add(value - previous, attributes)
        _redis_previous_values[key] = value


def record_redis_stream_error(stream: str, group: str) -> None:
    if _redis_stream_errors is not None:
        _redis_stream_errors.add(
            1,
            {"stream": stream, "consumer_group": group},
        )


def shutdown_metrics() -> None:
    if _provider is not None:
        _provider.shutdown()
