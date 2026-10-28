import jwt

from fastapi import HTTPException
from opentelemetry import trace
from redis.asyncio import Redis

from backend.core.config import settings


tracer = trace.get_tracer("intilaqai.application.refresh_token")


class RefreshTokenService:
    def __init__(self, redis_client: Redis):
        self.redis = redis_client

    def decode_refresh_token(self, token: str) -> dict:
        with tracer.start_as_current_span(
            "auth.refresh_token.decode"
        ) as span:
            try:
                payload = jwt.decode(
                    token,
                    settings.SECRET_KEY,
                    algorithms=[settings.ALGORITHM],
                )

                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "success",
                )
                return payload

            except jwt.ExpiredSignatureError:
                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "expired",
                )
                raise HTTPException(
                    status_code=401,
                    detail="Refresh Token has expired",
                )

            except jwt.InvalidTokenError:
                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "invalid",
                )
                raise HTTPException(
                    status_code=401,
                    detail="Invalid Refresh Token",
                )

            except Exception:
                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "error",
                )
                raise

    async def store_refresh_token(
        self,
        user_id: str,
        refresh_token: str,
    ) -> None:
        with tracer.start_as_current_span(
            "auth.refresh_token.store"
        ) as span:
            try:
                await self.redis.setex(
                    f"user:{user_id}:refresh_token",
                    7 * 24 * 3600,
                    refresh_token,
                )

                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "success",
                )

            except Exception:
                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "error",
                )
                raise

    async def get_stored_refresh_token(
        self,
        user_id: str,
    ) -> str | None:
        with tracer.start_as_current_span(
            "auth.refresh_token.retrieve"
        ) as span:
            try:
                token = await self.redis.get(
                    f"user:{user_id}:refresh_token"
                )

                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "found" if token is not None else "not_found",
                )

                return token

            except Exception:
                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "error",
                )
                raise

    async def delete_refresh_token(self, user_id: str) -> None:
        with tracer.start_as_current_span(
            "auth.refresh_token.delete"
        ) as span:
            try:
                deleted_count = await self.redis.delete(
                    f"user:{user_id}:refresh_token"
                )

                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "deleted" if deleted_count > 0 else "not_found",
                )

            except Exception:
                span.set_attribute(
                    "auth.refresh_token.outcome",
                    "error",
                )
                raise