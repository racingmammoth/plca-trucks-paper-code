from typing import Annotated, List, Literal, Optional, Union

from pydantic import BaseModel, Field

#######################
# Study Specification #
#######################


class TruckSpec(BaseModel):
    name: str
    id: str
    powertrain: Literal["ev", "ice"]
    motor_power_kw: float
    battery_size_kwh: Optional[float] = None
    gross_vehicle_weight_kg: float
    load_factor: float
    specific_kWh_per_km: Optional[float] = None
    specific_fuel_per_km: Optional[float] = None
    reference_weight_kg: float
    weight_correction_factor: float


#########################
# Params Specifications #
#########################


class Parameters(BaseModel):
    gross_vehicle_weight_kg: float

    electric_motor_per_kw: float
    cab_amount: float
    tires_wheels_amount: float
    retarder_amount: float
    battery_amount_per_kwh: float
    frame_amount: float
    gearbox_amount: float
    others_ev_amount: float
    lightweighting_amount: float
    final_assembly_amount: float
    power_electronics_amount: float
    suspension_amount: float

    engine_amount: float
    exhaust_amount: float
    diesel_tank_amount: float
    transmission_amount: float
    others_ice_amount: float
    reference_ei_activity: str

    diesel_usage_ei_l_per_tkm: float

    gross_vehicle_weight_ei_kg: float
    load_factor_ei: float
    road_maint_amount_per_tkm_ei: float
    road_amount_per_tkm_ei: float

    lifetime_km: int
    average_speed_kmh: float
    number_years: int

    charging_losses: float

     # --- scenario knobs (defaults = baseline) ---
    battery_density_relative_improvement: float = 0.0   # e.g. 0.39 means +39% density
    lightweighting_relative_reduction: float = 0.0      # e.g. 0.23 means -23% mass


class ParamsSpec(BaseModel):
    parameters: Parameters
    product_spec_path: str
    operation_spec_path: str
    maintenance_spec_path: str
    infrastructure_spec_path: str
    ne_emissions_spec_path: str
    eol_spec_path: str
    hvac_path: str


#############################
# Production Specifications #
#############################


class Component(BaseModel):
    code: str
    location: str | None = None
    amount: float
    mass_kg: float
    applicability: Literal["ev", "ice", "both"]


class ProductMeta(BaseModel):
    name: str
    unit: str


class ProductSpec(BaseModel):
    meta: ProductMeta
    components: List[Component]


###########################
# Operation Specification #
###########################


# Markets
class OperationElectricityMarket(BaseModel):
    db: str
    name: str
    location: Optional[str] = None


class OperationFuelMarket(BaseModel):
    db: str
    name: str
    location: Optional[str] = None


# Energy model variants
class OperationEnergyModelElectric(BaseModel):
    type: Literal["ev"]
    electricity_per_tkm: float
    electricity_per_tkm_driving: float
    electricity_per_tkm_hvac: float
    electricity_market: OperationElectricityMarket


class OperationFuelReferenceActivity(BaseModel):
    db: str
    name: str
    location: Optional[str] = None


class OperationEnergyModelFuel(BaseModel):
    type: Literal["ice"]
    fuel_l_per_tkm: float
    fuel_l_per_tkm_driving: float
    fuel_l_per_tkm_hvac: float
    fuel_market: OperationFuelMarket
    reference_ei_activity: OperationFuelReferenceActivity


# Discriminated union for an energy model
OperationEnergyModel = Annotated[
    Union[OperationEnergyModelElectric, OperationEnergyModelFuel],
    Field(discriminator="type"),
]


class OperationLifetime(BaseModel):
    km: float
    empty_weight_kg: float
    payload: float
    years: float
    country: str
    lifetime_payload_tkm: float


class MaintenanceItem(BaseModel):
    db: str
    name: str
    location: str | None = None
    amount: float
    unit: str


class MaintenanceSpec(BaseModel):
    meta: dict = Field(default_factory=dict)
    maintenance_items: List[MaintenanceItem]


class InfrastructureItem(BaseModel):
    db: str
    name: str
    location: str | None = None # TODO should probably not exist here?!?!
    amount_per_tkm: float
    unit: str


class InfrastructureSpec(BaseModel):
    meta: dict = Field(default_factory=dict)
    infrastructure_items: List[InfrastructureItem]


class NonExhaustEmissionsItem(BaseModel):
    db: str
    name: str
    location: str | None = None # TODO should probably not exist here?!?!
    amount_per_tkm: float
    unit: str


class NonExhaustEmissionsSpec(BaseModel):
    meta: dict = Field(default_factory=dict)
    ne_emission_items: List[NonExhaustEmissionsItem]


class OperationSpec(BaseModel):
    meta: dict = Field(default_factory=dict)
    lifetime: OperationLifetime
    energy_model: OperationEnergyModel


#####################
# EoL Specification #
#####################


class EoLMeta(BaseModel):
    name: str
    unit: str


class EoLActivity(BaseModel):
    db: str
    name: str
    location: str | None = None
    amount: float
    unit: str
    applicability: Literal["ev", "ice", "both"]


class EoLSpec(BaseModel):
    meta: EoLMeta
    activities: List[EoLActivity]


#############
# Scenarios #
#############


class ScenarioSpec(BaseModel):
    name: str
    year: int


################
# All together #
################


class BaseCaseSpec(BaseModel):
    base_id: str
    truck: TruckSpec
    product: ProductSpec
    maintenance: MaintenanceSpec
    infrastructure: InfrastructureSpec
    ne_emissions: NonExhaustEmissionsSpec
    eol: EoLSpec
    scenario: str
    year: int


class FullCaseSpec(BaseModel):
    base_id: str
    full_id: str
    operation: OperationSpec
    country: str


class LoadedCases(BaseModel):
    base_cases: dict[str, BaseCaseSpec]
    full_cases: dict[str, FullCaseSpec]



####################################################################
# What settings do we actually run? Cross-product of all of these! #
####################################################################

class StudySpec(BaseModel):
    params: ParamsSpec
    lcia_methods: List[List[str]]
    countries: List[str]
    scenarios: List[str]
    years: List[int]
    trucks: List[TruckSpec]
    temporal_mode: Literal["static", "prospective"]
