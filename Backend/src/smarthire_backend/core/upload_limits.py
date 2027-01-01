"""Pre-parse request-size protection for API requests and resume uploads."""

from __future__ import annotations

import tempfile

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class ApiRequestBodyLimitMiddleware:
    """Bound and disk-spool API bodies before FastAPI parses them."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_body_size: int,
        max_resume_body_size: int,
    ) -> None:
        self.app = app
        self.max_body_size = max_body_size
        self.max_resume_body_size = max_resume_body_size

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        method = scope.get("method", "")
        if scope["type"] != "http" or not path.startswith("/api/"):
            await self.app(scope, receive, send)
            return

        is_resume_upload = method == "POST" and path == "/api/resumes/upload"
        body_limit = self.max_resume_body_size if is_resume_upload else self.max_body_size

        content_length = Headers(scope=scope).get("content-length")
        try:
            declared_length = int(content_length) if content_length is not None else None
        except ValueError:
            declared_length = None
        if declared_length is not None and declared_length > body_limit:
            await self._too_large(scope, receive, send, is_resume_upload=is_resume_upload)
            return

        # TemporaryFile is disk-backed, so the raw multipart body is never
        # accumulated in a Python bytes object before form parsing.
        with tempfile.TemporaryFile(mode="w+b") as buffered_body:
            total_size = 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                if message["type"] != "http.request":
                    continue
                chunk = message.get("body", b"")
                total_size += len(chunk)
                if total_size > body_limit:
                    await self._too_large(scope, receive, send, is_resume_upload=is_resume_upload)
                    return
                buffered_body.write(chunk)
                if not message.get("more_body", False):
                    break

            buffered_body.seek(0)
            replayed_size = 0

            async def replay_body() -> Message:
                nonlocal replayed_size
                chunk = buffered_body.read(64 * 1024)
                if chunk:
                    replayed_size += len(chunk)
                    return {
                        "type": "http.request",
                        "body": chunk,
                        "more_body": replayed_size < total_size,
                    }
                # Give Starlette its normal disconnect signal once the body is replayed.
                return await receive()

            await self.app(scope, replay_body, send)

    @staticmethod
    async def _too_large(
        scope: Scope,
        receive: Receive,
        send: Send,
        *,
        is_resume_upload: bool,
    ) -> None:
        response = JSONResponse(
            status_code=413,
            content={
                "detail": (
                    "The resume exceeds the 10 MB upload limit."
                    if is_resume_upload
                    else "Request body is too large."
                )
            },
        )
        await response(scope, receive, send)
