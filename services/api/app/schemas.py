from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, PlainSerializer

UTCDatetime = Annotated[datetime, PlainSerializer(lambda d: d.isoformat() + "Z", return_type=str)]


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: HttpUrl
    method: Literal["GET", "HEAD", "POST"] = "GET"
    interval_seconds: int = Field(default=30, ge=5, le=3600)
    timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    expected_status: int = Field(default=200, ge=100, le=599)
    slo_target: float = Field(default=99.5, ge=50, le=100)
    enabled: bool = True


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    url: HttpUrl | None = None
    method: Literal["GET", "HEAD", "POST"] | None = None
    interval_seconds: int | None = Field(default=None, ge=5, le=3600)
    timeout_seconds: float | None = Field(default=None, gt=0, le=30)
    expected_status: int | None = Field(default=None, ge=100, le=599)
    slo_target: float | None = Field(default=None, ge=50, le=100)
    enabled: bool | None = None


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    url: str
    method: str
    interval_seconds: int
    timeout_seconds: float
    expected_status: int
    slo_target: float
    enabled: bool
    created_at: UTCDatetime


class CheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service_id: int
    checked_at: UTCDatetime
    status_code: int | None
    latency_ms: float | None
    success: bool
    error: str | None
    probe: str


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service_id: int
    status: str
    started_at: UTCDatetime
    resolved_at: UTCDatetime | None
    failure_count: int
    last_error: str | None


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    event: str
    payload: str
    delivered: bool
    response_code: int | None
    created_at: UTCDatetime


class SLOOut(BaseModel):
    service_id: int
    service: str
    window_days: int
    target: float
    total_checks: int
    failed_checks: int
    availability: float
    error_budget_total: float
    error_budget_consumed: float
    error_budget_remaining: float
    burn_rate: float
    avg_latency_ms: float | None
