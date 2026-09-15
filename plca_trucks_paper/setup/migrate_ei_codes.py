from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List
import yaml
import bw2data as bd


def migrate_file(db: bd.Database, src_path: Path, dst_path: Path, issues: List[Dict[str, Any]]) -> None:
    """
    Read YAML from src_path, migrate codes, write migrated YAML to dst_path.
    Does not modify src_path.
    """
    raw = yaml.safe_load(src_path.read_text(encoding="utf-8"))

    for e in raw.get("exchanges", []):
        if e["type"] != "technosphere":
            continue  # migration only for EI technosphere exchanges

        new_acts = [
            act for act in db
            if act["name"] == e["input_name"]
            and act.get("location") == e.get("input_location")
            and act.get("reference product") == e.get("input_reference_product")
            and act.get("unit") == e.get("input_unit")
        ]

        if len(new_acts) != 1:
            issue: Dict[str, Any] = {
                "file": str(src_path),
                "matches": len(new_acts),
                "exchange": {
                    "input_name": e.get("input_name"),
                    "input_location": e.get("input_location"),
                    "input_reference_product": e.get("input_reference_product"),
                    "input_unit": e.get("input_unit"),
                    "old_input_db": e.get("input_db"),
                    "old_input_code": e.get("input_code"),
                    "amount": e.get("amount"),
                },
            }

            # For ambiguous matches, store a few candidates to help manual resolution
            if len(new_acts) > 1:
                issue["candidates"] = [
                    {
                        "code": act.get("code"),
                        "name": act.get("name"),
                        "location": act.get("location"),
                        "reference_product": act.get("reference product"),
                        "unit": act.get("unit"),
                    }
                    for act in new_acts[:25]
                ]

            issues.append(issue)
            continue  # leave original input_code unchanged

        e["input_code"] = new_acts[0]["code"]

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text(
        yaml.safe_dump(raw, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


if __name__ == "__main__":
    bd.projects.set_current("pLCA_ei310_trucks")

    db = bd.Database("ecoinvent-3.10-cutoff")

    src_root = Path("data")
    dst_root = Path("data_migrated")


    issues: List[Dict[str, Any]] = []

    for src in sorted(src_root.rglob("*.yaml")):
        rel = src.relative_to(src_root)
        dst = dst_root / rel
        migrate_file(db, src, dst, issues)
        print(f"Migrated {src} -> {dst}")

    # Write issues log
    log_path = dst_root / "migration_issues.yaml"
    log_path.write_text(
        yaml.safe_dump(
            {"issues": issues, "count": len(issues)},
            sort_keys=False,
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    print(f"Wrote migration issues log: {log_path} (count={len(issues)})")
