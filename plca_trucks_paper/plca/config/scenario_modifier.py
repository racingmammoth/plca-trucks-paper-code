# plca/config/scenario_modifier.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Tuple

from pydantic import ValidationError

from plca.config.models import ParamsSpec, TruckSpec


ParamsOverrideFn = Callable[[ParamsSpec], ParamsSpec]
TruckOverrideFn = Callable[[TruckSpec], TruckSpec]


def _id_params(p: ParamsSpec) -> ParamsSpec:
    return p


def _id_truck(t: TruckSpec) -> TruckSpec:
    return t


@dataclass(frozen=True)
class OverrideFunctions:
    """
    Container for override functions.
    By default these are identity functions.
    """
    params: ParamsOverrideFn = _id_params
    truck: TruckOverrideFn = _id_truck


def resolve_modifiers(
    scenarios_cfg: dict,
    scenario_name: str,
    *,
    _stack: Tuple[str, ...] = (),
) -> List[dict]:
    """
    Returns a flat list of modifier dicts for a scenario, expanding "ref".
    """
    scenarios = scenarios_cfg.get("scenarios", {}) or {}
    if scenario_name not in scenarios:
        raise KeyError(
            f"Unknown scenario '{scenario_name}'. Available: {list(scenarios.keys())}"
        )

    if scenario_name in _stack:
        cycle = " -> ".join(_stack + (scenario_name,))
        raise ValueError(f"Cyclic scenario refs detected: {cycle}")

    entry = scenarios[scenario_name] or {}
    mods = entry.get("modifiers", []) or []

    flat: List[dict] = []
    for m in mods:
        if "ref" in m:
            ref_name = m["ref"]
            flat.extend(resolve_modifiers(scenarios_cfg, ref_name, _stack=_stack + (scenario_name,)))
        else:
            flat.append(m)

    return flat


def _get_schedule_value_exact_or_zero_before_first(schedule: dict, year: int) -> float:
    """
    schedule keys can be int or str depending on YAML loader.
    Rules:
      - if exact year exists: return its value
      - else if year < min(schedule_years): return 0.0
      - else: KeyError
    """
    # normalize keys
    normalized: Dict[int, float] = {}
    for k, v in schedule.items():
        normalized[int(k)] = float(v)

    years_available = sorted(normalized.keys())
    if not years_available:
        raise ValueError("Empty schedule")

    if year in normalized:
        return normalized[year]

    ymin = years_available[0]
    if year < ymin:
        return 0.0

    raise KeyError(
        f"Year {year} not in schedule. Available years: {years_available}. "
        f"(Years earlier than {ymin} default to 0.0.)"
    )


def make_overrides(
    scenarios_cfg: dict,
    scenario_name: str,
    year: int,
) -> OverrideFunctions:
    """
    Build OverrideFunctions for the given scenario and year.

    Supported modifier types:
      - truck_field_override: sets a TruckSpec field to a fixed value
      - param_schedule: sets ParamsSpec.parameters[name] from a schedule, exact match only,
        with "year before first schedule year => 0.0"
    """
    libraries = scenarios_cfg.get("libraries", {}) or {}
    schedules = libraries.get("schedules", {}) or {}

    modifiers = resolve_modifiers(scenarios_cfg, scenario_name)

    # collect updates
    param_updates: Dict[str, Any] = {}
    truck_updates: Dict[str, Any] = {}

    for m in modifiers:
        mtype = m.get("type", None)

        if mtype == "truck_field_override":
            field = m["field"]
            value = m["value"]
            truck_updates[field] = value

        elif mtype == "param_schedule":
            name = m["name"]
            schedule_ref = m["schedule_ref"]

            if schedule_ref not in schedules:
                raise KeyError(
                    f"Unknown schedule_ref '{schedule_ref}' in modifier {m}. "
                    f"Available schedules: {list(schedules.keys())}"
                )

            schedule = schedules[schedule_ref]
            value = _get_schedule_value_exact_or_zero_before_first(schedule, year)
            param_updates[name] = value

        else:
            raise ValueError(f"Unknown modifier type '{mtype}' in {m}")

    # build functions (validated copies)
    def params_override(p: ParamsSpec) -> ParamsSpec:
        p = p.model_copy(
            update={"parameters": p.parameters.model_copy(
                    update=param_updates,
                )
            }
        )
        try: # can not really throw, but let us still be cautious!
            return ParamsSpec.model_validate(p)
        except ValidationError as e:
            raise RuntimeError(f"Invalid param spec {p}:\n{e}") from e

    def truck_override(t: TruckSpec) -> TruckSpec:
        if not truck_updates:
            return t
        t = t.model_copy(update=truck_updates)

        try: # can not really throw, but let us still be cautious!
            return TruckSpec.model_validate(t)
        except ValidationError as e:
            raise RuntimeError(f"Invalid truck spec {t}:\n{e}") from e


    return OverrideFunctions(params=params_override, truck=truck_override)
