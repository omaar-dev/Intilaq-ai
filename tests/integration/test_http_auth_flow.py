"""
Integration test: full real HTTP round trip through the actual FastAPI
app (real middleware, real DI, real cookie-based auth) --
login -> protected write -> refresh-token -> logout -- against real
Postgres + real Redis. Unit tests mock AuthenticationMiddleware's
decode step and the service collaborators separately; this is the only
place that proves the cookie set by /login is the one the middleware
actually accepts, end to end.
"""
import uuid

import pytest
from sqlalchemy import text

from backend.utils.password_utils import get_password_hash


PLAINTEXT_PASSWORD = "integration-test-password-123"


@pytest.fixture
async def verified_user(db_session):
    # A real, real-schema cv_auth.users row with a real bcrypt hash --
    # not a mock -- so /login's verify_password() call is exercised for
    # real, and so is AuthenticationMiddleware's JWT decode downstream.
    suffix = uuid.uuid4().hex[:8]
    email = f"integration-http-{suffix}@example.com"
    result = await db_session.execute(
        text(
            "INSERT INTO cv_auth.users "
            "(username, email, hashed_password, is_verified) "
            "VALUES (:username, :email, :hashed_password, 1) "
            "RETURNING id"
        ),
        {
            "username": f"integration-http-{suffix}",
            "email": email,
            "hashed_password": get_password_hash(PLAINTEXT_PASSWORD),
        },
    )
    user_id = result.scalar_one()
    await db_session.commit()

    try:
        yield {"id": user_id, "email": email, "password": PLAINTEXT_PASSWORD}
    finally:
        await db_session.execute(
            text("DELETE FROM cv.header WHERE user_id = :id"), {"id": user_id}
        )
        await db_session.execute(
            text("DELETE FROM cv_auth.users WHERE id = :id"), {"id": user_id}
        )
        await db_session.commit()


@pytest.fixture
async def header_for(db_session, verified_user):
    # /api/skills-languages/ (the protected write used below) requires
    # an existing cv.header row for the authenticated user.
    result = await db_session.execute(
        text(
            "INSERT INTO cv.header "
            "(full_name, job_title, email, years_of_experience, user_id) "
            "VALUES (:full_name, :job_title, :email, 1, :user_id) "
            "RETURNING id"
        ),
        {
            "full_name": "Integration HTTP User",
            "job_title": "Engineer",
            "email": verified_user["email"],
            "user_id": verified_user["id"],
        },
    )
    header_id = result.scalar_one()
    await db_session.commit()
    try:
        yield header_id
    finally:
        await db_session.execute(
            text("DELETE FROM cv.skills_languages WHERE header_id = :id"),
            {"id": header_id},
        )
        await db_session.execute(
            text("DELETE FROM cv.header WHERE id = :id"), {"id": header_id}
        )
        await db_session.commit()


class HttpAuthRoundTripTests:
    async def test_login_then_protected_write(
        self, client, verified_user, header_for
    ):
        # /login -- real password verification, real access/refresh
        # JWTs minted, real refresh token stored in Redis, both set as
        # real httponly+secure cookies on the response. httpx's client
        # is given an https:// base_url specifically so its real cookie
        # jar actually honors (not silently drops) the Secure attribute,
        # same as a real browser would.
        login_response = await client.post(
            "/api/auth/login/",
            json={
                "email": verified_user["email"],
                "password": verified_user["password"],
            },
        )
        assert login_response.status_code == 200
        assert "access_token" in login_response.cookies
        assert "refresh_token" in login_response.cookies

        # A protected write relying on the client's cookie jar (not a
        # manually-forwarded header) -- proves AuthenticationMiddleware
        # really decodes the real cookie set above and populates
        # request.state.user from the real JWT, not a mock.
        create_response = await client.post(
            "/api/skills-languages/",
            json={
                "skills": "Python, SQL",
                "languages": "English",
                "level": "Fluent",
            },
        )
        assert create_response.status_code == 201
        assert create_response.json()["data"]["header_id"] == header_for

    async def test_login_rejects_wrong_password(self, client, verified_user):
        response = await client.post(
            "/api/auth/login/",
            json={
                "email": verified_user["email"],
                "password": "definitely-wrong",
            },
        )
        assert response.status_code == 401
        assert "access_token" not in response.cookies

    async def test_protected_route_rejects_a_request_with_no_cookie(self, client):
        response = await client.post(
            "/api/skills-languages/",
            json={"skills": "Python", "languages": "English", "level": "Fluent"},
        )
        assert response.status_code == 401

    async def test_refresh_rejects_a_tampered_refresh_token(self, client):
        response = await client.post(
            "/api/auth/refresh-token/",
            cookies={"refresh_token": "not-a-real-jwt"},
        )
        assert response.status_code == 401


class RefreshAndLogoutCookieBugTests:
    @pytest.mark.xfail(
        strict=True,
        reason=(
            "BUG: AuthService.refresh_token() calls "
            "response.set_cookie('access_token', ...) on the DI-injected "
            "`response: Response` route parameter, then does "
            "`return success_response(...)`. success_response() builds "
            "and returns a brand-new JSONResponse -- FastAPI sends THAT "
            "object to the client, not the injected `response` whose "
            "cookie was mutated, so the Set-Cookie header is silently "
            "dropped. Confirmed directly: /refresh-token returns 200 "
            "but the real HTTP response carries no access_token cookie "
            "at all. Contrast with AuthService.login(), which works "
            "because it does `response = success_response(...)` first "
            "and calls .set_cookie() on THAT reassigned object. Fix: "
            "mutate the object success_response() returns (or have "
            "refresh_token() build its own JSONResponse and set cookies "
            "on it), not the unused injected parameter."
        ),
    )
    async def test_refresh_actually_sets_a_new_access_token_cookie(
        self, client, verified_user
    ):
        login_response = await client.post(
            "/api/auth/login/",
            json={
                "email": verified_user["email"],
                "password": verified_user["password"],
            },
        )
        assert login_response.status_code == 200

        refresh_response = await client.post(
            "/api/auth/refresh-token/",
            cookies={"refresh_token": login_response.cookies["refresh_token"]},
        )

        assert refresh_response.status_code == 200
        assert "access_token" in refresh_response.cookies

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "BUG: same root cause as refresh_token() above -- "
            "AuthService.logout() calls response.delete_cookie(...) "
            "(x2) on the DI-injected `response: Response` parameter, "
            "then `return success_response(...)`, which builds an "
            "unrelated JSONResponse FastAPI actually sends. The "
            "delete_cookie calls have no effect on the real HTTP "
            "response: no Set-Cookie headers clearing access_token/"
            "refresh_token are ever sent, so a browser keeps both "
            "cookies after 'logging out'."
        ),
    )
    async def test_logout_actually_clears_both_cookies(self, client, verified_user):
        login_response = await client.post(
            "/api/auth/login/",
            json={
                "email": verified_user["email"],
                "password": verified_user["password"],
            },
        )
        assert login_response.status_code == 200

        logout_response = await client.post(
            "/api/auth/logout/",
            cookies={"refresh_token": login_response.cookies["refresh_token"]},
        )

        assert logout_response.status_code == 200
        set_cookie_headers = logout_response.headers.get_list("set-cookie")
        assert any(
            header.startswith("access_token=") and "Max-Age=0" in header
            for header in set_cookie_headers
        )
        assert any(
            header.startswith("refresh_token=") and "Max-Age=0" in header
            for header in set_cookie_headers
        )
