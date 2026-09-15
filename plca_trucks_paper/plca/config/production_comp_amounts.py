from plca.config.models import Parameters, TruckSpec


def production_component_amounts(truck: TruckSpec, params: Parameters) -> dict:
    """
    Return a dict with the exact amounts we use,
    - motor_power in kW
    - battery_size in kWh
    """
    motor_power = float(truck.motor_power_kw)
    # TODO defaulting battery size due to fuel use is not super elegant, think of better way later!
    battery_size = 0.0
    if truck.powertrain == "ev":
        battery_size = truck.battery_size_kwh
        assert battery_size is not None, "battery_size_kwh must be set for EV trucks"

    return {
        "electric_motor_amount": params.electric_motor_per_kw * motor_power,
        "cab_amount": params.cab_amount,
        "tires_wheels_amount": params.tires_wheels_amount,
        "retarder_amount": params.retarder_amount,
        "battery_amount": params.battery_amount_per_kwh * battery_size / (1 + params.battery_density_relative_improvement),
        "frame_amount": params.frame_amount,
        "gearbox_amount": params.gearbox_amount,
        "others_ev_amount": params.others_ev_amount,
        "lightweighting_amount": params.lightweighting_relative_reduction * params.frame_amount * 0.8428571428571427, # TODO get rid of magic number! It is fraction of steel in frame...
        "final_assembly_amount": params.final_assembly_amount,
        "power_electronics_amount": params.power_electronics_amount,
        "suspension_amount": params.suspension_amount,
        "engine_amount": params.engine_amount,
        "exhaust_amount": params.exhaust_amount,
        "diesel_tank_amount": params.diesel_tank_amount,
        "transmission_amount": params.transmission_amount,
        "others_ice_amount": params.others_ice_amount,
    }
