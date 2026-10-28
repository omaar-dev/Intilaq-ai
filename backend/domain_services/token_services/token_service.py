import jwt

from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from opentelemetry import trace

from backend.core.config import settings


tracer = trace.get_tracer("intilaqai.application.token")


class TokenService:

    def create_access_token(
        self,
        user_id: str,
        role: str,
        expiration_minutes: int = 15,
    ) -> str:
        with tracer.start_as_current_span(
            "auth.token.create_access"
        ) as span:
            try:
                expiration = datetime.now(timezone.utc) + timedelta(
                    minutes=expiration_minutes
                )

                payload = {
                    "user_id": user_id,
                    "role": role,
                    "iat": int(datetime.now(timezone.utc).timestamp()),
                    "exp": int(expiration.timestamp()),
                }

                token = jwt.encode(
                    payload,
                    settings.SECRET_KEY,
                    algorithm=settings.ALGORITHM,
                )

                span.set_attribute("auth.token.type", "access")
                span.set_attribute("auth.token.outcome", "success")

                return token

            except Exception:
                span.set_attribute("auth.token.outcome", "error")
                raise

    def create_refresh_token(
        self,
        user_id: str,
        expiration_days: int = 7,
    ) -> str:
        with tracer.start_as_current_span(
            "auth.token.create_refresh"
        ) as span:
            try:
                expiration = datetime.now(timezone.utc) + timedelta(
                    days=expiration_days
                )

                payload = {
                    "user_id": user_id,
                    "exp": expiration,
                }

                token = jwt.encode(
                    payload,
                    settings.SECRET_KEY,
                    algorithm=settings.ALGORITHM,
                )

                span.set_attribute("auth.token.type", "refresh")
                span.set_attribute("auth.token.outcome", "success")

                return token

            except Exception:
                span.set_attribute("auth.token.outcome", "error")
                raise

    def decode_access_token(self, token: str) -> dict:
        with tracer.start_as_current_span(
            "auth.token.decode_access"
        ) as span:
            try:
                payload = jwt.decode(
                    token,
                    settings.SECRET_KEY,
                    algorithms=[settings.ALGORITHM],
                )

                span.set_attribute("auth.token.type", "access")
                span.set_attribute("auth.token.outcome", "success")

                return payload

            except jwt.ExpiredSignatureError:
                span.set_attribute("auth.token.outcome", "expired")
                raise HTTPException(
                    status_code=401,
                    detail="Token has expired",
                )

            except jwt.InvalidTokenError:
                span.set_attribute("auth.token.outcome", "invalid")
                raise HTTPException(
                    status_code=401,
                    detail="Invalid token",
                )

            except Exception:
                span.set_attribute("auth.token.outcome", "error")
                raise