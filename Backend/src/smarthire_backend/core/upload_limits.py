"""Pre-parse request-size protection for resume multipart uploads."""

from __future__ import annotations

import tempfile

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class ResumeRequestBodyLimitMiddleware:
    """Bound and spool the raw upload body before FastAPI parses its form."""

    def __init__(self, app: ASGIApp, *, max_body_size: int) -> None:
        self.app = app
        self.max_body_size = max_body_size

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or scope.get("path") != "/api/resumes/upload"
        ):
            await self.app(scope, receive, send)
            return

        content_length = Headers(scope=scope).get("content-length")
        try:
            declared_length = int(content_length) if content_length is not None else None
        except ValueError:
            declared_length = None
        if declared_length is not None and declared_length > self.max_body_size:
            await self._too_large(scope, receive, send)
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
                if total_size > self.max_body_size:
                    await self._too_large(scope, receive, send)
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
    async def _too_large(scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content={"detail": "The resume exceeds the 10 MB upload limit."},
        )
        await response(scope, receive, send)
