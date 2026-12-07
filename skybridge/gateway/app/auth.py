import hmac

from fastapi import HTTPException, Request

from app import metrics


def authenticate(request: Request) -> str:
    supplied = request.headers.get("x-api-key")
    if not supplied:
        metrics.AUTH_FAILURES.labels("missing").inc()
        raise HTTPException(status_code=401, detail="missing API key")
    client = None
    for key, name in request.app.state.settings.api_keys.items():
        if hmac.compare_digest(key.encode(), supplied.encode()):
            client = name
    if client is None:
        metrics.AUTH_FAILURES.labels("invalid").inc()
        raise HTTPException(status_code=401, detail="invalid API key")
    allowed, retry_after = request.app.state.limiter.allow(client)
    if not allowed:
        metrics.RATE_LIMITED.labels(client).inc()
        raise HTTPException(
            status_code=429,
            detail="rate limit exceeded",
            headers={"Retry-After": str(max(1, int(retry_after) + 1))},
        )
    request.state.client = client
    return client
