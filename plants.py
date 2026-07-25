"""Solar plant catalog — single source of truth for plant identity.

The fleet groups into four logical reporting units:
    sabajo, naokhrebi, EMPA, magazia (combined magazia30 + magazia50)

Daily and hourly reports use the four units. Low-power alerts treat
magazia30 / magazia50 individually so we can name the offender.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Plant:
    id: int
    name: str
    peak_kw: float
    region: str          # "Vale" | "Arali"
    mount: str           # "roof" | "ground"
    slope_deg: int
    baseline_key: str    # which PVGIS file: "ground_37" | "roof_3"
    group: str | None    # cluster name, e.g. "magazia"; None for standalone


PLANTS: tuple[Plant, ...] = (
    Plant(65363679, "sabajo",    50,  "Vale",  "roof",   0,  "roof_3",   None),
    Plant(65363631, "naokhrebi", 50,  "Vale",  "ground", 37, "ground_37", None),
    Plant(65355538, "EMPA",      500, "Arali", "ground", 37, "ground_37", None),
    Plant(65773276, "magazia50", 50,  "Arali", "roof",   3,  "roof_3",   "magazia"),
    Plant(66329723, "magazia30", 30,  "Arali", "roof",   3,  "roof_3",   "magazia"),
)

PLANTS_BY_ID: dict[int, Plant] = {p.id: p for p in PLANTS}
PLANTS_BY_NAME: dict[str, Plant] = {p.name: p for p in PLANTS}

STANDALONE: tuple[Plant, ...] = tuple(p for p in PLANTS if p.group is None)
MAGAZIA: tuple[Plant, ...] = tuple(p for p in PLANTS if p.group == "magazia")
MAGAZIA_PEAK_KW: float = sum(p.peak_kw for p in MAGAZIA)
