
from datetime import datetime, timezone
import logging


class IntilaqFormatter(logging.Formatter):

    def format(self, record: logging.LogRecord) -> str:
        timestamp = (
            datetime.fromtimestamp(
                record.created,
                tz=timezone.utc,
            )
            .astimezone()
            .isoformat(timespec="milliseconds")
        )

        return (
            f"{timestamp} | "
            f"{record.levelname} | "
            f"{record.name} | "
            f"service={record.service_name} | "
            f"env={record.environment} | "
            f"request_id={record.request_id} | "
            f"correlation_id={record.correlation_id} | "
            f"trace_id={record.trace_id} | "
            f"span_id={record.span_id} | "
            f"logical_time_ms={record.logical_time_ms} | "
            f"{record.getMessage()}"
        )
