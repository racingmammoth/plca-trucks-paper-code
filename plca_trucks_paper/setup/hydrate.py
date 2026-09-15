from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Iterable

import yaml
import bw2data as bd  # or brightway2data as bd

# TODO perhaps clean this up a bit?

# ---------- configuration ----------
ALLOWED_DELETE_PREFIXES = ("fg-",)  # safety guard


# ---------- small data models ----------
@dataclass(frozen=True)
class ExchangeSpec:
    exc_type: str               # "technosphere" | "biosphere" | "production"
    input_db: str

    # Either code (biosphere) OR semantic fields (technosphere)
    input_code: str | None
    input_name: str | None
    input_location: str | None
    input_reference_product: str | None
    input_unit: str | None

    amount: float


@dataclass(frozen=True)
class ActivitySpec:
    code: str
    name: str
    unit: str
    location: str | None
    reference_product: str | None
    comment: str | None
    exchanges: List[ExchangeSpec]


# ---------- YAML loading ----------
def load_activity_yaml(path: Path, db_mapping: dict[str, str]) -> ActivitySpec:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))

    # minimal schema
    code = raw["code"]
    name = raw["name"]
    unit = raw["unit"]
    location = raw.get("location")
    reference_product = raw.get("reference_product")
    comment = raw.get("comment")

    exchanges: List[ExchangeSpec] = []
    for e in raw.get("exchanges", []):
        # Ignore non-authoritative readability fields (input_name, input_unit, etc.)
        assert e["input_db"] in db_mapping, f"Invalid input_db '{e['input_db']}' in {path}. Allowed: {list(db_mapping.keys())}"
        exc_type = e["type"]
        mapped_db = db_mapping[e["input_db"]]
        amount=float(e["amount"])

        if exc_type == "biosphere":
            # keep biosphere UUID/code
            exchanges.append(
                ExchangeSpec(
                    exc_type=exc_type,
                    input_db=mapped_db,
                    input_code=e["input_code"],
                    input_name=None,
                    input_location=None,
                    input_reference_product=None,
                    input_unit=None,
                    amount=amount
                )
            )
        elif exc_type == "technosphere":
            # resolve background by semantic fields (no codes in YAML)
            exchanges.append(
                ExchangeSpec(
                    exc_type=exc_type,
                    input_db=mapped_db,
                    input_code=None,
                    input_name=e["input_name"],
                    input_location=e.get("input_location"),
                    input_reference_product=e.get("input_reference_product"),
                    input_unit=e.get("input_unit"),
                    amount=amount
                )
            )
        else:
            raise ValueError(f"Invalid exchange type '{exc_type}' in {path}")
        
    return ActivitySpec(
        code=code,
        name=name,
        unit=unit,
        location=location,
        reference_product=reference_product,
        comment=comment,
        exchanges=exchanges
    )


def load_all_specs(folders: Iterable[Path], db_mapping: dict[str, str]) -> list[ActivitySpec]:
    specs: list[ActivitySpec] = []

    for folder in folders:
        paths = sorted(folder.glob("*.yaml"))
        if not paths:
            raise FileNotFoundError(f"No YAML files found in {folder}")

        specs.extend(load_activity_yaml(p, db_mapping) for p in paths)

    # Optional safety: ensure codes are unique across folders
    codes = [s.code for s in specs]
    if len(codes) != len(set(codes)):
        raise ValueError("Duplicate activity codes across YAML folders")

    return specs


# ---------- validation ----------
def validate_spec(spec: ActivitySpec) -> None:
    for e in spec.exchanges:
        if e.exc_type == "production":
            raise ValueError(
                f"{spec.code}: production exchanges must not be defined in YAML. "
                "They are added automatically during hydration."
            )

        if e.exc_type not in {"technosphere", "biosphere"}:
            raise ValueError(
                f"{spec.code}: invalid exchange type '{e.exc_type}'. "
                "Allowed: technosphere, biosphere."
            )
        
        if e.exc_type == "technosphere":
            if not e.input_name:
                raise ValueError(f"{spec.code}: technosphere exchange missing input_name")
            if not e.input_location:
                raise ValueError(f"{spec.code}: technosphere exchange missing input_location")
            if not e.input_reference_product:
                raise ValueError(f"{spec.code}: technosphere exchange missing input_reference_product")
            if not e.input_unit:
                raise ValueError(f"{spec.code}: technosphere exchange missing input_unit")
        if e.exc_type == "biosphere":
            if not e.input_code:
                raise ValueError(f"{spec.code}: biosphere exchange missing input_code")
            
    if not spec.code:
        raise ValueError("Missing activity code")
    if not spec.name:
        raise ValueError(f"{spec.code}: missing name")
    if not spec.unit:
        raise ValueError(f"{spec.code}: missing unit")


def validate_inputs_exist(spec: ActivitySpec) -> None:    
    """
    Fail-fast if referenced inputs are missing in BW.
    Assumes background DBs already available.
    """
    for e in spec.exchanges:
        if e.exc_type == "production":
            continue  # already validated separately

        if e.input_db not in bd.databases:
            raise KeyError(f"{spec.code}: missing referenced database '{e.input_db}'")

        # Existence check by code
        _ = bd.Database(e.input_db).get(e.input_code)  # raises if missing


def build_bg_index(db_name: str) -> dict[tuple[str, str, str | None, str | None], str]:
    """
    Map (name, unit, location, reference_product) -> code.
    Fail on duplicates (ambiguity).
    """
    idx: dict[tuple[str, str, str | None, str | None], str] = {}
    db = bd.Database(db_name)
    for act in db:
        key = (
            act.get("name"),
            act.get("unit"),
            act.get("location"),
            act.get("reference product"),
        )
        if key in idx:
            raise ValueError(f"Ambiguous background key in '{db_name}': {key}")
        idx[key] = act["code"]
    return idx


# ---------- DB reset (Option A) ----------
def reset_database(db_name: str) -> None:
    # Safety: refuse to delete anything that doesn't look like a foreground db
    if not db_name.startswith(ALLOWED_DELETE_PREFIXES):
        raise ValueError(
            f"Refusing to delete db '{db_name}'. "
            f"Name must start with one of {ALLOWED_DELETE_PREFIXES} for safety."
        )

    if db_name in bd.databases:
        del bd.databases[db_name]

    bd.Database(db_name).register()


# ---------- hydration ----------
def hydrate_library_db(
    *,
    project: str,
    target_db: str,
    yaml_folders: Iterable[Path],
    biosphere_db: str,
    background_db: str,
) -> None:
    """
    Reset target_db, then populate it from YAML activity specs in yaml_folders.
    Simple, deterministic, safe for development.
    """
    bd.projects.set_current(project)

    # Ensure background dbs exist
    for db_name in (biosphere_db, background_db):
        if db_name not in bd.databases:
            raise KeyError(f"Required database '{db_name}' not found. Create/import it before hydrating.")

    db_mapping = {"bg": background_db, "bio": biosphere_db}
    specs = load_all_specs(yaml_folders, db_mapping)

    # Validate specs early
    for s in specs:
        validate_spec(s)

    # Reset DB
    reset_database(target_db)
    db = bd.Database(target_db)

    bg_index = build_bg_index(background_db)

    # Pass 1: create all activities
    for s in specs:
        act = db.new_activity(code=s.code)
        act["name"] = s.name
        act["unit"] = s.unit
        act["type"] = "process"  # Explicitly set type
        if s.location is not None:
            act["location"] = s.location
        if s.reference_product is not None:
            act["reference product"] = s.reference_product
        if s.comment is not None:
            act["comment"] = s.comment

        # create production exchange pointing to self
        act.new_exchange(
            input=act.key,
            amount=1.0,
            type="production",
        ).save()

        for e in s.exchanges:
            if e.exc_type == "biosphere":
                input_key = (e.input_db, e.input_code)
            else:
                key = (e.input_name, e.input_unit, e.input_location, e.input_reference_product)
                if key not in bg_index:
                    raise KeyError(f"{s.code}: missing background activity in '{background_db}' for key={key}")
                input_key = (e.input_db, bg_index[key])

            act.new_exchange(
                input=input_key,
                amount=e.amount,
                type=e.exc_type,
            ).save()
        act.save()
    print(f"Hydration complete: {len(specs)} activities written to '{target_db}'")


def hydrate_wear_db(
    *,
    project: str,
    target_db: str = "fg-wear-ecoinvent-3.12-cutoff",
    yaml_folders: list[Path] | None = None,
    biosphere_db: str = "ecoinvent-3.12-biosphere",
    background_db: str = "ecoinvent-3.12-cutoff",
) -> None:
    """
    Convenience function to hydrate the wear/acts foreground database.
    
    This is a specialized wrapper around hydrate_library_db() for the wear
    and non-exhaust emissions database.
    
    Args:
        project: Brightway project name
        target_db: Target database name (default: fg-wear-ecoinvent-3.12-cutoff)
        yaml_folders: List of paths to YAML folders. Defaults to [data/]
        biosphere_db: Biosphere database name
        background_db: Background database name
    """
    if yaml_folders is None:
        yaml_folders = [Path(__file__).resolve().parent.parent / "data"]
    
    hydrate_library_db(
        project=project,
        target_db=target_db,
        yaml_folders=yaml_folders,
        biosphere_db=biosphere_db,
        background_db=background_db,
    )
