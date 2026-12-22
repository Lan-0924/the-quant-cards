"""FastAPI application factory.

Run (development)::

    uvicorn studio.main:app --reload --port 8800

Production: see docs/operations/DEPLOYMENT_BACKEND.md (single uvicorn worker, separate
``python -m studio.worker`` process, ``alembic upgrade head`` before start).
"""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import __version__
from .config import get_settings
from .errors import PayloadTooLarge, StudioError
from .logging_setup import configure_logging

log = logging.getLogger("studio.api")


class BodySizeLimitMiddleware:
    """Reject request bodies larger than ``max_bytes`` (checks header and streamed size)."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                if int(declared) > self.max_bytes:
                    await _send_error(send, PayloadTooLarge("request body too large"))
                    return
            except ValueError:
                pass

        received = 0
        too_large = False

        async def limited_receive() -> Message:
            nonlocal received, too_large
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    too_large = True
                    raise PayloadTooLarge("request body too large")
            return message

        try:
            await self.app(scope, limited_receive, send)
        except PayloadTooLarge as exc:
            if too_large:
                await _send_error(send, exc)
            else:  # pragma: no cover
                raise


async def _send_error(send: Send, exc: StudioError) -> None:
    import json

    body = json.dumps(exc.to_payload()).encode()
    await send(
        {
            "type": "http.response.start",
            "status": exc.status_code,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    from .api import router as api_router
    from .api.health import router as health_router

    # The OpenAPI UI is for development; production never serves it.
    docs = settings.enable_docs and settings.env != "production"
    app = FastAPI(
        title="QuantCard Alpha Research Studio API",
        version=__version__,
        description=(
            "Expression validation, simulation and research management on QuantCard's "
            "Binance USDT-M perpetuals dataset. All /api/v1 routes require the proxy key "
            "(X-API-Key); user routes also require X-Studio-Identity."
        ),
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
    )

    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["content-type", "x-api-key", "x-studio-identity"],
        )

    @app.middleware("http")
    async def request_context(request: Request, call_next):  # noqa: ANN001, ANN202
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        log.info(
            "%s %s -> %s (%.1f ms) rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - started) * 1000,
            request_id,
        )
        return response

    @app.exception_handler(StudioError)
    async def _studio_error(_request: Request, exc: StudioError) -> JSONResponse:
        return JSONResponse(exc.to_payload(), status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        problems = []
        for err in exc.errors():
            loc = ".".join(str(p) for p in err.get("loc", ()) if p != "body")
            problems.append({"field": loc, "message": err.get("msg", "invalid value")})
        first = problems[0] if problems else {"field": "", "message": "invalid request"}
        message = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
        return JSONResponse(
            {"error": {"code": "invalid_request", "message": message, "details": {"problems": problems}}},
            status_code=422,
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error rid=%s", getattr(request.state, "request_id", "-"))
        return JSONResponse(
            {"error": {"code": "internal_error", "message": "internal server error"}},
            status_code=500,
        )

    from .api.deps import require_proxy

    app.include_router(health_router)
    app.include_router(api_router, prefix="/api/v1", dependencies=[Depends(require_proxy)])
    return app


app = create_app()
