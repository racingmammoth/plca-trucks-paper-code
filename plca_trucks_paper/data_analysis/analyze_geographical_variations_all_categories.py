from __future__ import annotations

import argparse
import json
from pathlib import Path
from datetime import datetime

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# ============================== USER EDITS ==============================

# Directory that contains one pLCA run output (with results_long.* and the "cases/" folder)
BASE_DIR = Path(__file__).resolve().parent.parent

# Parse command line arguments
parser = argparse.ArgumentParser(description='Analyze geographical variations across all categories')
parser.add_argument('--run-dir', type=str, action='append', default=[],
                    help='Path to run directories (can be specified multiple times)')
args = parser.parse_args()

if not args.run_dir:
    raise ValueError("At least one --run-dir must be provided")

# Use the first run directory (for scripts that need just one)
RUN_DIR = Path(args.run_dir[0])
if not RUN_DIR.exists():
    raise FileNotFoundError(f"Run directory not found: {RUN_DIR}")

YEAR = 2025  # SSP2 scenario year - NOT the run timestamp
SCENARIO = "baseline"

# Include ALL three trucks
TRUCK_IDS = ["ev_390kw_360kwh", "ev_390kw_850kwh", "ice_390kw"]
TRUCK_LABELS = {"ev_390kw_360kwh": "EV360", "ev_390kw_850kwh": "EV850", "ice_390kw": "ICE"}

# Archetypal countries (ISO2 / ecoinvent location codes)
ARCHETYPAL_COUNTRIES = ["PL", "FR", "DE", "SE", "ES", "NO"]

# Add an "AVG" pseudo-country = mean across all non-GLO countries
INCLUDE_EV_AVG = True

# Where to write figures (created if missing) - use root-level Plots/ for consistency
FIG_DIR = Path(__file__).resolve().parent.parent / "Plots" / "fig_geo_variation_all_categories"

# ======================================================================

# EF v3.1 Impact Categories - complete list
EF_V3_1_CATEGORIES = {
    # Climate and air
    "ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)": {
        "short": "Climate change",
        "unit": r"kg CO$_2$ eq",
    },
    "ecoinvent-3.12 - EF v3.1 - climate change: biogenic - global warming potential (GWP100)": {
        "short": "Climate change, biogenic",
        "unit": r"kg CO$_2$ eq",
    },
    "ecoinvent-3.12 - EF v3.1 - climate change: fossil - global warming potential (GWP100)": {
        "short": "Climate change, fossil",
        "unit": r"kg CO$_2$ eq",
    },
    "ecoinvent-3.12 - EF v3.1 - climate change: land use and land use change - global warming potential (GWP100)": {
        "short": "Climate change, LULUC",
        "unit": r"kg CO$_2$ eq",
    },
    "ecoinvent-3.12 - EF v3.1 - ozone depletion - ozone depletion potential (ODP)": {
        "short": "Ozone depletion",
        "unit": r"kg CFC-11 eq",
    },
    "ecoinvent-3.12 - EF v3.1 - photochemical oxidant formation: human health - tropospheric ozone concentration increase": {
        "short": "Photochemical ozone formation",
        "unit": r"kg NMVOC eq",
    },
    # Human health
    "ecoinvent-3.12 - EF v3.1 - human toxicity: carcinogenic - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, cancer effects",
        "unit": r"CTUh",
    },
    "ecoinvent-3.12 - EF v3.1 - human toxicity: carcinogenic, inorganics - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, cancer effects (inorganics)",
        "unit": r"CTUh",
    },
    "ecoinvent-3.12 - EF v3.1 - human toxicity: carcinogenic, organics - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, cancer effects (organics)",
        "unit": r"CTUh",
    },
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, non-cancer effects",
        "unit": r"CTUh",
    },
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic, inorganics - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, non-cancer effects (inorganics)",
        "unit": r"CTUh",
    },
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic, organics - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, non-cancer effects (organics)",
        "unit": r"CTUh",
    },
    "ecoinvent-3.12 - EF v3.1 - particulate matter formation - impact on human health": {
        "short": "Particulate matter",
        "unit": r"DALY",
    },
    "ecoinvent-3.12 - EF v3.1 - ionising radiation: human health - human exposure efficiency relative to u235": {
        "short": "Ionising radiation",
        "unit": r"kBq U235 eq",
    },
    # Ecosystem health
    "ecoinvent-3.12 - EF v3.1 - acidification - accumulated exceedance (AE)": {
        "short": "Acidification",
        "unit": r"mol H$^+$ eq",
    },
    "ecoinvent-3.12 - EF v3.1 - eutrophication: terrestrial - accumulated exceedance (AE)": {
        "short": "Eutrophication, terrestrial",
        "unit": r"mol N eq",
    },
    "ecoinvent-3.12 - EF v3.1 - eutrophication: freshwater - fraction of nutrients reaching freshwater end compartment (P)": {
        "short": "Eutrophication, freshwater",
        "unit": r"kg P eq",
    },
    "ecoinvent-3.12 - EF v3.1 - eutrophication: marine - fraction of nutrients reaching marine end compartment (N)": {
        "short": "Eutrophication, marine",
        "unit": r"kg N eq",
    },
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater - comparative toxic unit for ecosystems (CTUe)": {
        "short": "Freshwater ecotoxicity",
        "unit": r"CTUe",
    },
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater, inorganics - comparative toxic unit for ecosystems (CTUe)": {
        "short": "Freshwater ecotoxicity (inorganics)",
        "unit": r"CTUe",
    },
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater, organics - comparative toxic unit for ecosystems (CTUe)": {
        "short": "Freshwater ecotoxicity (organics)",
        "unit": r"CTUe",
    },
    "ecoinvent-3.12 - EF v3.1 - land use - soil quality index": {
        "short": "Land use",
        "unit": r"Pt",
    },
    # Resource use
    "ecoinvent-3.12 - EF v3.1 - resource use: fossils - MJ": {
        "short": "Resource use, fossils",
        "unit": r"MJ",
    },
    "ecoinvent-3.12 - EF v3.1 - energy resources: non-renewable - abiotic depletion potential (ADP): fossil fuels": {
        "short": "Resource use, fossils",
        "unit": r"MJ",
    },
    "ecoinvent-3.12 - EF v3.1 - material resources: metals/minerals - abiotic depletion potential (ADP): elements (ultimate reserves)": {
        "short": "Resource use, minerals and metals",
        "unit": r"kg Sb eq",
    },
    "ecoinvent-3.12 - EF v3.1 - water use - user deprivation potential (deprivation-weighted water consumption)": {
        "short": "Water use",
        "unit": r"m$^3$ depr",
    },
}

# Roles with absolute impacts (need to divide by lifetime tkm)
ABS_ROLES = {"production", "end-of-life", "maintenance"}


# ======================================================================


def load_results_long(run_dir: Path) -> pd.DataFrame:
    """Load the long-form results file produced by the pipeline."""
    parquet_path = run_dir / "results_long.parquet"
    jsonl_path = run_dir / "results_long.jsonl"

    if parquet_path.exists():
        return pd.read_parquet(parquet_path)
    if jsonl_path.exists():
        return pd.read_json(jsonl_path, lines=True)

    raise FileNotFoundError(f"Missing {parquet_path} and {jsonl_path}")


def _case_filename(truck_id: str, country: str, scenario: str, year: int) -> str:
    return f"case_results_{truck_id}_{country}_{scenario}_{year}.json"


def load_lifetime_payload_tkm(run_dir: Path, truck_id: str, scenario: str, year: int) -> float:
    """Lifetime payload tkm is constant across countries; read any country file that exists."""
    cases_dir = run_dir / "cases"
    pattern = f"case_results_{truck_id}_"  # prefix match
    for p in cases_dir.glob(f"{pattern}*_{scenario}_{year}.json"):
        with p.open("r", encoding="utf-8") as f:
            payload = json.load(f)
        tkm = payload["TruckLifeCycle"]["operation"]["lifetime"]["lifetime_payload_tkm"]
        return float(tkm)
    raise FileNotFoundError(f"No case_results found for {truck_id=} {scenario=} {year=} in {cases_dir}")


def build_category_per_tkm(
    df: pd.DataFrame, run_dir: Path, impact_category: str, truck_ids: list[str]
) -> pd.DataFrame:
    """Return life-cycle impact per tkm for specified category and trucks (country-specific).
    
    Generalized version of build_ghg_per_tkm that works for any impact category.
    """
    # Load lifetime tkm for each truck
    tkm_map = {}
    for truck_id in truck_ids:
        tkm_map[truck_id] = load_lifetime_payload_tkm(run_dir, truck_id, SCENARIO, YEAR)

    # Filter to our category, scenario, and trucks
    dff = df.query("impact_category == @impact_category and scenario == @SCENARIO").copy()
    dff = dff[dff["truck_id"].isin(truck_ids)].copy()

    # Compute per-tkm for roles that are absolute
    dff["lifetime_payload_tkm"] = dff["truck_id"].map(tkm_map)
    dff["value_per_tkm"] = np.where(
        dff["node_role"].isin(ABS_ROLES),
        dff["value"] / dff["lifetime_payload_tkm"],
        dff["value"],
    )

    # Use only life-cycle total
    dff = dff.query("node_role == 'life-cycle'")[["truck_id", "country", "value_per_tkm"]].copy()

    # Build output DataFrame with one row per (country, truck)
    countries = list(ARCHETYPAL_COUNTRIES)
    if INCLUDE_EV_AVG:
        countries.append("AVG")

    rows = []
    for c in countries:
        for truck_id in truck_ids:
            truck_label = TRUCK_LABELS.get(truck_id, truck_id)
            if c == "AVG":
                # Mean across all non-GLO countries for this truck
                truck_data = dff.query("truck_id == @truck_id and country != 'GLO'")
                val = float(truck_data["value_per_tkm"].mean()) if not truck_data.empty else np.nan
            else:
                match = dff.query("truck_id == @truck_id and country == @c")
                val = float(match["value_per_tkm"].iloc[0]) if not match.empty else np.nan
            
            rows.append({"country": c, "truck": truck_label, "impact_per_tkm": val})

    out = pd.DataFrame(rows)
    return out


def plot_category_bars(
    df_cat: pd.DataFrame, 
    outpath: Path, 
    category_short: str, 
    category_unit: str,
    ylabel: str | None = None
) -> None:
    """Grouped bar chart: all trucks by country for a single impact category."""
    countries = df_cat["country"].drop_duplicates().tolist()
    trucks = sorted(df_cat["truck"].unique().tolist())
    n_trucks = len(trucks)
    
    # Pivot to get stable bar order
    pivot = df_cat.pivot(index="country", columns="truck", values="impact_per_tkm").reindex(countries)

    x = np.arange(len(countries))
    width = 0.8 / n_trucks  # Adjust width based on number of trucks

    plt.figure(figsize=(12, 5))
    
    for i, truck in enumerate(trucks):
        offset = (i - (n_trucks - 1) / 2) * width
        plt.bar(x + offset, pivot[truck], width, label=truck)

    plt.xticks(x, countries)
    
    # Use provided ylabel or construct from category
    if ylabel:
        plt.ylabel(ylabel)
    else:
        plt.ylabel(f"{category_short} ({category_unit} / tkm)")
    
    plt.legend()
    plt.tight_layout()
    plt.savefig(outpath, dpi=300)
    plt.close()
    
    print(f"  Saved: {outpath.name}")


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    df = load_results_long(RUN_DIR)

    # Get list of EF v3.1 categories that exist in the data
    available_categories = [
        cat for cat in EF_V3_1_CATEGORIES.keys()
        if cat in df["impact_category"].values
    ]
    
    if not available_categories:
        raise ValueError("No EF v3.1 categories found in results!")
    
    print(f"Found {len(available_categories)} EF v3.1 categories in data")
    print(f"Generating plots for all categories...\n")

    # Generate a plot for each category
    for cat_key, cat_info in EF_V3_1_CATEGORIES.items():
        if cat_key not in available_categories:
            print(f"  Skipping {cat_info['short']}: not in results")
            continue
            
        df_cat = build_category_per_tkm(df, RUN_DIR, cat_key, TRUCK_IDS)
        
        # Print tidy table for sanity checking
        print(f"\n=== {cat_info['short']} ({cat_info['unit']}) ===")
        pivot = df_cat.pivot(index="country", columns="truck", values="impact_per_tkm")
        print(pivot.round(6))
        
        # Generate plot
        outpath = FIG_DIR / f"{cat_info['short'].replace(' ', '_').replace(',', '').replace('(', '').replace(')', '')}_by_country.png"
        plot_category_bars(
            df_cat, 
            outpath, 
            cat_info["short"], 
            cat_info["unit"],
            ylabel=f"{cat_info['short']} ({cat_info['unit']} / tkm)"
        )

    # Also write combined CSV for all categories
    all_data = []
    for cat_key, cat_info in EF_V3_1_CATEGORIES.items():
        if cat_key not in available_categories:
            continue
        df_cat = build_category_per_tkm(df, RUN_DIR, cat_key, TRUCK_IDS)
        df_cat["category"] = cat_info["short"]
        df_cat["unit"] = cat_info["unit"]
        all_data.append(df_cat)
    
    if all_data:
        df_all = pd.concat(all_data, ignore_index=True)
        df_all.to_csv(FIG_DIR / "all_categories_by_country.csv", index=False)
        print(f"\nWrote combined CSV: all_categories_by_country.csv")

    print(f"\n✅ All figures and tables written to: {FIG_DIR}")
    print(f"   Total categories processed: {len(available_categories)}")


if __name__ == "__main__":
    main()
