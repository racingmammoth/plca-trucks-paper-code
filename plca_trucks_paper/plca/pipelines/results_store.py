# plca/pipelines/results_store.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, Mapping
import json
import pandas as pd


# -------------------------
# Data model
# -------------------------

@dataclass(frozen=True)
class ResultRow:
    truck_id: str
    scenario: str
    year: int
    country: str          # ISO2 or "GLO"
    scope: str            # "country" or "global"
    impact_category: str  # LCIA method
    node_code: str
    node_name: str
    node_role: str
    value: float
    case_file: str
    reference_node: str

    def to_jsonable(self) -> Dict[str, Any]:
        return {
            "truck_id": self.truck_id,
            "scenario": self.scenario,
            "year": self.year,
            "country": self.country,
            "scope": self.scope,
            "impact_category": self.impact_category,
            "node_code": self.node_code,
            "node_name": self.node_name,
            "node_role": self.node_role,
            "value": self.value,
            "case_file": self.case_file,
            "reference_node": self.reference_node,
        }


# -------------------------
# Flattening logic
# -------------------------

def iter_result_rows(
    *,
    results: Mapping[str, Mapping[str, float]],
    truck_id: str,
    scenario: str,
    year: int,
    country: str,
    scope: str,
    case_file: str,
    reference_node: str,
    node_codes_to_name_role: dict[str, dict[str, str]]
) -> Iterator[ResultRow]:
    """
    Yield flat result rows.

    Expected input shape:
        results[stage][node_code] = value
    """
    for impact_category, ic_results in results.items():
        for node_code, value in ic_results.items():
            yield ResultRow(
                truck_id=str(truck_id),
                scenario=str(scenario),
                year=int(year),
                country=str(country),
                scope=str(scope),
                impact_category=str(impact_category),
                node_code=str(node_code),
                node_name=node_codes_to_name_role[node_code]["name"],
                node_role=node_codes_to_name_role[node_code]["role"],
                value=float(value),
                case_file=str(case_file),
                reference_node=str(reference_node),
            )


# -------------------------
# IO helpers
# -------------------------

def append_jsonl(path: Path, rows: Iterable[ResultRow]) -> None:
    """Append rows to a JSONL file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row.to_jsonable(), ensure_ascii=False) + "\n")


def write_cases_index(path: Path, index: Mapping[str, Mapping[str, Any]]) -> None:
    """Write a JSON index file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")


def finalize_parquet(jsonl_path: Path, parquet_path: Path) -> None:
    """Convert JSONL -> Parquet for fast analysis."""
    df = pd.read_json(jsonl_path, lines=True)
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(parquet_path, index=False)
