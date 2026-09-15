from typing import Literal
import pandas as pd

# TODO this file should be moved to another folder probably!

from plca.config.models import Parameters, ProductSpec, TruckSpec


def _get_total_empty_weight(
    prod: ProductSpec, powertrain: Literal["ev", "ice"]
) -> float:
    # TODO this computation is duplicated in loader.py, think how to avoid that! #TODO is it?
    # TODO maybe params should be split up into ev and ice?
    return sum(
        ex.mass_kg
        for ex in prod.components
        if ex.applicability in {powertrain, "both"}
    )


def operation_specs(prod: ProductSpec, truck: TruckSpec, params: Parameters, hvac_data: pd.DataFrame, country: str = "GLO") -> dict:
    empty_weight_kg = _get_total_empty_weight(prod, truck.powertrain)
    effective_payload_kg = (
        truck.gross_vehicle_weight_kg - empty_weight_kg
    ) * truck.load_factor

    effective_payload_t = effective_payload_kg / 1000

    gross_weight_kg = empty_weight_kg + effective_payload_kg

    gvw_factor = gross_weight_kg / params.gross_vehicle_weight_ei_kg

    operation_specs = {
        # load factor 0.36 should be moved somewhere else!!
        # EQ 6 in EEA report; factor 1000 to go to kg; velocity correction considered (first factor)
        "brake_wear_amount_per_tkm": (-0.027 * 80 + 2.75) * 1.956 * (1 + 0.79 * 0.36) * 0.0142 / 1000 / effective_payload_t,
        # EQ 3 in EEA rep.; factor 1000 to go to kg; 0.03 as share factor of airborne (EQ3 is for airborne only)
        "tyre_wear_amount_per_tkm": 1.5 * (1.41 + 1.38 * 0.36) * 0.0107 / 1000 / 0.03 / effective_payload_t, 
        # Data of Table 3.9 in EEA report
        "road_wear_amount_per_tkm": 0.076 / 1000 / effective_payload_t,
        "road_maint_amount_per_tkm": params.road_maint_amount_per_tkm_ei
        * gvw_factor,
        "road_amount_per_tkm": params.road_amount_per_tkm_ei * gvw_factor,
        "payload_ton": effective_payload_t,
        "empty_weight_kg": empty_weight_kg,
        "country": country,
        "lifetime_km": params.lifetime_km,
        "number_years": params.number_years,
        "lifetime_payload_tkm": params.lifetime_km * effective_payload_t
    }

    # TODO clean this up!!
    if truck.powertrain == "ev":
        kwh_per_km = truck.specific_kWh_per_km
        assert kwh_per_km is not None, "specific_kWh_per_km must be set for EV trucks"
        operation_specs["electricity_per_tkm_driving"] = (kwh_per_km + truck.weight_correction_factor * (gross_weight_kg - truck.reference_weight_kg)) / effective_payload_t * (1 + params.charging_losses)
        if country == "GLO": # TODO remove ASAP!
            operation_specs["electricity_per_tkm_hvac"] = 0
        else:
            hvac_rows = hvac_data[hvac_data["code"] == country]
            assert len(hvac_rows) == 1
            operation_specs["electricity_per_tkm_hvac"] = (hvac_rows["heating_bev_kw"].values[0] + hvac_rows["cooling_kw"].values[0]) / params.average_speed_kmh / effective_payload_t  * (1 + params.charging_losses)
        operation_specs["electricity_per_tkm"] = operation_specs["electricity_per_tkm_driving"] + operation_specs["electricity_per_tkm_hvac"]
    else:
        fuel_per_km = truck.specific_fuel_per_km
        assert fuel_per_km is not None, "specific_fuel_per_km must be set for ICE trucks"
        operation_specs["fuel_l_per_tkm_driving"] = (fuel_per_km + truck.weight_correction_factor * (gross_weight_kg - truck.reference_weight_kg)) / effective_payload_t
        if country == "GLO": # TODO remove ASAP!
            operation_specs["fuel_l_per_tkm_hvac"] = 0
        else:
            hvac_rows = hvac_data[hvac_data["code"] == country]
            assert len(hvac_rows) == 1
            lhv_kwh_per_l = 9.9 # TODO document this better! (Lower heating value)
            operation_specs["fuel_l_per_tkm_hvac"] = (hvac_rows["heating_diesel_incremental_kw"].values[0] + hvac_rows["cooling_kw"].values[0]) / params.average_speed_kmh / effective_payload_t / lhv_kwh_per_l
        operation_specs["fuel_l_per_tkm"] = operation_specs["fuel_l_per_tkm_driving"] + operation_specs["fuel_l_per_tkm_hvac"]
    return operation_specs
