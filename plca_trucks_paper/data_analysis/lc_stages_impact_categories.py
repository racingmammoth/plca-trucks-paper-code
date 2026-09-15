from __future__ import annotations

import argparse
from pathlib import Path
from datetime import datetime

import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import json

#### CONSTANTS ####

BASE_DIR = Path(__file__).resolve().parent.parent
PAPER_PLOTS_DIR = BASE_DIR / "Plots"
PAPER_TABLES_DIR = BASE_DIR / "tables"

# Parse command line arguments
parser = argparse.ArgumentParser(description='Generate life cycle stages impact categories plots and tables')
parser.add_argument('--run-dir', type=str, action='append', default=[],
                    help='Path to run directories (can be specified multiple times)')
args = parser.parse_args()

if not args.run_dir:
    raise ValueError("At least one --run-dir must be provided")

# Use the first run directory (for scripts that need just one)
RUN_DIR = Path(args.run_dir[0])
if not RUN_DIR.exists():
    raise FileNotFoundError(f"Run directory not found: {RUN_DIR}")

# TODO: Centralize impact category dictionaries - currently duplicated in:
# - lc_stages_impact_categories.py
# - lc_stages_impact_categories_compact_plot.py
# - lc_stages_impact_categories_refactored.py
# - decide on one dir in which all results go!
# Consider creating a shared config module (e.g., config/impact_categories.py)

IMPACT_CATEGORY_IMPACT_MAP = {
    "ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)": "Climate change",
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater - comparative toxic unit for ecosystems (CTUe)": "Freshwater ecotoxicity",
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic - comparative toxic unit for human (CTUh)": "Human toxicity (non-carcinogenic)",
    "ecoinvent-3.12 - EF v3.1 - land use - soil quality index": "Land Use",
    "ecoinvent-3.12 - EF v3.1 - particulate matter formation - impact on human health": "PM impact on health",
    "ecoinvent-3.12 - EF v3.1 - material resources: metals/minerals - abiotic depletion potential (ADP): elements (ultimate reserves)": "ADP metals/minerals",
}

COLOR_MAPPING = {
    "veh_prod_eol": "#e377c2",       # Pink
    "infra_and_maint": "#9467bd",    # Purple
    "el_supply": "#1f77b4",          # Blue
    "fuel_prod": "#ff7f0e",          # Orange
    "ne_emissions": "#7f7f7f",       # Gray
    "exhaust-emissions": "#d62728",  # Red
}

analyzed_categories = IMPACT_CATEGORY_IMPACT_MAP.keys()

# EF v3.1 Impact Categories - complete list for SI Table S1
# Using actual category names from the LCA data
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

ROLE_MAP = {
    'el_supply':            "Electricity supply",
    'fuel_prod':            "Fuel production",
    'exhaust-emissions':    "Exhaust emissions",
    'life-cycle':           "Life cycle",
    'infra_and_maint':      "Infrastructure and Maintenance",
    'ne_emissions':         "Non-exhaust emissions",
    'veh_prod_eol':         "Vehicle Production and EoL"
}

# List of roles with absolute impacts (instead of per tkm)
ABS_ROLES = {'veh_prod_eol', 'maint'}


TRUCK_LABEL_MAP = {
    "ev_390kw_360kwh": "EV360",
    "ev_390kw_850kwh": "EV850",
    "ice_390kw": "ICE",
}


#### FUNCTIONS ####


def load_results_long(run_dir: Path) -> pd.DataFrame:
    """Load results from parquet or jsonl file. Shared with other analysis scripts."""
    parquet_path = run_dir / "results_long.parquet"
    jsonl_path = run_dir / "results_long.jsonl"

    if jsonl_path.exists():
        return pd.read_json(jsonl_path, lines=True)
    if parquet_path.exists():
        try:
            return pd.read_parquet(parquet_path)
        except ImportError:
            raise ImportError("pyarrow or fastparquet required for parquet support. Install with: pip install pyarrow")

    raise FileNotFoundError(f"Missing {parquet_path} and {jsonl_path}")


def load_case_payload_tkm(run_dir: Path, df: pd.DataFrame, year: int, scenario: str):
    truck_ids = np.unique(df["truck_id"].values)
    scenarios = np.unique(df["scenario"].values)

    rows = []
    for truck_id in truck_ids:
        for scenario in scenarios:
            # arbitrary country, payload same for all
            rel = (
                f"case_results_{truck_id}_DK_{scenario}_{year}.json"
                if truck_id.startswith("ev")
                else f"case_results_{truck_id}_DK_{scenario}_{year}.json"
            )
            p = run_dir / "cases" / rel
            with p.open("r", encoding="utf-8") as f:
                payload = json.load(f)
                tkm = payload["TruckLifeCycle"]["operation"]["lifetime"]["lifetime_payload_tkm"]
                rows.append(
                    {"truck_id": truck_id, "scenario": scenario, "lifetime_payload_tkm": float(tkm)}
                )
    return pd.DataFrame(rows)


# ---------- LaTeX table helpers (robust, code-side only) ----------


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


def _format_num_for_num_macro(x: float, sig_figs: int = 3) -> str:
    """
    Format numbers for siunitx \\num{...}.
    - Uses scientific notation for |x| >= 100 or 0 < |x| < 0.01 (avoids awkward formats like 2.79e+01)
    - Uses fixed notation otherwise
    - Always uses 3 significant digits
    """
    if x == 0.0:
        return "0"
    ax = abs(x)
    if ax >= 100 or (0 < ax < 0.01):
        return f"{x:.2e}"  # 2 decimal places in exponent = 3 sig figs
    else:
        return f"{x:.3g}"  # 3 significant digits


def to_latex_numtable_with_units(
    df: pd.DataFrame,
    units_map: dict[str, str],
    caption_latex: str,
    label: str,
    path: Path,
    row_label: str = "Impact category",
    unit_label: str = "Unit (per tkm)",
    fontsize: str = r"\small",
    tabcolsep_pt: float = 4.0,
    sig_figs: int = 3,
):
    """
    Totals table:
      rows: impact categories
      cols: Unit + trucks (numeric)
    Uses \\num{...} for numeric cells (robust across siunitx versions).

    LaTeX requirements:
      \\usepackage{booktabs}
      \\usepackage{siunitx}
    """
    df2 = df.copy().replace([np.inf, -np.inf], np.nan)

    # Units column derived from row index
    df2.insert(0, unit_label, [units_map.get(str(idx), "") for idx in df2.index])

    # Numeric columns = everything except unit column
    num_cols = [c for c in df2.columns if c != unit_label]

    colspec = "ll" + "r" * len(num_cols)
    header = " & ".join(
        [latex_escape_text(row_label), latex_escape_text(unit_label)]
        + [latex_escape_text(str(c)) for c in num_cols]
    ) + r" \\"

    body = []
    for idx, row in df2.iterrows():
        cells = [latex_escape_text(idx), str(row[unit_label])]
        for c in num_cols:
            v = row[c]
            if pd.isna(v):
                cells.append("--")
            else:
                xf = float(v)
                cells.append(rf"\num{{{_format_num_for_num_macro(xf, sig_figs=sig_figs)}}}")
        body.append(" & ".join(cells) + r" \\")

    tabular = (
        f"\\begin{{tabular}}{{{colspec}}}\n"
        "\\toprule\n"
        f"{header}\n"
        "\\midrule\n"
        + "\n".join(body) + "\n"
        "\\bottomrule\n"
        "\\end{tabular}"
    )

    latex = (
        "% Requires: \\usepackage{booktabs}\n"
        "% Requires: \\usepackage{siunitx}\n"
        "% Requires: \\usepackage{graphicx}  % for \\resizebox (stage table)\n"
        "\\begin{table}[!t]\n"
        "\\centering\n"
        f"{fontsize}\n"
        f"\\setlength{{\\tabcolsep}}{{{tabcolsep_pt}pt}}\n"
        "\\sisetup{detect-all,group-digits=false}\n"
        f"\\caption{{{caption_latex}}}\n"
        f"\\label{{{label}}}\n"
        + tabular + "\n"
        "\\end{table}\n"
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(latex, encoding="utf-8")


def to_latex_stage_table_leftgroup_with_units(
    df: pd.DataFrame,
    units_map: dict[str, str],
    caption_latex: str,
    label: str,
    path: Path,
    col_title_map: dict[str, str],
    group_title_map: dict[str, str],
    item_title_map: dict[str, str],
    fontsize: str = r"\footnotesize",
    tabcolsep_pt: float = 3.0,
    sig_figs: int = 3,
    use_resizebox: bool = True,
):
    """
    Stage breakdown table (Table 3) with left grouping:

      Impact category | Unit (per tkm) | Truck | Veh. | Infra. | Maint. | Non-exh. | Energy | Exhaust | EoL

    For each impact category, prints 3 truck rows, blanking the category & unit on rows 2/3.
    Inserts a \\midrule between categories.

    Expects df index = MultiIndex (impact_category, truck)
    LaTeX requirements:
      \\usepackage{booktabs}
      \\usepackage{siunitx}
      \\usepackage{graphicx}  (for \\resizebox)
    """
    df2 = df.copy().replace([np.inf, -np.inf], np.nan)

    if not isinstance(df2.index, pd.MultiIndex) or df2.index.nlevels < 2:
        raise ValueError("Expected MultiIndex (impact_category, truck) for stage table.")

    stages = list(df2.columns)
    stage_headers = [col_title_map.get(str(c), str(c)) for c in stages]

    colspec = "lll" + "r" * len(stages)

    header = (
        "Impact category & Unit (per tkm) & Truck & "
        + " & ".join(latex_escape_text(h) for h in stage_headers)
        + r" \\"
    )

    body_lines: list[str] = []
    categories = list(dict.fromkeys(df2.index.get_level_values(0)))

    for cat in categories:
        cat_disp = group_title_map.get(str(cat), str(cat))
        unit_disp = units_map.get(str(cat), "")

        sub = df2.xs(cat, level=0)  # index: truck

        rows = list(sub.iterrows())  # [(truck, row), ...] in order
        mid_i = len(rows) // 2       # for 3 rows -> 1

        for i, (truck, row) in enumerate(rows):
            truck_disp = item_title_map.get(str(truck), str(truck))

            # put category + unit ONLY in the middle row
            cat_cell = latex_escape_text(cat_disp) if i == mid_i else ""
            unit_cell = unit_disp if i == mid_i else ""   # IMPORTANT: do NOT escape unit (LaTeX)

            cells = [cat_cell, unit_cell, latex_escape_text(truck_disp)]
            for v in row.values:
                if pd.isna(v):
                    cells.append("--")
                else:
                    xf = float(v)
                    cells.append(rf"\num{{{_format_num_for_num_macro(xf, sig_figs=sig_figs)}}}")
            body_lines.append(" & ".join(cells) + r" \\")
        body_lines.append(r"\midrule")

    # Drop last midrule
    if body_lines and body_lines[-1] == r"\midrule":
        body_lines = body_lines[:-1]

    tabular = (
        f"\\begin{{tabular}}{{{colspec}}}\n"
        "\\toprule" + "\n"
        + header + "\n"
        "\midrule" + "\n"
        + "\n".join(body_lines) + "\n"
        "\\bottomrule" + "\n"
        "\end{tabular}"
    )

    if use_resizebox and len(stages) >= 5:
        tabular = r"\resizebox{\textwidth}{!}{" + "\n" + tabular + "\n}"

    latex = (
        "% Requires: \\usepackage{booktabs}\n"
        "% Requires: \\usepackage{siunitx}\n"
        "% Requires: \\usepackage{graphicx}  % for \\resizebox (stage table)\n"
        "\\begin{table}[!t]\n"
        "\\centering\n"
        f"{fontsize}\n"
        f"\\setlength{{\\tabcolsep}}{{{tabcolsep_pt}pt}}\n"
        "\\sisetup{detect-all,group-digits=false}\n"
        f"\\caption{{{caption_latex}}}\n"
        f"\\label{{{label}}}\n"
        + tabular + "\n"
        "\\end{table}\n"
        )


    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(latex, encoding="utf-8")


# =============================================================================
# SI TABLE S1 GENERATION (for Remark 1 - all EF v3.1 categories)
# =============================================================================


def process_all_ef_categories(run_dir: Path, year: int, scenario: str) -> pd.DataFrame:
    """Process results for ALL EF v3.1 categories for SI Table S1."""
    df = load_results_long(run_dir)
    payload_df = load_case_payload_tkm(run_dir, df, year, scenario)

    # Match the plot's data handling: use country-averaged non-GLO + GLO
    # This ensures plot and table use the same data source
    df_country_avg = (
        df.query("country != 'GLO'")
        .groupby(["truck_id", "scenario", "impact_category", "node_role"], as_index=False)["value"]
        .mean()
        .assign(country="AVG")
    )
    df_global = df.query("country == 'GLO'").copy()
    df_aggr = pd.concat([df_country_avg, df_global], ignore_index=True)
    
    df_merged = df_aggr.merge(payload_df, on=["truck_id", "scenario"])
    df_filtered = df_merged.query("scenario == @scenario").copy()

    # Aggregate climate change subcategories into main "Climate change" category
    # Per Alexis: do NOT consider subcategories for climate change
    # FIX: Remove aggregate category first to avoid double-counting when subcategories are mapped to it
    climate_main = "ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)"
    climate_subcats = [
        "ecoinvent-3.12 - EF v3.1 - climate change: biogenic - global warming potential (GWP100)",
        "ecoinvent-3.12 - EF v3.1 - climate change: fossil - global warming potential (GWP100)",
        "ecoinvent-3.12 - EF v3.1 - climate change: land use and land use change - global warming potential (GWP100)",
    ]
    
    # Remove aggregate category to prevent double-counting
    df_filtered = df_filtered[df_filtered["impact_category"] != climate_main].copy()
    
    # Map subcategories to main climate change category
    for subcat in climate_subcats:
        mask = df_filtered["impact_category"] == subcat
        if mask.any():
            df_filtered.loc[mask, "impact_category"] = climate_main

    # Get all EF v3.1 categories that exist in the data
    available_ef_keys = [
        key for key in EF_V3_1_CATEGORIES.keys()
        if key in df_filtered["impact_category"].values
    ]

    df_filtered = df_filtered[df_filtered["impact_category"].isin(available_ef_keys)].copy()

    # Aggregate multiple entries per (truck, category, role)
    # Preserve lifetime_payload_tkm through groupby to avoid incorrect re-merge
    df_agg = df_filtered.groupby(
        ["truck_id", "impact_category", "node_role"], as_index=False
    ).agg({
        "value": "sum",
        "lifetime_payload_tkm": "first"
    })

    # Calculate per-tkm values (same logic as original)
    df_agg["value_per_tkm"] = np.where(
        df_agg["node_role"].isin(ABS_ROLES),
        df_agg["value"] / df_agg["lifetime_payload_tkm"],
        df_agg["value"],
    )

    # Combine infra and maint
    group_cols = ["truck_id", "impact_category", "lifetime_payload_tkm"]
    filtered = df_agg[df_agg["node_role"].isin(["infra", "maint"])].copy()
    result = (
        filtered.groupby(group_cols, as_index=False)
        .agg({"value": "sum", "value_per_tkm": "sum", "node_role": lambda x: "infra_and_maint"})
    )
    other_rows = df_agg[~df_agg["node_role"].isin(["infra", "maint"])]
    df_agg = pd.concat([result, other_rows], ignore_index=True)

    # Map energy-upstream to el_supply/fuel_prod (CORRECT mapping for SI table)
    energy_supply_mask = df_agg["node_role"] == "energy-upstream"
    df_agg.loc[energy_supply_mask, "node_role"] = df_agg.loc[energy_supply_mask, "truck_id"].map(
        lambda t: "el_supply" if t.startswith("ev") else "fuel_prod"
    )

    # Map to short category names
    df_agg["impact_category"] = df_agg["impact_category"].map(
        lambda x: EF_V3_1_CATEGORIES.get(x, {}).get("short", x)
    )

    # Map truck IDs and node roles to display names
    df_agg["truck_id"] = df_agg["truck_id"].map(lambda x: TRUCK_LABEL_MAP.get(x, x))
    df_agg["node_role"] = df_agg["node_role"].map(lambda x: ROLE_MAP.get(x, x))

    # Remove life-cycle if present
    df_agg = df_agg[df_agg["node_role"] != "Life cycle"].copy()

    return df_agg[["truck_id", "impact_category", "node_role", "value_per_tkm"]]


# Abbreviations for SI table to reduce width
CATEGORY_ABBREVIATIONS = {
    "Acidification": "AC",
    "Climate change": "CC",
    "Eutrophication, freshwater": "EU-fw",
    "Eutrophication, marine": "EU-mar",
    "Eutrophication, terrestrial": "EU-terr",
    "Freshwater ecotoxicity": "FET",
    "Freshwater ecotoxicity (inorganics)": "FET-inorg",
    "Freshwater ecotoxicity (organics)": "FET-org",
    "Human toxicity, cancer effects": "HT-c",
    "Human toxicity, cancer effects (inorganics)": "HT-c-inorg",
    "Human toxicity, cancer effects (organics)": "HT-c-org",
    "Human toxicity, non-cancer effects": "HT-nc",
    "Human toxicity, non-cancer effects (inorganics)": "HT-nc-inorg",
    "Human toxicity, non-cancer effects (organics)": "HT-nc-org",
    "Ionising radiation": "IR",
    "Land use": "LU",
    "Ozone depletion": "OD",
    "Particulate matter": "PM",
    "Photochemical ozone formation": "POF",
    "Resource use, fossils": "ER",
    "Resource use, minerals and metals": "MR",
    "Water use": "WU",
}

# Stage name abbreviations for SI table
STAGE_ABBREVIATIONS = {
    "Electricity supply": "El. supply",
    "Fuel production": "Fuel prod.",
    "Infrastructure and Maintenance": "Infra.",
    "Non-exhaust emissions": "Non-exhaust",
    "Vehicle Production and EoL": "Vehicle",
    "Exhaust emissions": "Exhaust",
}


def generate_si_table_s1(
    df: pd.DataFrame,
    output_path_base: Path,
    caption: str = "Life-cycle stage contributions by EF v3.1 impact category. Values are per tonne-kilometre (tkm).",
    label_base: str = "tab:si_lifecycle_stages",
    sig_figs: int = 3,
    split_table: bool = True,
) -> None:
    """Generate SI Table S1 with full numeric data for all EF v3.1 categories.
    If split_table is True, generates two tables (Part A and Part B) to reduce width."""
    categories = sorted(df["impact_category"].unique())
    trucks = sorted(df["truck_id"].unique())
    
    # Custom stage order as requested
    STAGE_ORDER = [
        "Vehicle Production and EoL",
        "Infrastructure and Maintenance", 
        "Electricity supply",
        "Fuel production",
        "Non-exhaust emissions",
        "Exhaust emissions",
    ]
    # Get stages in custom order, keeping only those present in data
    stages = [s for s in STAGE_ORDER if s in df["node_role"].unique()]

    # Get units and abbreviations for each category
    units_map = {}
    cat_abbrev_map = {}
    for cat in categories:
        for key, val in EF_V3_1_CATEGORIES.items():
            if val["short"] == cat:
                units_map[cat] = val["unit"]
                # Use abbreviation if available, otherwise short name
                cat_abbrev_map[cat] = CATEGORY_ABBREVIATIONS.get(cat, cat)
                break

    # Stage display names for LaTeX - use descriptive abbreviations
    stage_display = {
        "Vehicle Production and EoL": "Vehicle",
        "Infrastructure and Maintenance": "Infra.",
        "Non-exhaust emissions": "Non-exhaust",
        "Electricity supply": "El. supply",
        "Fuel production": "Fuel prod.",
        "Exhaust emissions": "Exhaust",
    }

    colspec = "ll" + "r" * (len(stages) + 1)  # Cat+Unit combined, Truck, then stages
    stage_headers = [stage_display.get(s, s) for s in stages]

    # Header - combine Cat. and Unit into one column
    header = " & ".join(
        [latex_escape_text("Category (Unit)"), latex_escape_text("Truck")]
        + stage_headers
    ) + r" \\"

    # Pivot table for easy access
    pivot = df.pivot_table(
        index=["impact_category", "truck_id"],
        columns="node_role",
        values="value_per_tkm",
        aggfunc="first",
    )

    def generate_single_table(cat_list: list, suffix: str = "", caption_override: str = None) -> str:
        """Generate a single table for a subset of categories."""
        body_lines = []
        for i, cat in enumerate(cat_list):
            unit = units_map.get(cat, "")
            cat_abbrev = cat_abbrev_map.get(cat, cat)

            for j, truck in enumerate(trucks):
                # Combine category abbreviation and unit in first column
                cat_unit_cell = f"{latex_escape_text(cat_abbrev)} ({unit})" if j == 0 else ""
                truck_cell = latex_escape_text(truck)

                data_cells = []
                for stage in stages:
                    try:
                        val = pivot.loc[(cat, truck), stage]
                    except (KeyError, TypeError):
                        val = 0.0

                    if pd.isna(val) or val == 0:
                        data_cells.append("--")
                    else:
                        data_cells.append(
                            rf"\num{{{_format_num_for_num_macro(float(val), sig_figs)}}}"
                        )

                body_lines.append(" & ".join([cat_unit_cell, truck_cell] + data_cells) + r" \\")

            if i < len(cat_list) - 1:
                body_lines.append(r"\midrule")

        tabular = (
            f"\\begin{{tabular}}{{{colspec}}}"
            "\\toprule\n"
            f"{header}\n"
            "\\midrule\n"
            + "\n".join(body_lines)
            + "\n\\bottomrule\n"
            "\\end{tabular}"
        )

        table_label = f"{label_base}{suffix}"
        table_caption = caption_override if caption_override else (
            f"{caption} (Part {suffix.replace('a', 'A').replace('b', 'B')})" if suffix else caption
        )

        latex = (
            "% Requires: \\usepackage{booktabs}\n"
            "% Requires: \\usepackage{siunitx}\n"
            "\\begin{table*}[!t]\n"
            "\\centering\n"
            "\\footnotesize\n"
            "\\setlength{\\tabcolsep}{4pt}\n"
            "\\sisetup{detect-all,group-digits=false}\n"
            f"\\caption{{{table_caption}}}"
            f"\\label{{{table_label}}}\n"
            + tabular
            + "\n\\end{table*}\n"
        )
        return latex

    if split_table and len(categories) > 12:
        # Split categories into two roughly equal parts to make them fit on one page each
        split_idx = len(categories) // 2
        cat_part_a = categories[:split_idx]
        cat_part_b = categories[split_idx:]

        # Generate Part A with full category descriptions in caption
        # TODO find a better solution than to hardcode the caption here!
        caption_a = (
            "Life-cycle stage contributions by EF v3.1 impact category, per tonne-kilometre (tkm).\\newline "
            "Categories: acidification (AC - mol H$^+$ eq/tkm); climate change (CC - kg CO$_2$ eq/tkm); "
            "eutrophication (freshwater - EU-fw - kg P eq/tkm; marine - EU-mar - kg N eq/tkm; terrestrial - EU-terr - mol N eq/tkm); "
            "freshwater ecotoxicity (FET - CTUe/tkm; inorganics - FET-inorg; organics - FET-org); "
            "human toxicity (carcinogenic - HT-c; carcinogenic inorganics - HT-c-inorg; carcinogenic organics - HT-c-org; CTUh/tkm).\\newline "
            "Stages: El. supply (electricity supply), Exhaust (exhaust emissions), Fuel prod. (fuel production), Infra. (infrastructure and maintenance), Non-exhaust (non-exhaust emissions), Vehicle (vehicle production and end-of-life)."
        )
        latex_a = generate_single_table(cat_part_a, "a", caption_override=caption_a)
        output_path_a = output_path_base.parent / f"{output_path_base.name.replace('.tex', '_part_a.tex')}"
        output_path_a.parent.mkdir(parents=True, exist_ok=True)
        output_path_a.write_text(latex_a, encoding="utf-8")
        print(f"Generated SI Table S3 Part A: {output_path_a}")

        # Generate Part B with full category descriptions in caption
        caption_b = (
            "Life-cycle stage contributions by EF v3.1 impact category (continued), per tonne-kilometre (tkm).\\newline "
            "Categories: human toxicity (non-carcinogenic - HT-nc; non-carcinogenic inorganics - HT-nc-inorg; "
            "non-carcinogenic organics - HT-nc-org; CTUh/tkm); ionising radiation (IR - kBq U235 eq/tkm); "
            "land use (LU - Pt/tkm); ozone depletion (OD - kg CFC-11 eq/tkm); particulate matter (PM - DALY/tkm); "
            "photochemical ozone formation (POF - kg NMVOC eq/tkm); "
            "resource use (fossils - ER - MJ/tkm; minerals and metals - MR - kg Sb eq/tkm); water use (WU - m$^3$ depr/tkm).\\newline "
            "Stages: see Table \\ref{tab:si_lifecycle_stagesa} for abbreviations."
        )
        latex_b = generate_single_table(cat_part_b, "b", caption_override=caption_b)
        output_path_b = output_path_base.parent / f"{output_path_base.name.replace('.tex', '_part_b.tex')}"
        output_path_b.parent.mkdir(parents=True, exist_ok=True)
        output_path_b.write_text(latex_b, encoding="utf-8")
        print(f"Generated SI Table S3 Part B: {output_path_b}")

        # Also write combined for backward compatibility
        output_path_base.parent.mkdir(parents=True, exist_ok=True)
        output_path_base.write_text(latex_a + "\n" + latex_b, encoding="utf-8")
    else:
        latex = generate_single_table(categories)
        output_path_base.parent.mkdir(parents=True, exist_ok=True)
        output_path_base.write_text(latex, encoding="utf-8")
        print(f"Generated SI Table S1: {output_path_base}")


# --------------------- TODO: refactor at some stage (not now) ---------------------
# This function generates Figure 3 (polar bar chart of life-cycle stage impacts)
# Keep the original implementation to ensure Figure 3 matches exactly


def make_pie_plot_new(df):
    """
    Expects df in long-ish form with (at least) these columns:
      - impact_category (str)
      - truck_id (str)
      - node_role (str)          # stack key
      - value_per_tkm (float)    # bar height
    """
    dfp = df.copy()

    # --- Basic hygiene ---
    required = {"impact_category", "truck_id", "node_role", "value_per_tkm"}
    missing = required - set(dfp.columns)
    if missing:
        raise ValueError(f"make_pie_plot missing columns: {sorted(missing)}")

    # Drop totals if present (common labels)
    dfp = dfp[~dfp["node_role"].isin({"life cycle", "life-cycle", "total"})].copy()

    # Short labels for impact categories (fallback: keep original)
    dfp["impact_category"] = dfp["impact_category"].map(IMPACT_CATEGORY_IMPACT_MAP).fillna(dfp["impact_category"])

    # --- Grid (impact_category x truck x role) ---
    impact_cats = sorted(dfp["impact_category"].unique())
    trucks = sorted(dfp["truck_id"].unique())

    # Prefer a nice role order if roles exist; append any extras at the end
    ROLE_ORDER_PREF = ["veh_prod_eol", "infra_and_maint", "el_supply", "fuel_prod", "ne_emissions", "exhaust_emissions", "end-of-life"]
    roles_present = list(dfp["node_role"].unique())
    roles = [r for r in ROLE_ORDER_PREF if r in roles_present] + sorted([r for r in roles_present if r not in ROLE_ORDER_PREF])

    # aggregate to (impact_category, truck, role)
    g = (
        dfp.groupby(["impact_category", "truck_id", "node_role"], as_index=False)["value_per_tkm"]
           .sum()
    )

    pivot = (
        g.pivot_table(
            index=["impact_category", "truck_id"],
            columns="node_role",
            values="value_per_tkm",
            aggfunc="sum",
        )
        .reindex(
            index=pd.MultiIndex.from_product([impact_cats, trucks], names=["impact_category", "truck_id"]),
            columns=roles,
            fill_value=0.0,
        )
    )

    # --- Normalize within each impact category so max truck = 100% ---
    totals = pivot.sum(axis=1)  # total per (impact_category, truck)
    max_per_cat = totals.groupby(level="impact_category").max().replace(0.0, np.nan)
    pivot_norm = pivot.div(max_per_cat, axis=0, level="impact_category").fillna(0.0)

    # --- Colors: by role ---
    role_color = {r: COLOR_MAPPING[r] for r in roles}
    
    # --- Polar layout: impact categories as sectors, trucks inside each sector ---
    n_cats = len(impact_cats)
    n_trucks = len(trucks)

    gap_cats = 0.08
    gap_trucks = 0.015

    full = 2 * np.pi
    sector = (full - n_cats * gap_cats) / n_cats
    truck_w = (sector - (n_trucks - 1) * gap_trucks) / n_trucks

    fig = plt.figure(figsize=(12, 12))
    ax = fig.add_subplot(111, polar=True)
    ax.xaxis.grid(False)
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)

    theta = gap_cats / 2
    cat_tick_pos = []
    cat_tick_lab = []

    for cat in impact_cats:
        sector_start = theta
        sector_end = theta + sector

        cat_tick_pos.append((sector_start + sector_end) / 2)
        cat_tick_lab.append(cat)

        t = sector_start
        for truck in trucks:
            row = pivot_norm.loc[(cat, truck)]  # Series over roles
            bottom = 0.0

            for r in roles:
                v = float(row[r])
                if v == 0.0:
                    continue
                ax.bar(
                    t,
                    v,
                    width=truck_w,
                    bottom=bottom,
                    align="edge",
                    color=role_color[r],
                    edgecolor="white",
                    linewidth=0.35,
                )
                bottom += v

            # truck label
            truck_mid_angle = t + truck_w / 2
            r_label = 1.06
            rot = np.degrees(truck_mid_angle) - 90
            if rot < -90 or rot > 90:
                rot += 180
                ha = "right"
            else:
                ha = "left"

            label_txt = TRUCK_LABEL_MAP.get(truck, truck)
            ax.text(truck_mid_angle, r_label, label_txt, ha=ha, va="center", fontsize=14, alpha=0.9)

            t += truck_w + gap_trucks

        # thick boundary between sectors
        sep = sector_end + gap_cats / 2
        ax.plot([sep, sep], [0, 1.12], color="black", linewidth=2.0, zorder=10)

        theta = sector_end + gap_cats

    ax.spines["polar"].set_linewidth(1.8)
    ax.spines["polar"].set_color("black")

    ax.set_xticks([])  # remove default tick labels entirely

    r_cat = 1.24  # radius for category labels (tune)
    for ang, lab in zip(cat_tick_pos, cat_tick_lab):
        rot = (-np.degrees(ang)) % 360
        if 90 < rot <= 270:
            rot = (rot + 180) % 360
        ax.text(
            ang, r_cat, lab,
            ha="center", va="center",
            rotation=rot, rotation_mode="anchor",
            fontsize=14
        )

    ax.set_ylim(0, 1.0)
    ax.set_yticks([0.25, 0.50, 0.75, 1.00])
    ax.set_yticklabels([])

    # legend
    handles = [ax.bar(0, 0, color=role_color[r])[0] for r in roles]
    ax.legend(
        handles,
        [ROLE_MAP[role] for role in roles],
        title="Life-Cycle stage",
        loc="upper center",
        bbox_to_anchor=(0.5, 1.24),
        ncol=min(len(roles), 3),
        frameon=False,
        fontsize=14,
        title_fontsize=16,
    )

    plt.tight_layout()
    plt.savefig(PAPER_PLOTS_DIR / "lc_stages_sector_impacts.png", dpi=300, bbox_inches='tight')
    print(f"Generated pie plot: {PAPER_PLOTS_DIR / 'lc_stages_sector_impacts.png'}")



#### MAIN FUNCTION ####


def make_impact_category_plot(run_dir: Path, year: int, scenario: str):
    """
    Main function to generate Figure 3 data.
    Processes LCA results, calculates per-tkm values, combines infra+maint,
    and maps energy-upstream to el_supply/fuel_prod.
    """
    df = load_results_long(run_dir)

    # ev energy and life cycle
    df_country_avg = (
        df.query("country != 'GLO'")
        .groupby(["truck_id", "scenario", "impact_category", "node_role"], as_index=False)["value"]
        .mean()
        .assign(country="AVG")
    )

    # all other
    df_global = df.query("country == 'GLO'").copy()[
        ["truck_id", "scenario", "impact_category", "value", "country", "node_role"]
    ]

    df_aggr = pd.concat([df_country_avg, df_global], ignore_index=True)

    payload_df = load_case_payload_tkm(run_dir, df, year, scenario)

    df_with_payload = df_aggr.merge(payload_df, on=["truck_id", "scenario"])

    df_with_payload["value_per_tkm"] = np.where(
        df_with_payload["node_role"].isin(ABS_ROLES),
        df_with_payload["value"] / df_with_payload["lifetime_payload_tkm"],
        df_with_payload["value"],
    )

    dfp = df_with_payload.query(
        "scenario == @scenario and impact_category in @analyzed_categories"
    )[["truck_id", "impact_category", "node_role", "value_per_tkm"]].copy()
    dfp = dfp[dfp["node_role"] != "life-cycle"]


    ##### add maint and infra
    # Get all columns except last two
    group_cols = dfp.columns.difference(['node_role', 'value_per_tkm']).tolist()

    # Step 1: Filter rows where role is maint or infra
    filtered = dfp[dfp['node_role'].isin(['infra', 'maint'])]

    # Step 2: Group by all columns except last two, sum last, and rename node_role
    result = (
        filtered.groupby(group_cols, as_index=False)
        .agg({'value_per_tkm': 'sum', 'node_role': lambda x: 'infra_and_maint'})
    )

    # concatenate back
    other_rows = dfp[~dfp['node_role'].isin(['infra', 'maint'])]
    final_result = pd.concat([result, other_rows], ignore_index=True)

    energy_supply_mask = final_result['node_role'] == 'energy-upstream'
    final_result.loc[energy_supply_mask, 'node_role'] = final_result.loc[energy_supply_mask, 'truck_id'].map(lambda t: 'el_supply' if t.startswith('ev') else 'fuel_prod')

    make_pie_plot_new(final_result)


if __name__ == "__main__":
    # RUN_DIR is provided via --run-dir argument
    YEAR = 2025  # SSP2 scenario year - NOT the run timestamp
    SCENARIO = "baseline"

    # Generate Figure 3 (selected 6 categories)
    make_impact_category_plot(
        run_dir=RUN_DIR,
        year=YEAR,
        scenario=SCENARIO,
    )

    # Generate SI Table S3 (all EF v3.1 categories) - split into two partsv
    df_si = process_all_ef_categories(RUN_DIR, YEAR, SCENARIO)
    generate_si_table_s1(
        df_si,
        output_path_base=PAPER_TABLES_DIR / "si_table_s3_lifecycle_stages.tex",
        caption="Life-cycle stage contributions by EF v3.1 impact category. Values are per tonne-kilometre (tkm).",
        label_base="tab:si_lifecycle_stages",
        split_table=True,
        sig_figs=3,
    )
    
    # Export all categories data as CSV for analysis scripts
    df_si.to_csv(PAPER_PLOTS_DIR / "stages_impactcats_all_categories.csv", index=False)
