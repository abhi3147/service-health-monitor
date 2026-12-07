from dataclasses import asdict, dataclass


@dataclass(slots=True)
class Aircraft:
    hex: str
    callsign: str | None
    registration: str | None
    type: str | None
    lat: float
    lon: float
    alt_baro_ft: float | None
    on_ground: bool
    gs_kt: float | None
    track_deg: float | None
    baro_rate_fpm: float | None
    squawk: str | None
    seen_pos_s: float
    observed_at: float
    source: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class FetchResult:
    aircraft: list[Aircraft]
    malformed: int
    latency_s: float
    provider: str
