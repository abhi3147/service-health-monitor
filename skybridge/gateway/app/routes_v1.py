import asyncio
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app import metrics
from app.auth import authenticate

router = APIRouter(prefix="/v1", dependencies=[Depends(authenticate)])

ICAO = re.compile(r"^[A-Za-z]{4}$")


def _icao(value: str) -> str:
    if not ICAO.match(value):
        raise HTTPException(status_code=422, detail="ICAO code must be 4 letters")
    return value.upper()


@router.get("/airports")
async def list_airports(request: Request):
    data = await request.app.state.collector.get("/api/airports")
    return {"airports": data.get("airports", [])}


@router.get("/airports/{icao}/aircraft")
async def airport_aircraft(request: Request, icao: str, limit: int = Query(100, ge=1, le=500)):
    return await request.app.state.telemetry.get("/aircraft", {"airport": _icao(icao), "limit": limit})


@router.get("/airports/{icao}/events")
async def airport_events(
    request: Request,
    icao: str,
    limit: int = Query(100, ge=1, le=500),
    since: float | None = Query(None, ge=0),
):
    params = {"airport": _icao(icao), "limit": limit}
    if since is not None:
        params["since"] = since
    return await request.app.state.telemetry.get("/events", params)


@router.get("/airports/{icao}/summary")
async def airport_summary(request: Request, icao: str):
    code = _icao(icao)
    collector, telemetry = await asyncio.gather(
        request.app.state.collector.get("/api/airports"),
        request.app.state.telemetry.get("/summary"),
        return_exceptions=True,
    )
    if isinstance(collector, Exception) and isinstance(telemetry, Exception):
        raise HTTPException(status_code=502, detail="all upstreams unavailable")

    context = None
    traffic = None
    missing = []
    if isinstance(collector, Exception):
        missing.append("collector")
    else:
        context = next((a for a in collector.get("airports", []) if a.get("icao") == code), None)
        if context is None:
            raise HTTPException(status_code=404, detail="unknown airport")
    if isinstance(telemetry, Exception):
        missing.append("telemetry")
    else:
        traffic = next((a for a in telemetry.get("airports", []) if a.get("icao") == code), None)
    for name in missing:
        metrics.DEGRADED.labels(name).inc()

    return {
        "icao": code,
        "degraded": bool(missing),
        "missing": missing,
        "traffic": traffic,
        "airport": ({k: context[k] for k in ("icao", "iata", "name", "lat", "lon")} if context else None),
        "weather": context.get("weather") if context else None,
        "delays": context.get("faa") if context else None,
        "ingest": context.get("last_cycle") if context else None,
    }


@router.get("/status")
async def pipeline_status(request: Request):
    return await request.app.state.collector.get("/status")
