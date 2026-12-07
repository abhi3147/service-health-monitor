from app.config import Airport
from app.providers.base import PointProvider


class AdsbLol(PointProvider):
    name = "adsb.lol"
    list_key = "ac"

    def url(self, airport: Airport) -> str:
        return f"https://api.adsb.lol/v2/point/{airport.lat}/{airport.lon}/{airport.radius_nm}"
