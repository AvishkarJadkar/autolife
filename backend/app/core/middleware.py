"""HTTP middleware: request ids + access log, CSRF double-submit protection."""

import logging
import secrets
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.config import Settings
from app.core.logging import request_id_ctx
from app.core.security import constant_time_equals

logger = logging.getLogger("app.http")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        token = request_id_ctx.set(rid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)
        elapsed = (time.perf_counter() - start) * 1000
        request_id_ctx.set(rid)
        logger.info(
            "%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, elapsed
        )
        request_id_ctx.set("-")
        response.headers["X-Request-ID"] = rid
        return response


class CSRFMiddleware(BaseHTTPMiddleware):
    """Double-submit cookie: unsafe requests must echo the CSRF cookie in a header.

    The CSRF cookie is readable by same-origin JS only; a cross-site attacker can make the
    browser send cookies but cannot read the value to put it in the header.
    """

    def __init__(self, app: FastAPI, settings: Settings):
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        cookie_token = request.cookies.get(self.settings.csrf_cookie_name)
        if request.method not in SAFE_METHODS and request.url.path.startswith("/api/"):
            header_token = request.headers.get(self.settings.csrf_header_name)
            if (
                not cookie_token
                or not header_token
                or not constant_time_equals(cookie_token, header_token)
            ):
                return JSONResponse(
                    {
                        "error": {
                            "code": "csrf_failed",
                            "message": "Security check failed. Refresh the page and try again.",
                            "details": None,
                        }
                    },
                    status_code=403,
                )
        response = await call_next(request)
        already_set = any(
            k.lower() == "set-cookie" and v.startswith(f"{self.settings.csrf_cookie_name}=")
            for k, v in response.headers.items()
        )
        if not cookie_token and not already_set:
            set_csrf_cookie(response, secrets.token_urlsafe(32), self.settings)
        return response


def set_csrf_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        settings.csrf_cookie_name,
        token,
        max_age=60 * 60 * 24 * 365,
        httponly=False,
        secure=settings.effective_cookie_secure,
        samesite="lax",
        path="/",
    )
