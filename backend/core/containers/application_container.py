from dependency_injector import containers , providers
from backend.core.containers.services_container import ServicesContainer
from backend.core.containers.messaging_container import MessagingContainer
from .ai_container import AIContainer
from .infra_container import InfraContainer
from .repositories_container import RepositoriesContainer 
from .background_container import BackgroundContainer


class ApplicationContainer(containers.DeclarativeContainer):
    config = providers.Configuration()
    infra = providers.Container(InfraContainer , config=config)
    repos = providers.Container(RepositoriesContainer  ,  infra=infra )
    ai = providers.Container(AIContainer , config=config)
    service = providers.Container(ServicesContainer , infra = infra , repos = repos )
    messaging = providers.Container(MessagingContainer,infra=infra)
    background = providers.Container(BackgroundContainer ,repos = repos , messaging = messaging )
    