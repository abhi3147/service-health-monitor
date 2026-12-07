import httpx
import pytest

from app.providers.adsbfi import AdsbFi
from app.providers.adsblol import AdsbLol
from app.providers.base import ProviderError
from app.providers.registry import build_providers
from tests.samples import ADSB_FI_PAYLOAD, ADSB_LOL_PAYLOAD


def client_for(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_adsblol_parses_payload_and_builds_url(airports):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json=ADSB_LOL_PAYLOAD)

    async with client_for(handler) as client:
        result = await AdsbLol(min_gap=0).fetch(client, airports[0])
    assert seen["url"] == "https://api.adsb.lol/v2/point/13.205/77.704/40"
    assert len(result.aircraft) == 4
    assert sum(1 for item in result.aircraft if item.on_ground) == 3
    assert result.provider == "adsb.lol"


async def test_adsbfi_uses_its_own_url_and_key(airports):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json=ADSB_FI_PAYLOAD)

    async with client_for(handler) as client:
        result = await AdsbFi(min_gap=0).fetch(client, airports[0])
    assert seen["url"] == "https://opendata.adsb.fi/api/v2/lat/13.205/lon/77.704/dist/40"
    assert [item.callsign for item in result.aircraft] == ["AIC8NJ"]


async def test_empty_sky_is_a_valid_response(airports):
    async with client_for(lambda r: httpx.Response(200, json={"ac": None, "total": 0})) as client:
        result = await AdsbLol(min_gap=0).fetch(client, airports[0])
    assert result.aircraft == []


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, text="<html>bad gateway</html>"),
        httpx.Response(200, json={"error": "Please visit https://airplanes.live/api-plans"}),
        httpx.Response(200, json={"ac": "nope"}),
        httpx.Response(200, json=["not", "an", "object"]),
    ],
)
async def test_bad_responses_raise_provider_error(airports, response):
    async with client_for(lambda r: response) as client:
        with pytest.raises(ProviderError):
            await AdsbLol(min_gap=0).fetch(client, airports[0])


async def test_network_errors_become_provider_errors(airports):
    def handler(request):
        raise httpx.ConnectTimeout("timed out")

    async with client_for(handler) as client:
        with pytest.raises(ProviderError):
            await AdsbLol(min_gap=0).fetch(client, airports[0])


def test_registry_builds_in_order_and_rejects_unknown():
    assert [p.name for p in build_providers(("adsb.fi", "adsb.lol"), 0)] == ["adsb.fi", "adsb.lol"]
    with pytest.raises(ValueError):
        build_providers(("adsb.lol", "flightradar"), 0)
