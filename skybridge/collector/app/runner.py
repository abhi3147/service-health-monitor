import asyncio
import logging
from collections.abc import Awaitable, Callable

log = logging.getLogger("skybridge.runner")


async def run_periodic(name: str, action: Callable[[], Awaitable[None]], interval: float) -> None:
    while True:
        try:
            await action()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("%s crashed", name)
        await asyncio.sleep(interval)
