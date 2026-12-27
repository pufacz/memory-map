"""Owner sign-in with GitHub, and protection of every request that writes."""

import base64
import hashlib
import hmac
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from settings import Settings

AUDIENCE = "memory-map-owner"
LIFETIME = timedelta(hours=8)
COOKIE = "__Host-login"
READING = {"GET", "HEAD", "OPTIONS"}
log = logging.getLogger(__name__)


class Login(Protocol):
    def user_id(self, code: str, verifier: str) -> int: ...


class GitHubLogin:
    def __init__(self, settings: Settings):
        self.settings = settings

    def user_id(self, code: str, verifier: str) -> int:
        """Return the numeric ID. GitHub's token is used once and never kept."""
        with httpx.Client(timeout=10, headers={"Accept": "application/json"}) as client:
            answer = client.post(
                "https://github.com/login/oauth/access_token",
                data={
                    "client_id": self.settings.client_id,
                    "client_secret": self.settings.client_secret,
                    "code": code,
                    "code_verifier": verifier,
                    "redirect_uri": f"{self.settings.api_url}/auth/callback",
                },
            )
            token = answer.raise_for_status().json()["access_token"]
            user = client.get(
                "https://api.github.com/user",
                headers={"Authorization": f"Bearer {token}"},
            )
            return int(user.raise_for_status().json()["id"])


def issue(settings: Settings, now: datetime) -> str:
    claims = {"sub": str(settings.owner_id), "aud": AUDIENCE, "exp": now + LIFETIME}
    return jwt.encode(claims, settings.signing_key, "HS256")


def is_owner(settings: Settings, header: str | None) -> bool:
    kind, _, token = (header or "").partition(" ")
    if kind != "Bearer":
        return False
    try:
        claims = jwt.decode(
            token,
            settings.signing_key,
            algorithms=["HS256"],
            audience=AUDIENCE,
            options={"require": ["exp", "aud", "sub"]},
        )
    except jwt.InvalidTokenError:
        return False
    return claims["sub"] == str(settings.owner_id)


def protect(app: FastAPI, settings: Settings, login: Login) -> None:
    @app.middleware("http")
    async def owner_only(request: Request, call_next):
        """New routes are protected too, because the rule looks only at the method."""
        header = request.headers.get("authorization")
        if request.method not in READING and not is_owner(settings, header):
            text = "Sign in as the owner to change the journal"
            return JSONResponse({"detail": text}, 401)
        return await call_next(request)

    # Added last, so it also covers the 401 above.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.origin],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    def redirect(url: str) -> RedirectResponse:
        headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
        return RedirectResponse(url, 303, headers)

    @app.get("/auth/login", include_in_schema=False)
    def start():
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        digest = hashlib.sha256(verifier.encode()).digest()
        query = {
            "client_id": settings.client_id,
            "redirect_uri": f"{settings.api_url}/auth/callback",
            "state": state,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
            "code_challenge_method": "S256",
        }
        answer = redirect(
            "https://github.com/login/oauth/authorize?" + urlencode(query)
        )
        answer.set_cookie(
            COOKIE,
            f"{state}.{verifier}",
            max_age=600,
            secure=True,
            httponly=True,
            samesite="lax",
        )
        return answer

    def outcome(request: Request, code: str, state: str) -> str:
        expected, _, verifier = request.cookies.get(COOKIE, "").partition(".")
        same = hmac.compare_digest(expected.encode(), state.encode())
        if not (code and expected and verifier and same):
            return "signin=failed"
        try:
            user = login.user_id(code, verifier)
        except Exception as error:
            # The error text could contain the code or the secret.
            log.warning("GitHub sign-in failed: %s", type(error).__name__)
            return "signin=failed"
        if user != settings.owner_id:
            return "signin=denied"
        return "token=" + issue(settings, datetime.now(UTC))

    @app.get("/auth/callback", include_in_schema=False)
    def callback(request: Request, code: str = "", state: str = ""):
        answer = redirect(f"{settings.site_url}#{outcome(request, code, state)}")
        answer.delete_cookie(COOKIE, secure=True, httponly=True, samesite="lax")
        return answer
