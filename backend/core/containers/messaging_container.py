from dependency_injector import containers, providers
import redis
from backend.data_access.redis.event_publishers.email_event_publisher import RedisEmailEventPublisher
from backend.data_access.redis.event_publishers.document_event_publisher import RedisDocumentEventPublisher
from backend.data_access.redis.event_publishers.whisper_event_publisher import RedisWhisperEventPublisher
class MessagingContainer(containers.DeclarativeContainer):
    infra = providers.DependenciesContainer()

    email_event_publisher = providers.Factory(
        RedisEmailEventPublisher,
        redis=infra.redis_client,
    )
    document_event_publisher = providers.Factory(
        RedisDocumentEventPublisher,
        redis = infra.redis_client 
    )

    whisper_event_publisher = providers.Factory(
        RedisWhisperEventPublisher , 
        redis = infra.redis_client 
    )


