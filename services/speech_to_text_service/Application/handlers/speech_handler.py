from Core.base_service import TraceableService
from Core.logger import logger
from dtos.transcription_context import TranscriptionContext


class SpeechHandler(TraceableService):

    def __init__(
        self,
        routes: dict,
        retry_policy,
        processed_repo,
        consumer_name: str,
    ):
        self.routes = routes
        self.retry_policy = retry_policy
        self.processed_repo = processed_repo
        self.consumer_name = consumer_name

    async def handle(self, envelope):

        route = self.routes.get(envelope.event_name)

        if not route:
            logger.warning(
                "event.routing.not_found",
                extra={
                    "event_name": envelope.event_name,
                    "available_routes": list(self.routes.keys()),
                    "service": self.consumer_name,
                }
            )
            return

        mapper, workflow = route

        # 1. Map envelope -> domain event
        event = mapper(envelope)

        # 2. Check whether this event was already processed
        already_processed = await self.processed_repo.is_processed(
            idempotency_key=event.idempotency_key,
            consumer_name=self.consumer_name,
        )

        if already_processed:
            logger.info(
                "event.already_processed",
                extra={
                    "event_name": event.event_name,
                    "idempotency_key": event.idempotency_key,
                    "consumer": self.consumer_name,
                }
            )
            return

        # 3. Build transcription context
        context = TranscriptionContext(
            event=event
        )

        # 4. Execute workflow with retry policy
        await self.retry_policy.run(
            key=event.idempotency_key,
            action=lambda: workflow.execute(context),
        )

        # 5. Mark event as successfully processed
        await self.processed_repo.mark_processed(
            idempotency_key=event.idempotency_key,
            consumer_name=self.consumer_name,
        )