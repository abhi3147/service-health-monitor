from app.providers.adsbfi import AdsbFi
from app.providers.adsblol import AdsbLol
from app.providers.base import PointProvider

AVAILABLE = {AdsbLol.name: AdsbLol, AdsbFi.name: AdsbFi}


def build_providers(names: tuple[str, ...], min_gap: float) -> list[PointProvider]:
    unknown = [name for name in names if name not in AVAILABLE]
    if unknown:
        raise ValueError(f"unknown providers: {', '.join(unknown)}")
    return [AVAILABLE[name](min_gap=min_gap) for name in names]
