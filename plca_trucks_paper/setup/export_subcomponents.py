from __future__ import annotations

from pathlib import Path
from typing import Iterable, Any, Dict

import yaml
import brightway2 as bw

# TODO is this file needed???

def _safe_get(obj: Any, key: str) -> Any:
    """Return obj[key] if possible, else None."""
    try:
        return obj.get(key) if hasattr(obj, "get") else obj.get(key)  # type: ignore[attr-defined]
    except Exception:
        try:
            return obj[key]
        except Exception:
            return None


def _format_input_readables(inp: Any) -> Dict[str, Any]:
    """
    Extract human-readable (non-authoritative) fields from an exchange input.
    Works for both technosphere activities and biosphere flows.
    """
    readables: Dict[str, Any] = {}

    # Most BW dataset proxies support dict-style access
    name = _safe_get(inp, "name")
    if name:
        readables["input_name"] = name

    unit = _safe_get(inp, "unit")
    if unit:
        readables["input_unit"] = unit

    location = _safe_get(inp, "location")
    if location:
        readables["input_location"] = location

    # Biosphere flows often have categories; nice for readability
    categories = _safe_get(inp, "categories")
    if categories:
        # categories can be tuple/list; YAML-friendly as list
        readables["input_categories"] = list(categories)

    # Optional: reference product can be useful for technosphere activities
    ref_prod = _safe_get(inp, "reference product")
    if ref_prod:
        readables["input_reference_product"] = ref_prod

    return readables


def export_subcomponents(
    db_name: str,
    activity_codes: Iterable[str],
    out_dir: Path,
) -> None:
    """
    Export selected Brightway activities into one YAML file per activity.

    Adds non-authoritative 'input_*' fields on each exchange for readability:
      - input_name, input_location, input_unit, (biosphere) input_categories, etc.

    Identity stays ONLY:
      - input_db + input_code
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    db = bw.Database(db_name)

    for code in activity_codes:
        act = db.get(code)

        data = {
            "code": act["code"],
            "name": act["name"],
            "unit": act["unit"],
            "location": act.get("location"),
            "reference_product": act.get("reference product"),
            "comment": act.get("comment"),
            "exchanges": [],
        }

        for exc in act.exchanges():
            inp = exc.input
            input_db, input_code = inp.key

            if exc.get("type") == "production":
                continue  # skip production exchange
            if exc.get("type") == "technosphere":
                input_db = "bg" # replace in creation of foreground db by correct background db
            elif exc.get("type") == "biosphere":
                input_db = "bio" # replace in creation of foreground db by correct biosphere db
                
            exc_row: Dict[str, Any] = {
                "type": exc["type"],  # "technosphere" or "biosphere"
                "input_db": input_db,
                "input_code": input_code,
                "amount": float(exc["amount"]),
            }

            # Purely informational/readability fields (ignored by hydration)
            exc_row.update(_format_input_readables(inp))

            data["exchanges"].append(exc_row)

        out_path = out_dir / f"{act['code']}.yaml"
        out_path.write_text(
            yaml.safe_dump(
                data,
                sort_keys=False,
                allow_unicode=True,
            ),
            encoding="utf-8",
        )

        print(f"Exported {act['code']} → {out_path}")


if __name__ == "__main__":
    bw.projects.set_current("pLCA_Trucks_new_try")

    database="fg_library"
    db = bw.Database(database)
    actvity_codes = [act["code"] for act in db]
    print(actvity_codes)
    export_subcomponents(
        db_name=database,
        activity_codes=actvity_codes,
        out_dir=Path("data2/subcomponents"),
    )
