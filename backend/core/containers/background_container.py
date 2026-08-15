from dependency_injector import containers, providers

from backend.core.background.outbox_scheduler import OutboxScheduler


class BackgroundContainer(containers.DeclarativeContainer):

    repos = providers.DependenciesContainer()
    messaging = providers.DependenciesContainer()


    outbox_scheduler = providers.Singleton(
        OutboxScheduler,

        event_outbox_repo=repos.event_outbox_repository_factory,

        document_event_publisher=messaging.document_event_publisher,

        email_event_publisher=messaging.email_event_publisher,

        whisper_event_publisher=messaging.whisper_event_publisher,
    )