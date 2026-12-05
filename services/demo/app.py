import asyncio
import os
import random
from collections import deque

from fastapi import FastAPI, HTTPException, Request

app = FastAPI(title="Demo target and webhook sink")

state = {"down": False, "fail_rate": float(os.getenv("FAIL_RATE", "0.08"))}
received: deque = deque(maxlen=100)


@app.get("/ok")
def ok():
    return {"status": "ok"}


@app.get("/flaky")
def flaky():
    if random.random() < state["fail_rate"]:
        raise HTTPException(500, "random failure")
    return {"status": "ok"}


@app.get("/slow")
async def slow():
    await asyncio.sleep(random.uniform(0.3, 1.8))
    return {"status": "ok"}


@app.get("/down")
def down():
    if state["down"]:
        raise HTTPException(503, "switched off")
    return {"status": "ok"}


@app.post("/admin/down")
def set_down(on: bool = True):
    state["down"] = on
    return state


@app.post("/admin/fail-rate")
def set_fail_rate(rate: float):
    state["fail_rate"] = max(0.0, min(1.0, rate))
    return state


@app.post("/hook")
async def hook(request: Request):
    received.appendleft(await request.json())
    return {"received": True}


@app.get("/hook")
def list_hooks():
    return list(received)
