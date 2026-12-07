import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.core import lambda_probe, metrics
from app.core.scheduler import Scheduler
from app.core.seed import seed_demo, seed_from_file
from app.db import dispose_db, init_db
from app.routers import incidents, services, slo, status

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    init_db(settings.database_url)
    if settings.seed_demo:
        seed_demo(settings.demo_base_url)
    if settings.services_file:
        for path in filter(None, (item.strip() for item in settings.services_file.split(","))):
            seed_from_file(path)
    scheduler = None
    if settings.probe_mode in ("auto", "lambda"):
        asyncio.create_task(asyncio.to_thread(lambda_probe.deploy_with_retry, settings))
    if settings.scheduler_enabled:
        scheduler = Scheduler(settings)
        await scheduler.start()
    yield
    if scheduler:
        await scheduler.stop()
    dispose_db()


app = FastAPI(title="Service Health Monitor", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])
app.include_router(services.router)
app.include_router(incidents.router)
app.include_router(slo.router)
app.include_router(status.router)


@app.get("/healthz", tags=["meta"])
def healthz():
    return {"status": "ok", "lambda_probe": lambda_probe.is_ready()}


@app.get("/metrics", tags=["meta"], include_in_schema=False)
def prometheus_metrics():
    body, content_type = metrics.render()
    return Response(body, media_type=content_type)
