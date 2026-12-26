import logging
import math
import sqlite3
import time
from collections import OrderedDict, deque
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi.exceptions import RequestValidationError
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response

logger = logging.getLogger("chainreaction")
CODES = {
    400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED", 409: "CONFLICT", 413: "BODY_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE", 422: "VALIDATION_ERROR", 429: "RATE_LIMITED",
    500: "INTERNAL_ERROR", 503: "SERVICE_UNAVAILABLE",
}
METHODS = {"GET", "HEAD", "POST", "PATCH", "DELETE", "OPTIONS"}
HEADERS = {"content-type", "accept", "last-event-id"}


def error(scope, status, message, details=None, headers=None):
    return JSONResponse({"error": {
        "code": CODES.get(status, "HTTP_ERROR"), "message": message,
        "details": details or [], "request_id": scope["state"]["request_id"],
    }}, status_code=status, headers=headers)


async def http_error(request, exc):
    return error(request.scope, exc.status_code, exc.detail, headers=exc.headers)


async def invalid_request(request, exc: RequestValidationError):
    details = []
    for issue in exc.errors()[:20]:
        location = issue["loc"]
        if issue["type"] == "extra_forbidden":
            location = location[:-1]  # Unknown keys can themselves contain sensitive data.
        details.append({"field": ".".join(map(str, location)), "reason": issue["type"]})
    return error(request.scope, 422, "Invalid request", details)


class Limits:
    """Bounded sliding windows, accessed on the single Uvicorn event loop."""
    def __init__(self):
        self.windows = OrderedDict()

    def retry_after(self, key, maximum):
        now = time.monotonic()
        window = self.windows.setdefault(key, deque())
        self.windows.move_to_end(key)
        if len(self.windows) > 4096:
            self.windows.popitem(last=False)
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= maximum:
            return max(1, math.ceil(window[0] + 60 - now))
        window.append(now)
        return 0


def check_request(scope, headers, settings):
    method = scope["method"]
    origin = headers.get("origin")
    host = headers.get("host", "").lower()
    if host != urlsplit(settings.app_origin).netloc.lower():
        raise HTTPException(400, "Invalid host")
    if len(headers.getlist("origin")) > 1 or (origin is not None and origin not in settings.origins):
        raise HTTPException(403, "Untrusted origin")
    if method not in ("GET", "HEAD", "OPTIONS"):
        if not origin and headers.get("sec-fetch-site") in ("cross-site", "same-site"):
            raise HTTPException(403, "Untrusted request")
        if settings.production and not origin and "cookie" in headers:
            raise HTTPException(403, "Origin required for session requests")
    length = headers.get("content-length", "0")
    if not length.isascii() or not length.isdecimal() or len(length) > 18:
        raise HTTPException(400, "Invalid content length")
    if int(length) > settings.max_body_bytes:
        raise HTTPException(413, "Request body too large")
    if method in ("POST", "PATCH", "DELETE") and (int(length) or "transfer-encoding" in headers):
        if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            raise HTTPException(415, "Expected application/json")
    ip = scope["client"][0] if scope.get("client") else "unknown"
    limits = scope["app"].state.limits
    retry = limits.retry_after(("api", ip), settings.requests_per_minute)
    if not retry and method == "POST" and scope["path"].startswith("/api/v1/auth/"):
        retry = limits.retry_after(("auth", ip), settings.auth_per_minute)
    if retry:
        raise HTTPException(429, "Too many requests", headers={"Retry-After": str(retry)})
    if method == "OPTIONS" and "access-control-request-method" in headers:
        requested = {x.strip().lower() for x in headers.get("access-control-request-headers", "").split(",") if x}
        if not origin or headers["access-control-request-method"] not in METHODS or not requested <= HEADERS:
            raise HTTPException(403, "CORS preflight denied")
        return Response(status_code=204, headers={
            "Access-Control-Allow-Methods": ", ".join(sorted(METHODS)),
            "Access-Control-Allow-Headers": ", ".join(sorted(HEADERS)),
            "Access-Control-Max-Age": "600",
        })


class Security:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        settings = scope["app"].state.settings
        request_id = scope.setdefault("state", {})["request_id"] = uuid4().hex
        headers = Headers(scope=scope)
        started = time.monotonic()
        status = None
        response = None
        size = 0

        async def limited_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > settings.max_body_bytes:
                raise HTTPException(413, "Request body too large")
            return message

        async def secure_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                out = MutableHeaders(scope=message)
                out.update({
                    "X-Request-ID": request_id, "X-Content-Type-Options": "nosniff",
                    "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                    "Cache-Control": "no-store", "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                })
                if scope["path"].startswith("/api/"):
                    out["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
                if settings.production:
                    out["Strict-Transport-Security"] = "max-age=31536000"
                out.add_vary_header("Origin")
                if headers.get("origin") in settings.origins:
                    out["Access-Control-Allow-Origin"] = headers["origin"]
                    out["Access-Control-Allow-Credentials"] = "true"
                    out["Access-Control-Expose-Headers"] = "X-Request-ID, Retry-After"
            await send(message)

        try:
            response = check_request(scope, headers, settings)
            if response is None:
                return await self.app(scope, limited_receive, secure_send)
        except HTTPException as exc:
            response = error(scope, exc.status_code, exc.detail, headers=exc.headers)
        except Exception as exc:
            logger.error("request_id=%s exception=%s", request_id, type(exc).__name__)
            if status is not None:
                raise
            if isinstance(exc, sqlite3.OperationalError) and getattr(exc, "sqlite_errorcode", None) in (
                sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED
            ):
                response = error(scope, 503, "Database busy", headers={"Retry-After": "1"})
            else:
                response = error(scope, 500, "Internal server error")
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            logger.info("request_id=%s method=%s route=%s status=%s duration_ms=%.1f",
                        request_id, scope["method"], route, status or (response.status_code if response else 499),
                        (time.monotonic() - started) * 1000)
        await response(scope, receive, secure_send)
