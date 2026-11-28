
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Response
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from backend.utils.response_schemas import success_response, error_response
from backend.utils.password_utils import verify_password
from backend.data_access.postgres.hr.hr_auth_repository import HRRepository
from backend.domain_services.token_services.token_service import TokenService
from backend.domain_services.token_services.refresh_token_service import (
    RefreshTokenService,
)
from backend.core.config import settings


tracer = trace.get_tracer("intilaqai.hr.auth")


class HRAuthService:
    def __init__(
        self,
        db: AsyncSession,
        hr_repo: HRRepository,
        token_service: TokenService,
        refresh_token_service: RefreshTokenService,
    ):
        self.db = db
        self.hr_repo = hr_repo
        self.token_service = token_service
        self.refresh_token_service = refresh_token_service

    async def login(self, request, response: Response):
        with tracer.start_as_current_span("hr.auth.login") as span:
            try:
                with tracer.start_as_current_span(
                    "hr.auth.get_user_by_email"
                ) as lookup_span:
                    hr_user = await self.hr_repo.get_by_email(
                        request.business_email
                    )
                    lookup_span.set_attribute(
                        "hr.auth.user_found",
                        hr_user is not None,
                    )

                if not hr_user or not verify_password(
                    request.password,
                    hr_user.hashed_password,
                ):
                    span.set_attribute(
                        "hr.auth.outcome",
                        "invalid_credentials",
                    )
                    return error_response(
                        code=401,
                        error_message="Invalid email or password",
                    )

                if not hr_user.is_verified:
                    span.set_attribute(
                        "hr.auth.outcome",
                        "unverified_account",
                    )
                    return error_response(
                        code=403,
                        error_message="Invalid email or password",
                    )

                with tracer.start_as_current_span(
                    "hr.auth.create_tokens"
                ) as token_span:
                    access_token = self.token_service.create_access_token(
                        user_id=str(hr_user.id),
                        role="hr",
                    )
                    refresh_token = self.token_service.create_refresh_token(
                        user_id=str(hr_user.id),
                    )
                    token_span.set_attribute(
                        "hr.auth.outcome",
                        "success",
                    )

                with tracer.start_as_current_span(
                    "hr.auth.store_refresh_token"
                ) as refresh_span:
                    await self.refresh_token_service.store_refresh_token(
                        str(hr_user.id),
                        refresh_token,
                    )
                    refresh_span.set_attribute(
                        "hr.auth.outcome",
                        "success",
                    )

                result = success_response(
                    code=200,
                    data={"message": "Login successful"},
                )

                result.set_cookie(
                    "access_token",
                    access_token,
                    httponly=True,
                    samesite="None",
                    max_age=settings.HR_AUTH_COOKIE_MAX_AGE,
                    secure=True,
                    path="/",
                )
                
                result.set_cookie(
                    "refresh_token",
                    refresh_token,
                    httponly=True,
                    samesite="None",
                    max_age=settings.HR_AUTH_COOKIE_MAX_AGE,
                    secure=True,
                    path="/",
                )

                span.set_attribute("hr.auth.outcome", "success")
                return result

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "HR login failed")
                )
                span.set_attribute("hr.auth.outcome", "error")

                return error_response(
                    code=500,
                    error_message="An internal error occurred",
                )
