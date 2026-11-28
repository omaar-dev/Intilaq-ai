from backend.data_access.postgres.user_repository import UserRepository
from backend.domain_services.token_services.token_service import TokenService
from backend.domain_services.token_services.refresh_token_service import RefreshTokenService
from fastapi import Request, Response
from sqlalchemy.ext.asyncio import AsyncSession
from backend.utils.response_schemas import success_response, error_response
from backend.core.config import settings
from backend.utils.password_utils import  verify_password
import jwt
from opentelemetry import trace

tracer = trace.get_tracer("intilaqai.application.auth")
class AuthService():
    def __init__(self, db: AsyncSession , user_repo : UserRepository ,token_service : TokenService  , refresh_token_service : RefreshTokenService):
        self.db = db
        self.user_repo = user_repo
        self.token_service = token_service
        self.refresh_token_service = refresh_token_service
    
    async def login(self, request, response: Response):
        with tracer.start_as_current_span("auth.login") as span:
            user = await self.user_repo.get_user_by_email(request.email)

            if not user or not verify_password(
                request.password, user.hashed_password
            ):
                span.set_attribute("auth.login.outcome", "rejected")
                span.set_attribute("auth.login.reason", "invalid_credentials")
                return error_response(
                    code=401,
                    error_message="Invalid email or password",
                )

            if not user.is_verified:
                span.set_attribute("auth.login.outcome", "rejected")
                span.set_attribute("auth.login.reason", "unverified_account")
                return error_response(
                    code=403,
                    error_message="Invalid email or password",
                )

            user_id = str(user.id)

            access_token = self.token_service.create_access_token(
                user_id, role="regular_user"
            )
            refresh_token = self.token_service.create_refresh_token(user_id)

            await self.refresh_token_service.store_refresh_token(
                user_id, refresh_token
            )

            response = success_response(
                code=200,
                data={"message": "Login successful"},
            )
            response.set_cookie(
                "access_token",
                access_token,
                httponly=True,
                samesite="None",
                max_age=settings.AUTH_COOKIE_MAX_AGE,
                secure=True,
                path="/",
            )
            response.set_cookie(
                "refresh_token",
                refresh_token,
                httponly=True,
                samesite="None",
                max_age=settings.AUTH_COOKIE_MAX_AGE,
                secure=True,
                path="/",
            )

            span.set_attribute("auth.login.outcome", "success")
            return response

    async def logout(self, request: Request, response: Response):
        with tracer.start_as_current_span("auth.logout") as span:
            token = request.cookies.get("refresh_token")

            if not token:
                span.set_attribute("auth.logout.outcome", "rejected")
                span.set_attribute("auth.logout.reason", "missing_token")
                return error_response(
                    code=401,
                    error_message="No refresh token found",
                )

            try:
                user_id = self.refresh_token_service.decode_refresh_token(
                    token
                )["user_id"]

                stored_token = (
                    await self.refresh_token_service.get_stored_refresh_token(
                        user_id
                    )
                )

                if stored_token != token:
                    span.set_attribute("auth.logout.outcome", "rejected")
                    span.set_attribute(
                        "auth.logout.reason", "invalid_token"
                    )
                    return error_response(
                        code=401,
                        error_message="Invalid refresh token",
                    )

                await self.refresh_token_service.delete_refresh_token(user_id)

                response.delete_cookie("access_token", path="/")
                response.delete_cookie("refresh_token", path="/")

                span.set_attribute("auth.logout.outcome", "success")
                return success_response(
                    code=200,
                    data={"message": "Logout successful"},
                )

            except jwt.ExpiredSignatureError:
                span.set_attribute("auth.logout.outcome", "rejected")
                span.set_attribute("auth.logout.reason", "expired_token")
                return error_response(
                    code=401,
                    error_message="Token expired",
                )

            except jwt.InvalidTokenError:
                span.set_attribute("auth.logout.outcome", "rejected")
                span.set_attribute("auth.logout.reason", "invalid_token")
                return error_response(
                    code=401,
                    error_message="Invalid token",
                )

    async def refresh_token(self, request: Request, response: Response):
            with tracer.start_as_current_span("auth.refresh_access_token") as span:
                token = request.cookies.get("refresh_token")

                if not token:
                    span.set_attribute("auth.token_refresh.outcome", "rejected")
                    span.set_attribute(
                        "auth.token_refresh.reason", "missing_token"
                    )
                    return error_response(
                        code=401,
                        error_message="No token found",
                    )

                try:
                    user_id = self.refresh_token_service.decode_refresh_token(
                        token
                    )["user_id"]

                    stored_token = (
                        await self.refresh_token_service.get_stored_refresh_token(
                            user_id
                        )
                    )

                    if stored_token != token:
                        span.set_attribute(
                            "auth.token_refresh.outcome", "rejected"
                        )
                        span.set_attribute(
                            "auth.token_refresh.reason", "invalid_token"
                        )
                        return error_response(
                            code=401,
                            error_message="Invalid refresh token",
                        )

                    new_token = self.token_service.create_access_token(
                        user_id=user_id,
                        role="regular_user",
                    )

                    response.set_cookie(
                        "access_token",
                        new_token,
                        httponly=True,
                        samesite="Lax",
                        max_age=900,
                        secure=False,
                        path="/",
                    )

                    span.set_attribute("auth.token_refresh.outcome", "success")
                    return success_response(
                        code=200,
                        data={"message": "Token refreshed"},
                    )

                except jwt.ExpiredSignatureError:
                    span.set_attribute(
                        "auth.token_refresh.outcome", "rejected"
                    )
                    span.set_attribute(
                        "auth.token_refresh.reason", "expired_token"
                    )
                    return error_response(
                        code=401,
                        error_message="Token expired",
                    )

                except jwt.InvalidTokenError:
                    span.set_attribute(
                        "auth.token_refresh.outcome", "rejected"
                    )
                    span.set_attribute(
                        "auth.token_refresh.reason", "invalid_token"
                    )
                    return error_response(
                        code=401,
                        error_message="Invalid token",
                    )
