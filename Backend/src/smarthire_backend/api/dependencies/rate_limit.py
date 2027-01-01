"""Shared helpers for endpoint rate limits and safe client identification."""

import ipaddress
import math

from fastapi import HTTPException, Request, status


_RATE_LIMIT_DETAIL = "Too many requests. Please try again later."


def client_ip_identifier(request: Request) -> str:
    """Use only the ASGI peer address, never untrusted forwarded headers."""
    client = request.client
    if client is None or not client.host:
        return "unknown-client"
    try:
        return ipaddress.ip_address(client.host).compressed
    except ValueError:
        return "unknown-client"


def enforce_rate_limit(
    request: Request,
    *,
    scope: str,
    identifier: str,
    limit: int,
    window_seconds: int,
) -> None:
    """Consume one attempt and raise a generic 429 when its window is full."""
    limiter = request.app.state.rate_limiter
    decision = limiter.consume(
        scope=scope,
        identifier=identifier,
        limit=limit,
        window_seconds=window_seconds,
    )
    if not decision.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=_RATE_LIMIT_DETAIL,
            headers={"Retry-After": str(max(1, math.ceil(decision.retry_after_seconds)))},
        )
