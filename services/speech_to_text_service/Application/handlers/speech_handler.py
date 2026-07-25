from Core.base_service import TraceableService
from Core.logger import logger
from dtos.transcription_context import TranscriptionContext


class SpeechHandler(TraceableService):
    def __init__(self, routes: dict , retry_policy):
        self.routes = routes
        self.retry_policy = retry_policy
    async def handle(self, envelope):

        route = self.routes.get(envelope.event_name)


        if not route:
            logger.warning(
                "event.routing.not_found",
                extra={
                    "event_name": envelope.event_name,
                    "available_routes": list(self.routes.keys()),
                    "service": "speech_to_text_service"
                }
            )
            return

        mapper, workflow = route

        event = mapper(envelope)

        context = TranscriptionContext(
            event=event
        )

        await self.retry_policy.run(
            key=event.idempotency_key,
            action=lambda: workflow.execute(context)
        )