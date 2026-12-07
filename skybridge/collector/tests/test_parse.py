import pytest

from app.providers.parse import parse_aircraft, parse_records
from tests.samples import ADSB_LOL_PAYLOAD, MALFORMED_RECORDS

NOW = 1_800_000_000.0


def test_airborne_aircraft_is_normalised():
    aircraft = parse_aircraft(ADSB_LOL_PAYLOAD["ac"][0], NOW, "adsb.lol")
    assert aircraft.hex == "80173e"
    assert aircraft.callsign == "IGO5388"
    assert aircraft.registration == "VT-ICM"
    assert aircraft.type == "A21N"
    assert aircraft.alt_baro_ft == 7150.0
    assert aircraft.on_ground is False
    assert aircraft.gs_kt == 193.7
    assert aircraft.baro_rate_fpm == -1024.0
    assert aircraft.observed_at == NOW
    assert aircraft.source == "adsb.lol"


def test_ground_aircraft_has_no_altitude_and_older_observation():
    aircraft = parse_aircraft(ADSB_LOL_PAYLOAD["ac"][1], NOW, "adsb.lol")
    assert aircraft.on_ground is True
    assert aircraft.alt_baro_ft is None
    assert aircraft.observed_at == pytest.approx(NOW - 5.005)


def test_missing_optional_fields_are_none():
    aircraft = parse_aircraft(ADSB_LOL_PAYLOAD["ac"][2], NOW, "adsb.lol")
    assert aircraft.callsign is None
    assert aircraft.squawk is None
    assert aircraft.track_deg is None


def test_malformed_records_are_counted_and_skipped():
    aircraft, malformed = parse_records(MALFORMED_RECORDS, NOW, "adsb.fi")
    assert [item.hex for item in aircraft] == ["dddddd"]
    assert malformed == 6


def test_null_record_list_is_empty():
    assert parse_records(None, NOW, "adsb.lol") == ([], 0)


@pytest.mark.parametrize("bad", [{"hex": "a", "lat": float("nan"), "lon": 1}, {"hex": "a", "lat": True, "lon": 1}])
def test_non_finite_or_boolean_coordinates_rejected(bad):
    with pytest.raises(ValueError):
        parse_aircraft(bad, NOW, "x")
