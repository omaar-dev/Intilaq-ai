from backend.core.containers.application_container import ApplicationContainer


async def initialize(
    container: ApplicationContainer,
):
    await _initialize_repositories(container)


async def _initialize_repositories(
    container: ApplicationContainer,
):

    await container.repos.interview_session_repository_factory().create_indexes()

    await container.repos.interview_media_repository_factory().create_indexes()

    await container.repos.interview_user_dashboard_factory().create_indexes()

    await container.repos.hr_interview_session_repository_factory().create_indexes()

    await container.repos.event_outbox_repository_factory().create_indexes()
