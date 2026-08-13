# plca/domain/spec_compiler.py

from plca.config.models import (
    EoLSpec,
    OperationEnergyModelFuel,
    MaintenanceSpec,
    InfrastructureSpec,
    NonExhaustEmissionsSpec,
    Parameters,
    ProductSpec,
    TruckSpec,
    BaseCaseSpec,
    FullCaseSpec
)
from plca.gateways.brightway import find_act

from plca.domain.my_dataclasses import Exchange, Node, BaseCaseGraph, FullCaseGraph


def compute_exhaust_exchanges( # TODO hopefully get rid of this function once we have HBEFA integration!
    energy_model: OperationEnergyModelFuel,
    payload: float,
    specific_fuel_per_km: float,
    params: Parameters,
) -> list[dict[str, float]]:
    """
    TODO add commentary here
    """
    reference_act = energy_model.reference_ei_activity
    ref_ei = find_act(reference_act.db, reference_act.name, reference_act.location)

    load_factor_our_over_ei = payload / params.load_factor_ei
    diesel_usage_factor_our_over_ei = (
        specific_fuel_per_km / params.diesel_usage_ei_l_per_tkm
    )

    exchanges = []

    for ex in list(ref_ei.biosphere()):
        amt_tkm_old = ex["amount"]
        amt_tkm_new = (
            amt_tkm_old / load_factor_our_over_ei * diesel_usage_factor_our_over_ei
        )

        input_key = (
            ex.input
            if isinstance(ex.input, tuple)
            else getattr(ex.input, "key", ex.input)
        )
        exchanges.append(
            {"input": input_key, "amount": float(amt_tkm_new), "unit": ex.get("unit")}
        )

    return exchanges


# TODO can surely reduce duplication in the following methods!

def compile_veh_prod_eol_node(product: ProductSpec,
                              eol: EoLSpec,
                             name_prefix: str,
                             powertrain: str
                             ) -> Node:
    veh_prod_eol_node = Node(code=f"{name_prefix}_veh_prod_eol",
                     name=name_prefix,
                     role="veh_prod_eol",
                     unit=product.meta.unit # same as eol unit!! 
                     )
    assert product.meta.unit == eol.meta.unit, "Cannot create a node with different units!"

    for comp in product.components:
        if comp.applicability in {powertrain, "both"}:
            veh_prod_eol_node.exchanges.append(
                Exchange(
                    kind="fg",
                    target=comp.code,
                    amount=float(comp.amount)
                )
            )

    for comp in eol.activities:
        if comp.applicability in {powertrain, "both"}:
            tgt = (
                (comp.db, comp.name, comp.location)
                if comp.location
                else (comp.db, comp.name)
            )
            veh_prod_eol_node.exchanges.append(
                Exchange(
                    kind="bg", target=tgt, amount=comp.amount
                )
            )

    return veh_prod_eol_node


def compile_infra_node(infrastructure: InfrastructureSpec,
                       name_prefix: str
                       ) -> Node:
    infra_node = Node(code=f"{name_prefix}_infra",
                      name=name_prefix,
                      role="infra",
                      unit=infrastructure.meta["unit"])

    for infra_item in infrastructure.infrastructure_items:
        tgt = (
            (infra_item.db, infra_item.name, infra_item.location)
            if infra_item.location
            else (infra_item.db, infra_item.name)
        )
        infra_node.exchanges.append(
            Exchange(
                kind="bg", target=tgt, amount=infra_item.amount_per_tkm
            )
        )

    return infra_node


def compile_maint_node(maintenance: MaintenanceSpec,
                       name_prefix: str
                       ) -> Node:
    maint_node = Node(code=f"{name_prefix}_maint",
                      name=name_prefix,
                      role="maint",
                      unit=maintenance.meta["unit"])

    for maint_item in maintenance.maintenance_items:
        tgt = (
            (maint_item.db, maint_item.name, maint_item.location)
            if maint_item.location
            else (maint_item.db, maint_item.name)
        )
        maint_node.exchanges.append(
            Exchange(
                kind="bg", target=tgt, amount=maint_item.amount
            )
        )

    return maint_node


def compile_ne_emissions_node(ne_emissions: NonExhaustEmissionsSpec,
                              name_prefix: str
                              ) -> Node:
    ne_em_node = Node(code=f"{name_prefix}_ne_emissions",
                      name=name_prefix,
                      role="ne_emissions",
                      unit=ne_emissions.meta["unit"])
    for ne_em_item in ne_emissions.ne_emission_items:
        tgt = (
            (ne_em_item.db, ne_em_item.name, ne_em_item.location)
            if ne_em_item.location
            else (ne_em_item.db, ne_em_item.name)
        )
        ne_em_node.exchanges.append(
            Exchange(
                kind="bg", target=tgt, amount=ne_em_item.amount_per_tkm
            )
        )

    return ne_em_node


def compile_base_specs(
    base_specs: BaseCaseSpec
) -> BaseCaseGraph:
    base_id = base_specs.base_id
    powertrain = base_specs.truck.powertrain

    veh_prod_eol_node = compile_veh_prod_eol_node(base_specs.product, base_specs.eol, base_id, powertrain)
    infra_node = compile_infra_node(base_specs.infrastructure, base_id)
    maint_node = compile_maint_node(base_specs.maintenance, base_id)
    ne_em_node = compile_ne_emissions_node(base_specs.ne_emissions, base_id)
    
    return BaseCaseGraph(base_spec_id=base_specs.base_id, nodes=[veh_prod_eol_node, infra_node, maint_node, ne_em_node], reference=f"{base_id}_veh-prod-eol_infra_maint_ne-em")


def lifetime_weights(prod_year: int) -> list[tuple[int, float]]:
    return [
        (prod_year, 0.25),
        (prod_year + 5, 0.50),
        (prod_year + 10, 0.25),
    ]


def compile_full_specs(
    base_graph: BaseCaseGraph,
    full_specs: FullCaseSpec,
    truck: TruckSpec, # TODO should get rid of this param!
    parameters: Parameters,
    *,
    production_year: int,
    databases: dict[int, dict[str, str]],
    temporal_mode: str,  # "static" or "prospective"
) -> FullCaseGraph:
    full_id = full_specs.full_id
    operation = full_specs.operation

    powertrain = truck.powertrain

    # Energy upstream node (+ exhaust for ICE)
    en_upstream_node = Node(code=f"{full_id}_energy-upstream",
                            name=full_id,
                            role="energy-upstream",
                            unit=operation.meta["unit"])
    em = operation.energy_model
    if em.type != powertrain:
        raise ValueError(
            f"Energy models mismatch: powertrain={powertrain}, energy_model.type={em.type}"
        )

    if em.type == "ev":
        if temporal_mode == "static":
            tgt = (
                (em.electricity_market.db, em.electricity_market.name, em.electricity_market.location)
                if em.electricity_market.location
                else (em.electricity_market.db, em.electricity_market.name)
            )
            en_upstream_node.exchanges.append(
                Exchange(kind="bg", target=tgt, amount=em.electricity_per_tkm)
            )

        else:  # prospective pLCA
            for y, w in lifetime_weights(production_year):
                db_y = databases[y]["bg_db_name"]
                tgt = (
                    (db_y, em.electricity_market.name, em.electricity_market.location)
                    if em.electricity_market.location
                    else (db_y, em.electricity_market.name)
                )
                en_upstream_node.exchanges.append(
                    Exchange(kind="bg", target=tgt, amount=em.electricity_per_tkm * w)
                )

    else:  # ice
        if temporal_mode == "static":
            tgt = (
                (em.fuel_market.db, em.fuel_market.name, em.fuel_market.location)
                if em.fuel_market.location
                else (em.fuel_market.db, em.fuel_market.name)
            )
            en_upstream_node.exchanges.append(
                Exchange(kind="bg", target=tgt, amount=em.fuel_l_per_tkm)
            )

        else:  # prospective pLCA
            for y, w in lifetime_weights(production_year):
                db_y = databases[y]["bg_db_name"]
                tgt = (
                    (db_y, em.fuel_market.name, em.fuel_market.location)
                    if em.fuel_market.location
                    else (db_y, em.fuel_market.name)
                )
                en_upstream_node.exchanges.append(
                    Exchange(kind="bg", target=tgt, amount=em.fuel_l_per_tkm * w)
                )

        exhaust_node = Node(code=f"{full_id}_exhaust-emissions",
                            name=full_id,
                            role="exhaust-emissions",
                            unit=operation.meta["unit"])
        # adjust EI reference activity biosphere exchanges based on our params
        specific_fuel_per_km = truck.specific_fuel_per_km
        assert specific_fuel_per_km, "ICE truck but fuel usage not set!"

        exhaust_exchanges = compute_exhaust_exchanges(
            em, operation.lifetime.payload, specific_fuel_per_km, parameters
        )

        for exhaust_exc in exhaust_exchanges:
            exhaust_node.exchanges.append(
                Exchange(
                    kind="biosphere",
                    target=exhaust_exc["input"],
                    amount=exhaust_exc["amount"]
                )
            )

    # Lifecycle node
    amount_unit_per_tkm = (1.0 / operation.lifetime.lifetime_payload_tkm)

    lc_node = Node(code=f"{full_id}_life-cycle",
                   name=full_id,
                   role="life-cycle",
                   unit="ton-kilometer")
    for node in base_graph.nodes: # prod, infra, maint, ne-em
        amount = 1 if node.unit == "ton-kilometer" else amount_unit_per_tkm
        lc_node.exchanges.append(
            Exchange(kind="fg", target=node.code, amount=amount)
        )
    
    lc_node.exchanges.append(Exchange(kind="fg", target=en_upstream_node.code, amount=1.0))
    if powertrain == "ice":
        lc_node.exchanges.append(Exchange(kind="fg", target=exhaust_node.code, amount=1.0))
    
    if powertrain == "ev":
        return FullCaseGraph(full_spec_id=full_specs.full_id, base_graph=base_graph, nodes=[en_upstream_node, lc_node], reference=lc_node.code)
    return FullCaseGraph(full_spec_id=full_specs.full_id, base_graph=base_graph,
        nodes=[en_upstream_node, exhaust_node, lc_node],
        reference=lc_node.code,
    )
