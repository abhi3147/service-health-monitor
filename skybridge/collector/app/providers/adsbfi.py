from app.config import Airport
from app.providers.base import PointProvider


class AdsbFi(PointProvider):
    name = "adsb.fi"
    list_key = "aircraft"

    def url(self, airport: Airport) -> str:
        return f"https://opendata.adsb.fi/api/v2/lat/{airport.lat}/lon/{airport.lon}/dist/{airport.radius_nm}"
