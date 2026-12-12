"""Optional API-key authentication middleware."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from backend.config import get_settings
import os
import secrets
import base64

_PUBLIC_PATHS = frozenset({"/health", "/docs", "/openapi.json", "/redoc"})


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Require ``X-API-Key`` header when ``API_KEY`` is configured."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = get_settings()
        if os.getenv("CART_PRIVATE") == "1" and request.url.path != "/health":
            key = settings.api_key
            if not key or len(key) < 24:
                return JSONResponse({"detail":"Private service needs a configured API key"}, status_code=503)
            auth = "Basic " + base64.b64encode(("operator:" + key).encode()).decode()
            direct = secrets.compare_digest(request.headers.get("X-API-Key","").encode(),key.encode())
            if not direct and not secrets.compare_digest(request.headers.get("Authorization","").encode(), auth.encode()):
                return JSONResponse({"detail":"Sign in required"},status_code=401,
                    headers={"WWW-Authenticate":'Basic realm="Cart Rescue", charset="UTF-8"'})
            if request.method not in {"GET","HEAD"} and not direct:
                if request.headers.get("sec-fetch-site") != "same-origin" or request.headers.get("content-type","").split(";")[0] != "application/json":
                    return JSONResponse({"detail":"Same-origin JSON required"},status_code=403)
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response
        if not settings.api_key:
            return await call_next(request)

        path = request.url.path
        if path in _PUBLIC_PATHS or path.startswith("/assets") or not path.startswith("/api"):
            return await call_next(request)

        provided = request.headers.get("X-API-Key")
        if provided != settings.api_key:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or missing API key.", "error_code": "UNAUTHORIZED"},
            )

        return await call_next(request)
