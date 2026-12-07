import asyncio
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Response

from app import metrics
from app.config import get_settings
from app.context.faa import FaaService
from app.context.weather import WeatherService
from app.failover import ProviderPool
from app.pipeline import Pipeline
from app.providers.registry import build_providers
from app.runner import run_periodic
from app.telemetry_client import TelemetryClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    client = httpx.AsyncClient(
        timeout=settings.request_timeout,
        follow_redirects=True,
        headers={"User-Agent": settings.user_agent},
    )
    pool = ProviderPool(
        build_providers(settings.providers, settings.min_request_gap),
        settings.failure_threshold,
        settings.cooldown_seconds,
    )
    pipeline = Pipeline(settings, pool, TelemetryClient(settings.telemetry_url, client), client)
    weather = WeatherService(settings.airports, settings.weather_stale_after)
    faa = FaaService(settings.airports)
    app.state.settings = settings
    app.state.pipeline = pipeline
    app.state.weather = weather
    app.state.faa = faa

    tasks: list[asyncio.Task] = []
    if settings.polling_enabled:
        tasks.append(asyncio.create_task(pipeline.run()))
        tasks.append(
            asyncio.create_task(run_periodic("weather", lambda: weather.refresh(client), settings.weather_interval))
        )
        tasks.append(asyncio.create_task(run_periodic("faa", lambda: faa.refresh(client), settings.faa_interval)))
    yield
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await client.aclose()


app = FastAPI(title="SkyBridge Collector", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "collector"}


@app.get("/ready")
def ready(response: Response):
    pipeline: Pipeline = app.state.pipeline
    if pipeline.ready():
        return {"status": "ok", "active_provider": pipeline.pool.active}
    response.status_code = 503
    return {"status": "not_ready", "reason": "no successful poll recently", "providers": pipeline.pool.status()}


@app.get("/status")
def status():
    pipeline: Pipeline = app.state.pipeline
    return {
        "active_provider": pipeline.pool.active,
        "providers": pipeline.pool.status(),
        "last_cycle": pipeline.last_cycle,
    }


@app.get("/api/airports")
def airports():
    pipeline: Pipeline = app.state.pipeline
    weather: WeatherService = app.state.weather
    faa: FaaService = app.state.faa
    items = []
    for airport in app.state.settings.airports:
        items.append(
            {
                "icao": airport.icao,
                "iata": airport.iata,
                "name": airport.name,
                "lat": airport.lat,
                "lon": airport.lon,
                "radius_nm": airport.radius_nm,
                "last_cycle": pipeline.last_cycle.get(airport.icao),
                "weather": weather.get(airport.icao),
                "faa": faa.get(airport),
            }
        )
    return {"airports": items}


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    body, content_type = metrics.render()
    return Response(body, media_type=content_type)
