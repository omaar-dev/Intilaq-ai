from Core.logger import logger
from time import perf_counter
from observability.metrics import (
    record_event,
    record_workflow_started,
    record_workflow_result,
    record_domain_failure,
)


async def run_consumer(handler, stream):
    logger.info("Speech to text consumer started")

    async for message in stream.consume():
        started = perf_counter()
        event_name = getattr(message, "event_name", "unknown")
        workflow = "audio_transcription"
        record_workflow_started(workflow)
        try:
            await handler.handle(message)
            await stream.ack(message)
            duration_ms = (perf_counter() - started) * 1000
            record_event(event_name, "processed", duration_ms)
            record_workflow_result(workflow, "completed", duration_ms)

        except Exception as exc:
            duration_ms = (perf_counter() - started) * 1000
            record_event(event_name, "failed", duration_ms)
            record_workflow_result(workflow, "failed", duration_ms)
            record_domain_failure(workflow, "transcription")
            logger.exception("speech.to.text.processing.failed")
            await stream.fail(message, exc)
