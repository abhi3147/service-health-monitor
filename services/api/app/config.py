import os
from dataclasses import dataclass
from functools import lru_cache


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    database_url: str
    scheduler_enabled: bool
    seed_demo: bool
    probe_mode: str
    aws_endpoint_url: str
    aws_region: str
    lambda_function_name: str
    lambda_source: str
    lambda_timeout: int
    alert_webhook_url: str
    failure_threshold: int
    recovery_threshold: int
    slo_window_days: int
    retention_days: int
    demo_base_url: str
    services_file: str


@lru_cache
def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL", "sqlite:///./data/monitor.db"),
        scheduler_enabled=_bool("SCHEDULER_ENABLED", True),
        seed_demo=_bool("SEED_DEMO", False),
        probe_mode=os.getenv("PROBE_MODE", "auto").lower(),
        aws_endpoint_url=os.getenv("AWS_ENDPOINT_URL", "http://localstack:4566"),
        aws_region=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        lambda_function_name=os.getenv("LAMBDA_FUNCTION_NAME", "healthmon-probe"),
        lambda_source=os.getenv("LAMBDA_SOURCE", "/srv/lambda_probe/handler.py"),
        lambda_timeout=int(os.getenv("LAMBDA_TIMEOUT", "35")),
        alert_webhook_url=os.getenv("ALERT_WEBHOOK_URL", ""),
        failure_threshold=int(os.getenv("FAILURE_THRESHOLD", "3")),
        recovery_threshold=int(os.getenv("RECOVERY_THRESHOLD", "2")),
        slo_window_days=int(os.getenv("SLO_WINDOW_DAYS", "30")),
        retention_days=int(os.getenv("RETENTION_DAYS", "90")),
        demo_base_url=os.getenv("DEMO_BASE_URL", "http://demo:8001"),
        services_file=os.getenv("SERVICES_FILE", ""),
    )
