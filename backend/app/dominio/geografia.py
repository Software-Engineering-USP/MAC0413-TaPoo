"""Objetos de valor geográficos (docs/diagramas-de-classe-ana.md, seção 2)."""

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

from app.dominio.erros import DadoInvalido

RAIO_TERRA_KM = 6371.0
_KM_POR_GRAU_LAT = 111.0
_MARGEM_CAIXA_UF_KM = 20.0

# Caixas geográficas aproximadas (lat_min, lat_max, lon_min, lon_max) de cada UF.
# Usadas para restringir a sincronização de inventário em buscas por raio às UFs
# cuja área alcança o ponto consultado, evitando baixar o país inteiro.
_CAIXAS_UFS: dict[str, tuple[float, float, float, float]] = {
    "AC": (-11.2, -7.1, -74.0, -66.6),
    "AL": (-10.5, -8.8, -38.3, -35.1),
    "AM": (-9.8, 2.3, -73.8, -56.1),
    "AP": (-1.3, 4.5, -54.9, -49.8),
    "BA": (-18.4, -8.5, -46.7, -37.3),
    "CE": (-7.9, -2.7, -41.5, -37.2),
    "DF": (-16.1, -15.5, -48.3, -47.3),
    "ES": (-21.3, -17.8, -41.9, -39.6),
    "GO": (-19.5, -12.3, -53.3, -45.9),
    "MA": (-10.3, -1.0, -48.8, -41.8),
    "MG": (-22.9, -14.2, -51.1, -39.8),
    "MS": (-24.1, -17.1, -58.2, -50.9),
    "MT": (-18.1, -7.3, -61.7, -50.2),
    "PA": (-9.9, 2.6, -58.9, -46.0),
    "PB": (-8.3, -6.0, -38.8, -34.7),
    "PE": (-9.5, -3.8, -41.4, -32.3),
    "PI": (-11.0, -2.7, -46.0, -40.3),
    "PR": (-26.7, -22.5, -54.7, -48.0),
    "RJ": (-23.4, -20.7, -44.9, -40.9),
    "RN": (-7.0, -4.8, -38.6, -34.9),
    "RO": (-13.7, -7.9, -66.9, -59.7),
    "RR": (-1.6, 5.3, -64.9, -58.8),
    "RS": (-33.8, -27.0, -57.7, -49.6),
    "SC": (-29.4, -25.9, -53.9, -48.3),
    "SE": (-11.6, -9.5, -38.3, -36.3),
    "SP": (-25.3, -19.7, -53.2, -44.1),
    "TO": (-13.5, -5.1, -50.8, -45.6),
}


def ufs_na_regiao(centro: "Coordenada", raio_km: float) -> tuple[str, ...]:
    """UFs cuja caixa geográfica alcança `raio_km` (com folga) a partir de `centro`."""
    alcance_km = max(raio_km, 0.0) + _MARGEM_CAIXA_UF_KM
    dlat = alcance_km / _KM_POR_GRAU_LAT
    dlon = alcance_km / (_KM_POR_GRAU_LAT * max(cos(radians(centro.latitude)), 0.1))
    return tuple(
        uf
        for uf, (lat_min, lat_max, lon_min, lon_max) in _CAIXAS_UFS.items()
        if lat_min - dlat <= centro.latitude <= lat_max + dlat
        and lon_min - dlon <= centro.longitude <= lon_max + dlon
    )


@dataclass(frozen=True, slots=True)
class Coordenada:
    latitude: float
    longitude: float

    def __post_init__(self) -> None:
        if not -90.0 <= self.latitude <= 90.0:
            raise DadoInvalido(f"latitude fora do intervalo [-90, 90]: {self.latitude}")
        if not -180.0 <= self.longitude <= 180.0:
            raise DadoInvalido(f"longitude fora do intervalo [-180, 180]: {self.longitude}")

    def distancia_km(self, outra: "Coordenada") -> float:
        """Distância de grande círculo (fórmula de haversine)."""
        lat1, lon1 = radians(self.latitude), radians(self.longitude)
        lat2, lon2 = radians(outra.latitude), radians(outra.longitude)
        h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
        return 2 * RAIO_TERRA_KM * asin(sqrt(h))
