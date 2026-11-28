from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Iterable

from backend.core.observability.metrics import (
    record_redis_stream_error,
    record_redis_stream_state,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RedisStreamSpec:
    stream: str
    group: str
    dlq_stream: str


class RedisStreamsMetricsObserver:
    def __init__(
        self,
        redis: Any,
        streams: Iterable[RedisStreamSpec],
        interval_seconds: float = 15.0,
    ) -> None:
        self.redis = redis
        self.streams = tuple(streams)
        self.interval_seconds = interval_seconds
        self._running = False

    async def run(self) -> None:
        self._running = True
        logger.info("Redis Streams metrics observer started")
        try:
            while self._running:
                await self.collect_once()
                await asyncio.sleep(self.interval_seconds)
        finally:
            self._running = False
            logger.info("Redis Streams metrics observer stopped")

    async def collect_once(self) -> None:
        for spec in self.streams:
            try:
                await self._collect_stream(spec)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception(
                    "Unable to collect Redis Stream metrics",
                    extra={
                        "stream": spec.stream,
                        "consumer_group": spec.group,
                    },
                )
                record_redis_stream_error(spec.stream, spec.group)

    async def _collect_stream(self, spec: RedisStreamSpec) -> None:
        length = await self.redis.xlen(spec.stream)
        dlq = await self.redis.xlen(spec.dlq_stream)
        groups = await self.redis.xinfo_groups(spec.stream)
        group_info = self._find_group(groups, spec.group)

        pending = 0
        lag = 0
        consumers = 0
        if group_info is not None:
            pending_info = await self.redis.xpending(spec.stream, spec.group)
            pending = self._number(pending_info, "pending")
            lag = self._number(group_info, "lag")
            consumer_info = await self.redis.xinfo_consumers(
                spec.stream,
                spec.group,
            )
            consumers = len(consumer_info)

        record_redis_stream_state(
            stream=spec.stream,
            group=spec.group,
            length=self._number(length),
            pending=pending,
            lag=lag,
            consumers=consumers,
            dlq=self._number(dlq),
        )

    @staticmethod
    def _find_group(groups: list[dict[str, Any]], group: str) -> dict[str, Any] | None:
        for item in groups:
            if RedisStreamsMetricsObserver._text(item.get("name")) == group:
                return item
        return None

    @staticmethod
    def _number(value: Any, key: str | None = None) -> int:
        if key is not None:
            value = value.get(key, 0) if isinstance(value, dict) else 0
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _text(value: Any) -> str:
        if isinstance(value, bytes):
            return value.decode("utf-8")
        return str(value)

    async def stop(self) -> None:
        self._running = False
