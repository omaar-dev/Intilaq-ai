
from Application.use_cases.process_invitation import ProcessInvitationUseCase
from Application.Handlers.notification_handler import NotificationHandler
from Core.config import settings 
from infra.Email.smtp_sender import EmailSenderService
from infra.stream_client import RedisStreamClient
from infra.redis_client import get_redis
from Domain.policies.retry_policy import RetryPolicy

from Core.logging.logging_config import configure_logging
from Application.use_cases.send_auth_code import SendAuthCodeEmailUseCase
from Application.Mappers.send_code_event_mapper import map_envelope_to_send_code_event
from Application.Mappers.invitation_event_mapper import map_envelope_to_invitation_event
from infra.mongodb import get_processed_repo
from observability.instrumentation.httpx import instrument_httpx
from observability.instrumentation.redis import instrument_redis
from observability.tracing import initialize_tracing
from observability.metrics import initialize_metrics



async def bootstrap():
    configure_logging(service_name=settings.SERVICE_NAME)

    initialize_tracing()
    initialize_metrics()

    instrument_redis()
    instrument_httpx()
    

    # 2️⃣ infra init
    processed_repo = await get_processed_repo()

    redis = await get_redis()
    stream = RedisStreamClient(redis)
    await stream.ensure_group()

    # 3️⃣ business wiring
    email_sender = EmailSenderService()

    retry_policy = RetryPolicy(
        max_attempts=1,
        dlq=None,
    )

    process_invitation_use_case = ProcessInvitationUseCase(
        email_sender=email_sender,
        retry_policy=retry_policy,
    )

    send_auth_code_use_case = SendAuthCodeEmailUseCase (
        email_sender=email_sender,
        retry_policy=retry_policy,

    )

    
        
    routes={
        "notification.email.verification_code": (
            map_envelope_to_send_code_event,
            send_auth_code_use_case,
        ),
        "notification.email.password_reset": (
            map_envelope_to_send_code_event,
            send_auth_code_use_case,
        ),
        "notification.email.hr_verification_code": (
            map_envelope_to_send_code_event,
            send_auth_code_use_case,
        ),
        "notification.email.hr_verification_code.resend": (
            map_envelope_to_send_code_event,
            send_auth_code_use_case,
        ),

        "notification.email.interview_invitation": (
            map_envelope_to_invitation_event,
            process_invitation_use_case,
        ),
    }
    notification_handler = NotificationHandler(
        routes=routes,
        retry_policy=retry_policy,
        processed_repo=processed_repo,
        consumer_name=settings.SERVICE_NAME)


    return {
        "notification_handler": notification_handler,
        "stream": stream,
    }
