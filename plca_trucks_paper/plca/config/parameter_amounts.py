from plca.config.models import Parameters


def parameter_amounts(params: Parameters) -> dict:
    """
    Return a dict with the relevan parameter amounts we use
    # TODO extend later
    """

    return {
        "gross_vehicle_weight_kg": params.gross_vehicle_weight_kg
    }
