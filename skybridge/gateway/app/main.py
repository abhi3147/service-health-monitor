import asyncio
import logging
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response

from app import metrics
from app.config import Settings, get_settings
from app.ratelimit import TokenBucketLimiter
from app.routes_v1 import router
from app.upstream import Upstream

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        client = httpx.AsyncClient(timeout=resolved.upstream_timeout, transport=transport)
        app.state.settings = resolved
        app.state.limiter = TokenBucketLimiter(resolved.rate_limit_rps, resolved.rate_limit_burst)
        app.state.collector = Upstream("collector", resolved.collector_url, client)
        app.state.telemetry = Upstream("telemetry", resolved.telemetry_url, client)
        yield
        await client.aclose()

    app = FastAPI(title="SkyBridge Gateway", version="1.0.0", lifespan=lifespan)
    app.include_router(router)

    @app.middleware("http")
    async def observe(request: Request, call_next):
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path = route.path if route else "unmatched"
            metrics.REQUESTS.labels(path, request.method, str(status)).inc()
            metrics.LATENCY.labels(path).observe(time.perf_counter() - started)

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "gateway"}

    @app.get("/ready")
    async def ready(request: Request, response: Response):
        results = await asyncio.gather(
            request.app.state.collector.get("/health"),
            request.app.state.telemetry.get("/health"),
            return_exceptions=True,
        )
        down = [
            name
            for name, result in zip(("collector", "telemetry"), results, strict=True)
            if isinstance(result, Exception)
        ]
        if down:
            response.status_code = 503
            return {"status": "not_ready", "down": down}
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics():
        body, content_type = metrics.render()
        return Response(body, media_type=content_type)

    return app


app = create_app()
