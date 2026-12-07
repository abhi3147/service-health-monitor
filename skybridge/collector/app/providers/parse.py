import math

from app.models import Aircraft


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return float(value)


def _text(value) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def parse_aircraft(raw, received_at: float, source: str) -> Aircraft:
    if not isinstance(raw, dict):
        raise ValueError("record is not an object")
    hex_code = _text(raw.get("hex"))
    if hex_code is None:
        raise ValueError("missing hex")
    lat = _number(raw.get("lat"))
    lon = _number(raw.get("lon"))
    if lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180:
        raise ValueError("missing or invalid position")

    altitude = raw.get("alt_baro")
    on_ground = isinstance(altitude, str) and altitude.lower() == "ground"
    alt_ft = None if on_ground else _number(altitude)

    seen_pos = _number(raw.get("seen_pos")) or 0.0
    return Aircraft(
        hex=hex_code.lower(),
        callsign=_text(raw.get("flight")),
        registration=_text(raw.get("r")),
        type=_text(raw.get("t")),
        lat=lat,
        lon=lon,
        alt_baro_ft=alt_ft,
        on_ground=on_ground,
        gs_kt=_number(raw.get("gs")),
        track_deg=_number(raw.get("track")),
        baro_rate_fpm=_number(raw.get("baro_rate")),
        squawk=_text(raw.get("squawk")),
        seen_pos_s=seen_pos,
        observed_at=received_at - seen_pos,
        source=source,
    )


def parse_records(records, received_at: float, source: str) -> tuple[list[Aircraft], int]:
    aircraft: list[Aircraft] = []
    malformed = 0
    for raw in records or []:
        try:
            aircraft.append(parse_aircraft(raw, received_at, source))
        except ValueError:
            malformed += 1
    return aircraft, malformed
