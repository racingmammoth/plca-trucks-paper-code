# plca/config/loader.py
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, TypeVar, Dict, Any, Tuple
import pandas as pd

import yaml
from pydantic import BaseModel, ValidationError

from plca.config.models import (
    EoLSpec,
    OperationSpec,
    MaintenanceSpec,
    InfrastructureSpec,
    NonExhaustEmissionsSpec,
    ProductSpec,
    TruckSpec,
    StudySpec,
    BaseCaseSpec,
    FullCaseSpec,
    LoadedCases,
)
from plca.config.operation_model import operation_specs
from plca.config.production_comp_amounts import production_component_amounts

from plca.config.scenario_modifier import make_overrides


def _read(p: Path) -> Any:
    return yaml.safe_load(p.read_text(encoding="utf-8"))


_param_pattern = re.compile(r"{([^}]+)}")


def _expand_scalar(val: dict, params: dict) -> dict:
    if isinstance(val, str):

        def repl(m):
            key = m.group(1)
            if key not in params:
                raise KeyError(f"Missing parameter '{key}'")
            return str(params[key])

        s = _param_pattern.sub(repl, val)
        # small convenience: cast if pure number
        try:
            return float(s) if "." in s else int(s)
        except ValueError:
            return s
    return val


def _expand_any(obj: Any, params: dict) -> Any:
    if isinstance(obj, dict):
        return {k: _expand_any(v, params) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_expand_any(x, params) for x in obj]
    return _expand_scalar(obj, params)


TSpec = TypeVar("TSpec", bound=BaseModel)

def load_spec_from_data(
    data: Any, model: type[TSpec], extra_params: dict | None = None
) -> TSpec:
    """
    Overlay `extra_params` into its `parameters`,
    expand {placeholders}, and return a validated TSpec.

    Args:
        path: path to YAML file (e.g., config/specs/{stage}.yml)
        extra_params: runtime values to merge into YAML's `parameters` before expansion

    Returns:
        TSpec: with all placeholders resolved to concrete values.

    Raises:
        RuntimeError: if validation fails, with context about the file and errors.
        KeyError: if a placeholder references a missing parameter.
    """
    params = data.get("parameters", {})
    if extra_params:
        params.update(extra_params)  # <— overlay computed amounts
    expanded = _expand_any(data, params)

    # Validate against Pydantic model
    try:
        return model(**expanded)
    except ValidationError as e:
        raise RuntimeError(f"Invalid product data {data}:\n{e}") from e


def load_spec(
    path: Path, model: type[TSpec], extra_params: dict | None = None
) -> TSpec:
    """
    Load a product spec YAML, overlay `extra_params` into its `parameters`,
    expand {placeholders}, and return a validated TSpec.

    Args:
        path: path to YAML file (e.g., config/specs/{stage}.yml)
        extra_params: runtime values to merge into YAML's `parameters` before expansion

    Returns:
        TSpec: with all placeholders resolved to concrete values.

    Raises:
        RuntimeError: if validation fails, with context about the file and errors.
        KeyError: if a placeholder references a missing parameter.
    """
    data = _read(path)
    return load_spec_from_data(data, model, extra_params)


@dataclass(frozen=True)
class LoadedCoreInputs:
    study_spec: StudySpec
    trucks: List[TruckSpec] # TODO remove from here????
    raw_op: Dict[str, Any]


def load_inputs(config_dir: Path, study_location: Path) -> LoadedCoreInputs:
    study_spec = StudySpec(**_read(study_location))
    params = study_spec.params
    trucks = study_spec.trucks
    raw_op = _read(config_dir / params.operation_spec_path)

    return LoadedCoreInputs(study_spec=study_spec, trucks=trucks, raw_op=raw_op)


def make_base_id(scenario: str, year: int, truck: TruckSpec) -> str:
    return f"{scenario}_{year}_{truck.id}"

# TODO this function well deserves some nice refactoring :) :)
def build_bundles(config_dir: Path, scenarios_cfg: Any, loaded_inputs: LoadedCoreInputs, databases: Dict) -> dict[int, LoadedCases]:
    study_spec = loaded_inputs.study_spec

    trucks = loaded_inputs.trucks
    raw_op = loaded_inputs.raw_op

    cases_by_year: dict[int, LoadedCases] = {}

    for year in study_spec.years:
        base_cases: dict[str, BaseCaseSpec] = {}
        full_cases: dict[str, FullCaseSpec] = {}

        year_dbs = databases[year]
        for scenario in study_spec.scenarios:
            override_fcts = make_overrides(scenarios_cfg, scenario, year)
            params = override_fcts.params(loaded_inputs.study_spec.params)
            hvac_data = pd.read_csv(config_dir / params.hvac_path, keep_default_na=False) # TODO this certainly needs to move up higher!
            for truck_default in trucks:
                truck = override_fcts.truck(truck_default)

                prod_amounts = production_component_amounts(truck, params.parameters)
                product = load_spec(
                    config_dir/ params.product_spec_path, model=ProductSpec, extra_params=prod_amounts
                )


                # TODO avoid having this very very ugly copy mechanism just to get the data for maint!
                shared = {k: v for k, v in raw_op.items() if k != "energy_models"}
                em_dict = raw_op["energy_models"].get(truck.powertrain)
                if em_dict is None:
                    raise RuntimeError("No energy model for " + truck.powertrain)
                op_for_truck = {**shared, "energy_model": em_dict}

                default_op_param = operation_specs(product, truck, params.parameters, hvac_data)

                infrastructure = load_spec(
                    config_dir / params.infrastructure_spec_path, model=InfrastructureSpec, extra_params=default_op_param | year_dbs
                )

                ne_emissions = load_spec(
                    config_dir / params.ne_emissions_spec_path, model=NonExhaustEmissionsSpec, extra_params=default_op_param | year_dbs
                )

                maintenance = load_spec(
                    config_dir / params.maintenance_spec_path, model=MaintenanceSpec, extra_params=default_op_param | year_dbs
                )

                eol = load_spec(
                    config_dir / params.eol_spec_path, model=EoLSpec, extra_params=prod_amounts | year_dbs
                )

                base_id = make_base_id(scenario, year, truck)  # TODO consider if also params are needed to avoid collisions!
                base_cases[base_id] = BaseCaseSpec(base_id=base_id,
                                                    truck=truck,
                                                    product=product,
                                                    maintenance=maintenance,
                                                    infrastructure=infrastructure,
                                                    ne_emissions=ne_emissions,
                                                    eol=eol,
                                                    scenario=scenario,
                                                    year=year)
                
                # TODO deduplicate!!
                if truck.powertrain == "ev":
                    for country in study_spec.countries:
                        op_param = operation_specs(product, truck, params.parameters, hvac_data, country)
                        extended_op_params = op_param | year_dbs
                        expanded_op = _expand_any(op_for_truck, extended_op_params)

                        operation = OperationSpec(**expanded_op)

                        full_id = f"{base_id}_{country}"
                        full_cases[full_id] = FullCaseSpec(base_id=base_id, full_id=full_id, operation=operation, country=country)
                else:
                    for country in study_spec.countries: # TODO deduplicate with block above...
                        op_param = operation_specs(product, truck, params.parameters, hvac_data, country)
                        extended_op_params = op_param | year_dbs
                        expanded_op = _expand_any(op_for_truck, extended_op_params)

                        operation = OperationSpec(**expanded_op)

                        full_id = f"{base_id}_{country}"
                        full_cases[full_id] = FullCaseSpec(base_id=base_id, full_id=full_id, operation=operation, country=country)

        cases_by_year[year] = LoadedCases(base_cases=base_cases, full_cases=full_cases)

    return cases_by_year


# TODO get rid of this ugly Any, it is annoying!
def load_all(config_dir: Path, db_names: Dict[int, Dict[str, Any]], study_location: Path) -> Tuple[StudySpec, Dict[int, Dict[str, Any]], Any, Dict[int, LoadedCases]]:
    inputs = load_inputs(config_dir, study_location)
    scenarios_cfg = _read(config_dir / "scenarios.yml")
    # TODO: Specify pydantic model for scenarios_cfg in model file! 
    # Safeguard all string etc there!
    return inputs.study_spec, db_names, scenarios_cfg, build_bundles(config_dir, scenarios_cfg, inputs, db_names)
