import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from smarthire_backend.api.router import api_router
from smarthire_backend.core.config import Settings, get_settings
from smarthire_backend.core.rate_limiter import RateLimiter
from smarthire_backend.core.upload_limits import ApiRequestBodyLimitMiddleware
from smarthire_backend.services.resume_upload import (
    MAX_RESUME_REQUEST_BODY_BYTES,
    cleanup_stale_resume_staging_files,
)
from smarthire_backend.services.resume_management import run_resume_file_reconciliation

logger = logging.getLogger(__name__)
_RESUME_CLEANUP_INTERVAL_SECONDS = 60


class SecurityHeadersMiddleware:
    """Apply response headers appropriate to API and documentation responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                existing = {name.lower() for name, _ in headers}

                def add_if_missing(name: bytes, value: bytes) -> None:
                    if name not in existing:
                        headers.append((name, value))
                        existing.add(name)

                add_if_missing(b"x-content-type-options", b"nosniff")
                if path.startswith("/api/"):
                    add_if_missing(b"cache-control", b"no-store")
                if path in {"/docs", "/redoc", "/docs/oauth2-redirect"}:
                    add_if_missing(b"referrer-policy", b"no-referrer")
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


async def _resume_cleanup_worker(stale_staging_age_seconds: int) -> None:
    """Reconcile deletion tombstones and abandoned stages on the existing worker."""
    while True:
        try:
            await asyncio.to_thread(run_resume_file_reconciliation)
        except Exception:
            logger.error("Resume cleanup reconciliation pass failed.")
        try:
            await asyncio.to_thread(
                cleanup_stale_resume_staging_files,
                stale_after_seconds=stale_staging_age_seconds,
            )
        except Exception:
            logger.error("Resume staging cleanup pass failed.")
        await asyncio.sleep(_RESUME_CLEANUP_INTERVAL_SECONDS)


@asynccontextmanager
async def _application_lifespan(_application: FastAPI):
    cleanup_task = asyncio.create_task(
        _resume_cleanup_worker(
            _application.state.settings.resume_staging_ttl_seconds
        )
    )
    try:
        yield
    finally:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API application with explicit settings when provided."""
    active_settings = settings or get_settings()
    application = FastAPI(
        title="SmartHire API",
        description="Backend foundation for the SmartHire application.",
        version="0.1.0",
        docs_url="/docs" if active_settings.api_docs_enabled else None,
        redoc_url="/redoc" if active_settings.api_docs_enabled else None,
        openapi_url="/openapi.json" if active_settings.api_docs_enabled else None,
        lifespan=_application_lifespan,
    )
    application.state.settings = active_settings
    application.state.rate_limiter = RateLimiter(
        max_entries=active_settings.rate_limit_max_entries
    )
    application.add_middleware(
        ApiRequestBodyLimitMiddleware,
        max_body_size=active_settings.api_request_body_limit_bytes,
        max_resume_body_size=MAX_RESUME_REQUEST_BODY_BYTES,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )
    # Added last so it wraps CORS and the body-limit middleware, including 413s.
    application.add_middleware(SecurityHeadersMiddleware)

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        """Avoid echoing submitted passwords in validation responses."""
        del request
        safe_errors = []
        for detail in error.errors():
            safe_detail = dict(detail)
            location = safe_detail.get("loc", ())
            if "password" in location:
                safe_detail.pop("input", None)
            safe_errors.append(safe_detail)
        return JSONResponse(
            status_code=422,
            content={"detail": jsonable_encoder(safe_errors)},
        )

    application.include_router(api_router)
    return application


app = create_app()
