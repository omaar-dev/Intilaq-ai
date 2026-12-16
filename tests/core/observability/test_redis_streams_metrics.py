import unittest
from unittest.mock import AsyncMock, patch

from backend.core.observability.redis_streams_metrics import (
    RedisStreamsMetricsObserver,
    RedisStreamSpec,
)


class FakeRedis:
    async def xlen(self, stream):
        return {"events": 42, "events:dlq": 1}[stream]

    async def xinfo_groups(self, stream):
        return [{"name": "workers", "lag": 7}]

    async def xpending(self, stream, group):
        return {"pending": 3}

    async def xinfo_consumers(self, stream, group):
        return [{"name": "worker-a"}, {"name": "worker-b"}]


class RedisStreamsMetricsTests(unittest.IsolatedAsyncioTestCase):
    @patch(
        "backend.core.observability.redis_streams_metrics.record_redis_stream_state",
        create=True,
    )
    async def test_collects_stream_group_and_dlq_state(self, record_state):
        observer = RedisStreamsMetricsObserver(
            redis=FakeRedis(),
            streams=[
                RedisStreamSpec(
                    stream="events",
                    group="workers",
                    dlq_stream="events:dlq",
                )
            ],
        )

        await observer.collect_once()

        record_state.assert_called_once_with(
            stream="events",
            group="workers",
            length=42,
            pending=3,
            lag=7,
            consumers=2,
            dlq=1,
        )

    @patch(
        "backend.core.observability.redis_streams_metrics.record_redis_stream_error",
        create=True,
    )
    async def test_records_collection_errors_without_stopping(self, record_error):
        redis = FakeRedis()
        redis.xlen = AsyncMock(side_effect=RuntimeError("redis unavailable"))
        observer = RedisStreamsMetricsObserver(
            redis=redis,
            streams=[RedisStreamSpec("events", "workers", "events:dlq")],
        )

        await observer.collect_once()

        record_error.assert_called_once_with("events", "workers")


if __name__ == "__main__":
    unittest.main()
