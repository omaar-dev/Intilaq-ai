from Core.base_service import TraceableService
from Core.logger import logger

class DocumentHandler(TraceableService):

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

        mapper, use_case = route

        domain_event = mapper(envelope)

        # 1. Check whether this event was already processed
        already_processed = await self.processed_repo.is_processed(
            idempotency_key=domain_event.idempotency_key,
            consumer_name=self.consumer_name,
        )

        if already_processed:
            logger.info(
                "event.already_processed",
                extra={
                    "event_name": domain_event.event_name,
                    "idempotency_key": domain_event.idempotency_key,
                    "consumer": self.consumer_name,
                }
            )
            return

        # 2. Execute with retry policy
        await self.retry_policy.run(
            key=domain_event.idempotency_key,
            action=lambda: use_case.execute(domain_event)
        )

        # 3. Mark as successfully processed
        await self.processed_repo.mark_processed(
            idempotency_key=domain_event.idempotency_key,
            consumer_name=self.consumer_name,
        )