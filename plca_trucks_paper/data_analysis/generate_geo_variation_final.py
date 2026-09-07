"""
Generate final figures and SI tables for Remark 2 (geographical variations).
Matches the style of si_table_s3_lifecycle_stages (Remark 1).

Outputs:
1. plots/Figure_4_geo_variation.png - 4-panel figure for main text
2. tables/si_table_s4_geo_variation_part_a.tex - SI table (categories 1-11)
3. tables/si_table_s4_geo_variation_part_b.tex - SI table (categories 12-22)
4. tables/si_table_s4_geo_variation.csv - Full numeric data 
# TODO think of csv is really needed, delete otherwise!
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from datetime import datetime

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# ============================== CONFIGURATION ==============================

# Directory that contains one pLCA run output
BASE_DIR = Path(__file__).resolve().parent.parent

# Parse command line arguments
parser = argparse.ArgumentParser(description='Generate geographical variation figures and tables')
parser.add_argument('--run-dir', type=str, action='append', default=[],
                    help='Path to run directories (can be specified multiple times)')
args = parser.parse_args()

if not args.run_dir:
    raise ValueError("At least one --run-dir must be provided")

# Use the first run directory (for scripts that need just one)
RUN_DIR = Path(args.run_dir[0])
if not RUN_DIR.exists():
    raise FileNotFoundError(f"Run directory not found: {RUN_DIR}")

YEAR = 2025
SCENARIO = "baseline"

# Trucks - in order for consistent display
TRUCK_IDS = ["ev_390kw_360kwh", "ev_390kw_850kwh", "ice_390kw"]
TRUCK_LABELS = {"ev_390kw_360kwh": "EV360", "ev_390kw_850kwh": "EV850", "ice_390kw": "ICE"}
TRUCK_ORDER = ["EV360", "EV850", "ICE"]  # Order for plots

# Countries
ARCHETYPAL_COUNTRIES = ["PL", "FR", "DE", "SE", "ES", "NO"]
INCLUDE_EV_AVG = True

# Output directories
PLOTS_DIR = BASE_DIR / "Plots"
PAPER_TABLES_DIR = BASE_DIR / "tables"

# Categories to include in main figure (4 selected)
MAIN_CATEGORIES = [
    "ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)",
    "ecoinvent-3.12 - EF v3.1 - ionising radiation: human health - human exposure efficiency relative to u235",
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater - comparative toxic unit for ecosystems (CTUe)",
    "ecoinvent-3.12 - EF v3.1 - particulate matter formation - impact on human health",
]

# EF v3.1 Impact Categories - MAIN 22 only (no subcategories)
# Same as used in S3 tables
EF_V3_1_CATEGORIES = {
    "ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)": {
        "short": "Climate change", "unit": r"kg CO$_2$ eq", "order": 1, "abbrev": "CC"},
    "ecoinvent-3.12 - EF v3.1 - ozone depletion - ozone depletion potential (ODP)": {
        "short": "Ozone depletion", "unit": r"kg CFC-11 eq", "order": 2, "abbrev": "OD"},
    "ecoinvent-3.12 - EF v3.1 - photochemical oxidant formation: human health - tropospheric ozone concentration increase": {
        "short": "Photochemical ozone formation", "unit": r"kg NMVOC eq", "order": 3, "abbrev": "POF"},
    "ecoinvent-3.12 - EF v3.1 - acidification - accumulated exceedance (AE)": {
        "short": "Acidification", "unit": r"mol H$^+$ eq", "order": 4, "abbrev": "AC"},
    "ecoinvent-3.12 - EF v3.1 - eutrophication: terrestrial - accumulated exceedance (AE)": {
        "short": "Eutrophication, terrestrial", "unit": r"mol N eq", "order": 5, "abbrev": "EU-terr"},
    "ecoinvent-3.12 - EF v3.1 - eutrophication: freshwater - fraction of nutrients reaching freshwater end compartment (P)": {
        "short": "Eutrophication, freshwater", "unit": r"kg P eq", "order": 6, "abbrev": "EU-fw"},
    "ecoinvent-3.12 - EF v3.1 - eutrophication: marine - fraction of nutrients reaching marine end compartment (N)": {
        "short": "Eutrophication, marine", "unit": r"kg N eq", "order": 7, "abbrev": "EU-mar"},
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater - comparative toxic unit for ecosystems (CTUe)": {
        "short": "Freshwater ecotoxicity", "unit": r"CTUe", "order": 8, "abbrev": "FET"},
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater, inorganics - comparative toxic unit for ecosystems (CTUe)": {
        "short": "Freshwater ecotoxicity (inorganics)", "unit": r"CTUe", "order": 9, "abbrev": "FET-inorg"},
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater, organics - comparative toxic unit for ecosystems (CTUe)": {
        "short": "Freshwater ecotoxicity (organics)", "unit": r"CTUe", "order": 10, "abbrev": "FET-org"},
    "ecoinvent-3.12 - EF v3.1 - human toxicity: carcinogenic - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, cancer effects", "unit": r"CTUh", "order": 11, "abbrev": "HT-c"},
    "ecoinvent-3.12 - EF v3.1 - human toxicity: carcinogenic, inorganics - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, cancer effects (inorganics)", "unit": r"CTUh", "order": 12, "abbrev": "HT-c-inorg"},
    "ecoinvent-3.12 - EF v3.1 - human toxicity: carcinogenic, organics - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, cancer effects (organics)", "unit": r"CTUh", "order": 13, "abbrev": "HT-c-org"},
    "ecoinvent-3.12 - EF v3.1 - particulate matter formation - impact on human health": {
        "short": "Particulate matter", "unit": r"DALY", "order": 14, "abbrev": "PM"},
    "ecoinvent-3.12 - EF v3.1 - ionising radiation: human health - human exposure efficiency relative to u235": {
        "short": "Ionising radiation", "unit": r"kBq U235 eq", "order": 15, "abbrev": "IR"},
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, non-cancer effects", "unit": r"CTUh", "order": 16, "abbrev": "HT-nc"},
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic, inorganics - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, non-cancer effects (inorganics)", "unit": r"CTUh", "order": 17, "abbrev": "HT-nc-inorg"},
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic, organics - comparative toxic unit for human (CTUh)": {
        "short": "Human toxicity, non-cancer effects (organics)", "unit": r"CTUh", "order": 18, "abbrev": "HT-nc-org"},
    "ecoinvent-3.12 - EF v3.1 - land use - soil quality index": {
        "short": "Land use", "unit": r"Pt", "order": 19, "abbrev": "LU"},
    "ecoinvent-3.12 - EF v3.1 - resource use: fossils - MJ": {
        "short": "Resource use, fossils", "unit": r"MJ", "order": 20, "abbrev": "ER"},
    "ecoinvent-3.12 - EF v3.1 - material resources: metals/minerals - abiotic depletion potential (ADP): elements (ultimate reserves)": {
        "short": "Resource use, minerals and metals", "unit": r"kg Sb eq", "order": 21, "abbrev": "MR"},
    "ecoinvent-3.12 - EF v3.1 - water use - user deprivation potential (deprivation-weighted water consumption)": {
        "short": "Water use", "unit": r"m$^3$ depr", "order": 22, "abbrev": "WU"},
}

ABS_ROLES = {"production", "end-of-life", "maintenance"}

# Stage display names (matching S3)
STAGE_DISPLAY = {
    "Vehicle Production and EoL": "Vehicle",
    "Infrastructure and Maintenance": "Infra.",
    "Non-exhaust emissions": "Non-exhaust",
    "Electricity supply": "El. supply",
    "Fuel production": "Fuel prod.",
    "Exhaust emissions": "Exhaust",
}

# ============================== HELPERS ==============================

def load_results_long(run_dir: Path) -> pd.DataFrame:
    parquet_path = run_dir / "results_long.parquet"
    jsonl_path = run_dir / "results_long.jsonl"
    if parquet_path.exists():
        return pd.read_parquet(parquet_path)
    if jsonl_path.exists():
        return pd.read_json(jsonl_path, lines=True)
    raise FileNotFoundError(f"Missing {parquet_path} and {jsonl_path}")


def load_lifetime_payload_tkm(run_dir: Path, truck_id: str, scenario: str, year: int) -> float:
    cases_dir = run_dir / "cases"
    pattern = f"case_results_{truck_id}_"
    for p in cases_dir.glob(f"{pattern}*{scenario}_{year}.json"):
        with p.open("r", encoding="utf-8") as f:
            payload = json.load(f)
        return float(payload["TruckLifeCycle"]["operation"]["lifetime"]["lifetime_payload_tkm"])
    raise FileNotFoundError(f"No case_results found for {truck_id=} {scenario=} {year=}")


def build_category_per_tkm(df: pd.DataFrame, run_dir: Path, cat_key: str, truck_ids: list[str]) -> pd.DataFrame:
    """Build DataFrame with per-tkm impacts for a category across countries and trucks."""
    tkm_map = {t: load_lifetime_payload_tkm(run_dir, t, SCENARIO, YEAR) for t in truck_ids}
    
    dff = df.query("impact_category == @cat_key and scenario == @SCENARIO").copy()
    dff = dff[dff["truck_id"].isin(truck_ids)].copy()
    dff["lifetime_payload_tkm"] = dff["truck_id"].map(tkm_map)
    dff["value_per_tkm"] = np.where(
        dff["node_role"].isin(ABS_ROLES),
        dff["value"] / dff["lifetime_payload_tkm"],
        dff["value"],
    )
    dff = dff.query("node_role == 'life-cycle'")[["truck_id", "country", "value_per_tkm"]].copy()
    
    countries = list(ARCHETYPAL_COUNTRIES)
    if INCLUDE_EV_AVG:
        countries.append("AVG")
    
    rows = []
    for c in countries:
        for truck_id in truck_ids:
            truck_label = TRUCK_LABELS[truck_id]
            if c == "AVG":
                truck_data = dff.query("truck_id == @truck_id and country != 'GLO'")
                val = float(truck_data["value_per_tkm"].mean()) if not truck_data.empty else np.nan
            else:
                match = dff.query("truck_id == @truck_id and country == @c")
                val = float(match["value_per_tkm"].iloc[0]) if not match.empty else np.nan
            rows.append({"country": c, "truck": truck_label, "impact_per_tkm": val})
    
    return pd.DataFrame(rows)


def latex_escape_text(s: str) -> str:
    """Escape LaTeX special chars for plain text."""
    if s is None:
        return ""
    s = str(s)
    repl = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
        "\\": r"\textbackslash{}",
    }
    for k, v in repl.items():
        s = s.replace(k, v)
    return s


def format_num(x: float, sig_figs: int = 3) -> str:
    """Format number for LaTeX \num{} macro."""
    if x == 0.0:
        return "0"
    ax = abs(x)
    if ax >= 100 or (0 < ax < 0.01):
        return f"{x:.2e}"
    else:
        return f"{x:.3g}"


# ============================== MAIN FIGURE (4 categories) ==============================

def plot_4category_figure(df: pd.DataFrame, run_dir: Path) -> None:
    """Generate 2x2 subfigure with 4 selected categories."""
    fig, axes = plt.subplots(2, 2, figsize=(14, 10), sharex=True)
    
    countries = ARCHETYPAL_COUNTRIES
    n_countries = len(countries)
    n_trucks = len(TRUCK_ORDER)
    
    # Category configurations
    cat_configs = [
        ("Climate change", "ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)", r"kg CO$_2$ eq / tkm", 0, 0),
        ("Ionising radiation", "ecoinvent-3.12 - EF v3.1 - ionising radiation: human health - human exposure efficiency relative to u235", r"kBq U235 eq / tkm", 0, 1),
        ("Freshwater ecotoxicity", "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater - comparative toxic unit for ecosystems (CTUe)", r"CTUe / tkm", 1, 0),
        ("Particulate matter", "ecoinvent-3.12 - EF v3.1 - particulate matter formation - impact on human health", r"DALY / tkm", 1, 1),
    ]
    
    for idx, (cat_short, cat_key, ylabel, row, col) in enumerate(cat_configs):
        ax = axes[row, col]
        df_cat = build_category_per_tkm(df, run_dir, cat_key, TRUCK_IDS)
        
        # Filter to archetypal countries only (no AVG in main figure)
        df_cat = df_cat[df_cat["country"].isin(ARCHETYPAL_COUNTRIES)]
        
        pivot = df_cat.pivot(index="country", columns="truck", values="impact_per_tkm").reindex(countries)
        
        x = np.arange(n_countries)
        width = 0.8 / n_trucks
        
        for i, truck in enumerate(TRUCK_ORDER):
            offset = (i - (n_trucks - 1) / 2) * width
            ax.bar(x + offset, pivot[truck], width, label=truck)
        
        ax.set_ylabel(ylabel, fontsize=15)
        ax.tick_params(axis='y', labelsize=14) 
        ax.set_title(cat_short, fontsize=16)
        ax.set_xticks(x)
        ax.set_xticklabels(countries, fontsize=14)
        
        if row == 1 and col == 1:  # Bottom-right: add legend
            ax.legend(loc='upper right', fontsize=14)
        
        # Add grid for readability
        ax.grid(axis='y', alpha=0.3, linestyle='--')
    
    plt.suptitle("Geographical variation of life-cycle impacts by EF v3.1 category (2025, per tkm)", 
                 fontsize=18, y=0.98)
    plt.tight_layout()
    
    outpath = PLOTS_DIR / "Figure_4_geo_variation.png"
    outpath.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(outpath, dpi=300)
    plt.close()
    print(f"✅ Saved main figure: {outpath}")


# ============================== SI TABLES ==============================

def generate_si_table(df: pd.DataFrame, run_dir: Path) -> None:
    """Generate SI Table S4 with all 22 EF v3.1 categories (matching S3 style).
    
    Format: Category (Unit) | Truck | PL | FR | DE | SE | ES | NO | AVG
    Row blocks: 3 rows per category (EV360, EV850, ICE)
    """
    # Get available categories in order
    available_cats = [
        cat for cat in EF_V3_1_CATEGORIES.keys()
        if cat in df["impact_category"].values
    ]
    
    # Sort by order key
    available_cats = sorted(available_cats, key=lambda x: EF_V3_1_CATEGORIES[x]["order"])
    
    if not available_cats:
        raise ValueError("No categories found!")
    
    # Get country list with display names
    countries = list(ARCHETYPAL_COUNTRIES)
    if INCLUDE_EV_AVG:
        countries.append("AVG")
    
    # Build data for all categories and countries
    all_countries_data = {}
    for cat_key in available_cats:
        df_cat = build_category_per_tkm(df, run_dir, cat_key, TRUCK_IDS)
        cat_info = EF_V3_1_CATEGORIES[cat_key]
        
        # Build a dict: {country: {truck: value}}
        cat_data = {}
        for _, row in df_cat.iterrows():
            country = row["country"]
            truck = row["truck"]
            value = row["impact_per_tkm"]
            if country not in cat_data:
                cat_data[country] = {}
            cat_data[country][truck] = value
        
        all_countries_data[cat_key] = {
            "info": cat_info,
            "data": cat_data
        }
    
    # Write CSV
    csv_rows = []
    for cat_key in available_cats:
        cat_info = EF_V3_1_CATEGORIES[cat_key]
        cat_data = all_countries_data[cat_key]["data"]
        for truck in TRUCK_ORDER:
            for country in countries:
                value = cat_data.get(country, {}).get(truck, np.nan)
                csv_rows.append({
                    "category": cat_info["short"],
                    "abbrev": cat_info["abbrev"],
                    "unit": cat_info["unit"],
                    "truck": truck,
                    "country": country,
                    "impact_per_tkm": value if not pd.isna(value) else None
                })
    df_all = pd.DataFrame(csv_rows)
    csv_path = PAPER_TABLES_DIR / "si_table_s4_geo_variation.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df_all.to_csv(csv_path, index=False)
    print(f"✅ Saved CSV: {csv_path}")
    
    # Split into Part A and Part B (11 + 11)
    split_idx = len(available_cats) // 2
    cats_part_a = available_cats[:split_idx]
    cats_part_b = available_cats[split_idx:]
    
    # Generate Part A
    _generate_single_si_table(all_countries_data, countries, cats_part_a, 
                               PAPER_TABLES_DIR / "si_table_s4_geo_variation_part_a.tex", "a")
    # Generate Part B
    _generate_single_si_table(all_countries_data, countries, cats_part_b,
                               PAPER_TABLES_DIR / "si_table_s4_geo_variation_part_b.tex", "b")


def _generate_single_si_table(all_countries_data: dict, countries: list[str], categories: list[str], 
                               outpath: Path, suffix: str) -> None:
    """Generate a single SI table part matching S3 style.
    
    Format: Category (Unit) | Truck | PL | FR | DE | SE | ES | NO | AVG
    Each category has 3 rows (EV360, EV850, ICE)
    """
    n_countries = len(countries)
    colspec = "ll" + "r" * n_countries  # Cat+Unit, Truck, then countries
    
    # Build header
    country_headers = [latex_escape_text(c) for c in countries]
    header = " & ".join([
        latex_escape_text("Category"),
        latex_escape_text("Truck")
    ] + country_headers) + r" \\"
    
    body_lines = []
    
    for cat_key in categories:
        cat_info = all_countries_data[cat_key]["info"]
        cat_data = all_countries_data[cat_key]["data"]
        
        # First truck row - include category abbreviation only (units in Table 1)
        for i, truck in enumerate(TRUCK_ORDER):
            if i == 0:
                cat_cell = latex_escape_text(cat_info['abbrev'])
            else:
                cat_cell = ""
            
            truck_cell = latex_escape_text(truck)
            
            # Get values for all countries
            data_cells = []
            for country in countries:
                val = cat_data.get(country, {}).get(truck, np.nan)
                if pd.isna(val) or val == 0:
                    data_cells.append("--")
                else:
                    data_cells.append(rf"\num{{{format_num(float(val))}}}")
            
            body_lines.append(" & ".join([cat_cell, truck_cell] + data_cells) + r" \\")
        
        # Add midrule between categories
        if cat_key != categories[-1]:
            body_lines.append(r"\midrule")
    
    tabular = (
        f"\\begin{{tabular}}{{{colspec}}}"
        "\n\\toprule\n"
        + header + "\n"
        "\\midrule\n"
        + "\n".join(body_lines) + "\n"
        "\\bottomrule\n"
        "\\end{tabular}"
    )
    
    # Caption matching S3 style - shortened to reference Table 1 for category definitions
    if suffix == "a":
        caption = (
            "Geographical variation of life-cycle impacts by EF v3.1 category and country, per tkm.\\newline "
            "Categories: see Table \\ref{tab:si_lifecycle_stagesa} for definitions.\\newline "
            "Countries: PL (Poland), FR (France), DE (Germany), SE (Sweden), ES (Spain), NO (Norway), AVG (arithmetic mean across all countries globally)."
        )
        label = "tab:si_geo_variationa"
    else:
        caption = (
            "Geographical variation of life-cycle impacts by EF v3.1 category and country (continued), per tkm.\\newline "
            "See Table \\ref{tab:si_lifecycle_stagesb} for category definitions and Table \\ref{tab:si_geo_variationa} for country codes."
        )
        label = "tab:si_geo_variationb"
    
    latex = (
        "% Requires: \\usepackage{booktabs}\n"
        "% Requires: \\usepackage{siunitx}\n"
        "\\begin{table*}[!t]\n"
        "\\centering\n"
        "\\footnotesize\n"
        "\\setlength{\\tabcolsep}{4pt}\n"
        "\\sisetup{detect-all,group-digits=false}\n"
        f"\\caption{{{caption}}}"
        f"\\label{{{label}}}\n"
        + tabular
        + "\n\\end{table*}\n"
    )
    
    outpath.parent.mkdir(parents=True, exist_ok=True)
    outpath.write_text(latex, encoding="utf-8")
    print(f"✅ Saved SI table: {outpath}")


# ============================== MAIN ==============================

def main() -> None:
    print("Loading data...")
    df = load_results_long(RUN_DIR)
    
    print("\nGenerating main figure (4 categories)...")
    plot_4category_figure(df, RUN_DIR)
    
    print("\nGenerating SI tables...")
    generate_si_table(df, RUN_DIR)
    
    print("\n✅ All done! Section 3.2 outputs generated.")


if __name__ == "__main__":
    main()
