import asyncio
import io
import json
import logging
import threading
import time
import zipfile
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import Settings
from app.models import Service

log = logging.getLogger("healthmon.lambda")

_ready = threading.Event()
_deploying = threading.Lock()


def is_ready() -> bool:
    return _ready.is_set()


def _client(settings: Settings, read_timeout: float = 60):
    return boto3.client(
        "lambda",
        endpoint_url=settings.aws_endpoint_url,
        region_name=settings.aws_region,
        aws_access_key_id="test",
        aws_secret_access_key="test",
        config=Config(retries={"max_attempts": 1}, connect_timeout=3, read_timeout=read_timeout),
    )


def _zip_source(path: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(Path(path), "handler.py")
    return buffer.getvalue()


def deploy(settings: Settings) -> None:
    client = _client(settings)
    code = _zip_source(settings.lambda_source)
    name = settings.lambda_function_name
    try:
        client.get_function(FunctionName=name)
        client.update_function_code(FunctionName=name, ZipFile=code)
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        client.create_function(
            FunctionName=name,
            Runtime="python3.12",
            Role="arn:aws:iam::000000000000:role/lambda-role",
            Handler="handler.handler",
            Code={"ZipFile": code},
            Timeout=settings.lambda_timeout,
            MemorySize=128,
        )
    client.get_waiter("function_active_v2").wait(FunctionName=name, WaiterConfig={"Delay": 2, "MaxAttempts": 30})
    _ready.set()
    log.info("lambda probe %s deployed", name)


def deploy_with_retry(settings: Settings, attempts: int = 40, delay: float = 3.0) -> bool:
    if not _deploying.acquire(blocking=False):
        return False
    try:
        for attempt in range(1, attempts + 1):
            try:
                deploy(settings)
                return True
            except Exception as exc:
                log.info("lambda deploy attempt %d/%d failed: %s", attempt, attempts, exc)
                time.sleep(delay)
        return False
    finally:
        _deploying.release()


def mark_unavailable(settings: Settings) -> None:
    _ready.clear()
    threading.Thread(target=deploy_with_retry, args=(settings,), daemon=True).start()


def _invoke(service: Service, settings: Settings) -> dict:
    client = _client(settings, read_timeout=service.timeout_seconds + 15)
    payload = {"url": service.url, "method": service.method, "timeout": service.timeout_seconds}
    response = client.invoke(FunctionName=settings.lambda_function_name, Payload=json.dumps(payload).encode())
    body = json.loads(response["Payload"].read() or b"{}")
    if response.get("FunctionError"):
        raise RuntimeError(f"function error: {body}")
    return body


async def probe_lambda(service: Service, settings: Settings) -> dict:
    return await asyncio.to_thread(_invoke, service, settings)
