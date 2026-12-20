"""Modèles des requêtes de l'API."""
from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from src import config as C


class Settings(BaseModel):
    season: str = "hiver"
    fuel_price: float = C.FUEL_PRICE_EUR_PER_KG
    co2_price: float = C.CO2_PRICE_EUR_PER_T
    time_cost: float = C.TIME_COST_EUR_PER_MIN
    delay_cost: float = C.DELAY_COST_EUR_PER_MIN
    disabled: List[str] = Field(default_factory=list)
    avoid_cb: bool = True

    def key(self):
        return (self.season, self.fuel_price, self.co2_price, self.time_cost, tuple(sorted(self.disabled)), self.avoid_cb)


class FlightRequest(BaseModel):
    settings: Settings = Field(default_factory=Settings)
    aircraft: str
    origin: str
    dest: str
    fl: int = 350
    mach: Optional[float] = None
    scenarios: List[str] = Field(default_factory=lambda: ["Distance minimale (référence)", "Coût minimal", "Confort passagers"])
    custom_weights: Optional[Dict[str, float]] = None
    pareto: bool = True


class SaveFlightRequest(FlightRequest):
    scenario: str = "Coût minimal"
    route_id: Optional[str] = None
    leg_id: Optional[str] = None


class SweepRequest(BaseModel):
    settings: Settings = Field(default_factory=Settings)
    aircraft: str
    origin: str
    dest: str


class RotationRequest(BaseModel):
    settings: Settings = Field(default_factory=Settings)
    route_id: str = "ROT_ORY_A320"
    delays: Dict[str, float] = Field(default_factory=dict)
    slots: Dict[str, str] = Field(default_factory=dict)
    reference_mach: float = 0.78
    save: bool = False
    sensitivity_leg: Optional[str] = None


class CircuitRequest(BaseModel):
    settings: Settings = Field(default_factory=Settings)
    route_id: str = "CIRCUIT_MED"
    w_comfort: float = 1.0
    w_duration: float = 0.0
    hourly_cost: float = 600.0
    save: bool = False


class QueryRequest(BaseModel):
    name: str
    params: Dict[str, object] = Field(default_factory=dict)
