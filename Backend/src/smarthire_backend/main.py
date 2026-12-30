import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.requests import Request

from smarthire_backend.api.router import api_router
from smarthire_backend.core.config import Settings, get_settings
from smarthire_backend.core.upload_limits import ResumeRequestBodyLimitMiddleware
from smarthire_backend.services.resume_upload import MAX_RESUME_REQUEST_BODY_BYTES
from smarthire_backend.services.resume_management import run_resume_file_reconciliation

logger = logging.getLogger(__name__)
_RESUME_CLEANUP_INTERVAL_SECONDS = 60


async def _resume_cleanup_worker() -> None:
    """Retry durable resume quarantine cleanup while the app is running."""
    while True:
        try:
            await asyncio.to_thread(run_resume_file_reconciliation)
        except Exception:
            logger.error("Resume cleanup reconciliation pass failed.")
        await asyncio.sleep(_RESUME_CLEANUP_INTERVAL_SECONDS)


@asynccontextmanager
async def _application_lifespan(_application: FastAPI):
    cleanup_task = asyncio.create_task(_resume_cleanup_worker())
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
        lifespan=_application_lifespan,
    )
    application.add_middleware(
        ResumeRequestBodyLimitMiddleware,
        max_body_size=MAX_RESUME_REQUEST_BODY_BYTES,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )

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
