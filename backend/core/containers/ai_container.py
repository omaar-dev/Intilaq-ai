from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService
from dependency_injector import containers, providers
import httpx
from typing import Optional



class AIContainer(containers.DeclarativeContainer):

    config = providers.Configuration()


    gemini_service = providers.Singleton(
        GeminiAIService,
        api_key=config.gemini.api_key,
    )


