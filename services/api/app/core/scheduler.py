import asyncio
import logging
import time
from datetime import timedelta

from sqlalchemy import delete, select

from app.config import Settings
from app.core.checker import run_check
from app.db import session_scope
from app.models import CheckResult, Service, utcnow

log = logging.getLogger("healthmon.scheduler")


class Scheduler:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._last_run: dict[int, float] = {}
        self._tasks: set[asyncio.Task] = set()
        self._inflight: set[int] = set()
        self._loop_task: asyncio.Task | None = None
        self._last_purge = 0.0

    async def start(self) -> None:
        self._loop_task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._loop_task:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
        for task in list(self._tasks):
            task.cancel()

    async def _loop(self) -> None:
        while True:
            try:
                self._tick()
                self._purge()
            except Exception:
                log.exception("scheduler tick failed")
            await asyncio.sleep(1)

    def _tick(self) -> None:
        now = time.monotonic()
        with session_scope() as db:
            services = db.execute(select(Service.id, Service.interval_seconds).where(Service.enabled.is_(True))).all()
        for service_id, interval in services:
            if service_id in self._inflight:
                continue
            if now - self._last_run.get(service_id, float("-inf")) >= interval:
                self._last_run[service_id] = now
                self._inflight.add(service_id)
                task = asyncio.create_task(self._run(service_id))
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)

    async def _run(self, service_id: int) -> None:
        try:
            await run_check(service_id, self.settings)
        except Exception:
            log.exception("check failed for service %s", service_id)
        finally:
            self._inflight.discard(service_id)

    def _purge(self) -> None:
        if time.monotonic() - self._last_purge < 3600:
            return
        self._last_purge = time.monotonic()
        cutoff = utcnow() - timedelta(days=self.settings.retention_days)
        with session_scope() as db:
            db.execute(delete(CheckResult).where(CheckResult.checked_at < cutoff))
