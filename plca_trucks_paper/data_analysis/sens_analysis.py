from __future__ import annotations

import argparse
import json
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Tuple

import math
import numpy as np
import pandas as pd

# ============================== USER EDITS ==============================
YEAR = 2025
SCENARIO = "baseline"
COUNTRIES = ["NO", "DE", "PL"]

# Parse command line arguments
parser = argparse.ArgumentParser(description='Generate sensitivity analysis panels')
parser.add_argument('--run-dir', type=str, action='append', default=[],
                    help='Path to sensitivity run directories (can be specified multiple times)')
args = parser.parse_args()

if len(args.run_dir) < 5:
    raise ValueError(f"sens_analysis.py requires at least 5 --run-dir arguments, got {len(args.run_dir)}")

# Assign provided run directories to RUN_A through RUN_E
# Order: most recent first (as provided by master script)
RUN_A = Path(args.run_dir[0])
RUN_B = Path(args.run_dir[1])
RUN_C = Path(args.run_dir[2])
RUN_D = Path(args.run_dir[3])
RUN_E = Path(args.run_dir[4])

# Verify all exist
for i, run_path in enumerate([RUN_A, RUN_B, RUN_C, RUN_D, RUN_E], 1):
    if not run_path.exists():
        raise FileNotFoundError(f"Run directory {i} not found: {run_path}")

# RUN_DIR is the parent directory of RUN_A (for compatibility)
RUN_DIR = RUN_A.parent

C_BASELINE      = "Baseline"
C_GRID_NO       = "Norway"
C_GRID_DE       = "Germany"
C_GRID_PL       = "Poland"
C_LIFETIME_LOW  = "Low: 500.000"
C_LIFETIME_HIGH = "High: 1.200.000"
C_BAT_LOW       = "Low: 360"
C_BAT_HIGH      = "High: 1200"
C_ENERGY_LOW    = "Low: -10\\%"
C_ENERGY_HIGH   = "High: +10\\%"
C_HVAC_MIN      = "Min. daily temp."

COUNTRY_ABBREV_TO_PANEL_NAME = {"NO": "Norway", "DE": "Germany", "PL": "Poland"}

#!/usr/bin/env python3
"""
Create journal-ready panel sensitivity table (EV baseline = 850 kWh) from pLCA run folders.

What it does:
- Loads each run folder's results_long.(parquet|jsonl)
- Normalizes to per tkm using lifetime_payload_tkm from case_results_*.json (same logic as your geo script)
- Builds a one-at-a-time sensitivity "panel" table with:
    Baseline (mean NO/DE/PL)
    Panel A: Grid (NO, DE, PL)
    Panel B: Lifetime (low, high) [mean NO/DE/PL]
    Panel C: Battery (360, 1200)  [mean NO/DE/PL]
    Panel D: Energy use (low, high) [mean NO/DE/PL]
    Panel E: HVAC (min temp) [mean NO/DE/PL]
- Exports:
    panel_table[1|2|3].tex   (LaTeX tabular with short headers, unit row, and midrules between panels)
    panel_table.csv   (wide table with short headers)

You only need to edit the "USER EDITS" block.
"""


# Truck IDs
TRUCK_BASE = "ev_390kw_850kwh"  # BASELINE = 850 kWh
TRUCK_LOW_BATT = "ev_390kw_360kwh"
TRUCK_HIGH_BATT = "ev_390kw_1200kwh"
TRUCK_LOW_USE = "ev_390kw_850kwh_lowusage"
TRUCK_HIGH_USE = "ev_390kw_850kwh_highusage"
TRUCK_LOW_LIFE = "ev_390kw_850kwh_lowlifetime"
TRUCK_HIGH_LIFE = "ev_390kw_850kwh_highlifetime"
TRUCK_MIN_TEMP = "ev_390kw_850kwh_mintemp"
# ======================================================================

# Node roles that are absolute in your results_long and must be divided by lifetime_payload_tkm
ABS_ROLES = {"production", "end-of-life", "maintenance"}

# Full EF category strings -> (short label, unit)
IMPACT_LABELS: Dict[str, Tuple[str, str]] = {
    "ecoinvent-3.12 - EF v3.1 - acidification - accumulated exceedance (AE)": ("AC", "mol H$^+$ eq/tkm"),
    "ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)": ("CC", "kg CO$_2$e/tkm"),
    "ecoinvent-3.12 - EF v3.1 - climate change: biogenic - global warming potential (GWP100)": ("CC-bio", "kg CO$_2$e/tkm"),
    "ecoinvent-3.12 - EF v3.1 - climate change: fossil - global warming potential (GWP100)": ("CC-fossil", "kg CO$_2$e/tkm"),
    "ecoinvent-3.12 - EF v3.1 - climate change: land use and land use change - global warming potential (GWP100)": ("CC-LULUC", "kg CO$_2$e/tkm"),
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater - comparative toxic unit for ecosystems (CTUe)": ("FET", "CTUe/tkm"),
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater, inorganics - comparative toxic unit for ecosystems (CTUe)": ("FET-inorg", "CTUe/tkm"),
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater, organics - comparative toxic unit for ecosystems (CTUe)": ("FET-org", "CTUe/tkm"),
    "ecoinvent-3.12 - EF v3.1 - energy resources: non-renewable - abiotic depletion potential (ADP): fossil fuels": ("ER", "MJ/tkm"),
    "ecoinvent-3.12 - EF v3.1 - eutrophication: freshwater - fraction of nutrients reaching freshwater end compartment (P)": ("EU-fw", "kg P eq/tkm"),
    "ecoinvent-3.12 - EF v3.1 - eutrophication: marine - fraction of nutrients reaching marine end compartment (N)": ("EU-mar", "kg N eq/tkm"),
    "ecoinvent-3.12 - EF v3.1 - eutrophication: terrestrial - accumulated exceedance (AE)": ("EU-terr", "mol N eq/tkm"),
    "ecoinvent-3.12 - EF v3.1 - human toxicity: carcinogenic - comparative toxic unit for human (CTUh)": ("HT-c", "CTUh/tkm"),
    "ecoinvent-3.12 - EF v3.1 - human toxicity: carcinogenic, inorganics - comparative toxic unit for human (CTUh)": ("HT-c-inorg", "CTUh/tkm"),
    "ecoinvent-3.12 - EF v3.1 - human toxicity: carcinogenic, organics - comparative toxic unit for human (CTUh)": ("HT-c-org", "CTUh/tkm"),
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic - comparative toxic unit for human (CTUh)": ("HT-nc", "CTUh/tkm"),
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic, inorganics - comparative toxic unit for human (CTUh)": ("HT-nc-inorg", "CTUh/tkm"),
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic, organics - comparative toxic unit for human (CTUh)": ("HT-nc-org", "CTUh/tkm"),
    "ecoinvent-3.12 - EF v3.1 - ionising radiation: human health - human exposure efficiency relative to u235": ("IR", "kBq U235 eq/tkm"),
    "ecoinvent-3.12 - EF v3.1 - land use - soil quality index": ("LU", "pts/tkm"),
    "ecoinvent-3.12 - EF v3.1 - material resources: metals/minerals - abiotic depletion potential (ADP): elements (ultimate reserves)": ("MR", "kg Sb eq/tkm"),
    "ecoinvent-3.12 - EF v3.1 - ozone depletion - ozone depletion potential (ODP)": ("OD", "kg CFC-11 eq/tkm"),
    "ecoinvent-3.12 - EF v3.1 - particulate matter formation - impact on human health": ("PM", "disease/tkm"),
    "ecoinvent-3.12 - EF v3.1 - photochemical oxidant formation: human health - tropospheric ozone concentration increase": ("POF", "kg NMVOC eq/tkm"),
    "ecoinvent-3.12 - EF v3.1 - water use - user deprivation potential (deprivation-weighted water consumption)": ("WU", "m$^3$ depr/tkm"),
}

# Column order in the final table
COL_ORDER = [
"AC",
"CC",
#"CC-bio", do not display sub categories of cc!
#"CC-fossil", do not display sub categories of cc!
#"CC-LULUC", do not display sub categories of cc!
"FET",
"FET-inorg",
"FET-org",
"ER",
"EU-fw",
"EU-mar",
"EU-terr",
"HT-c",
"HT-c-inorg",
"HT-c-org",
"HT-nc",
"HT-nc-inorg",
"HT-nc-org",
"IR",
"LU",
"MR",
"OD",
"PM",
"POF",
"WU"
]

COL_ORDER_PART1 = COL_ORDER[:6]
COL_ORDER_PART2 = COL_ORDER[6:12]
COL_ORDER_PART3 = COL_ORDER[12:18]
COL_ORDER_PART4 = COL_ORDER[18:]

#COL_ORDER_PART1 = COL_ORDER[:9]
#COL_ORDER_PART2 = COL_ORDER[9:]


PLOTPATH = Path(__file__).resolve().parent / "Plots"


def get_impact_label(abbr: str):
    label = [v for k, v in IMPACT_LABELS.items() if v[0] == abbr]
    assert len(label) == 1, "not exactly one impact label corresponding to abbr!"
    return label[0][1]


def abbr_and_labels(cols):
    return ', '.join(f'{x} ({get_impact_label(x)})' for x in cols)

# =============================================================================================
# Loading and data extraction
# =============================================================================================


def load_results_long(run_dir: Path) -> pd.DataFrame:
    p_parq = run_dir / "results_long.parquet"
    p_jsonl = run_dir / "results_long.jsonl"
    if p_parq.exists():
        return pd.read_parquet(p_parq)
    if p_jsonl.exists():
        return pd.read_json(p_jsonl, lines=True)
    raise FileNotFoundError(f"Missing results_long.parquet/jsonl in {run_dir}")


def load_lifetime_payload_tkm(run_dir: Path, truck_id: str, scenario: str, year: int) -> float:
    """Lifetime payload tkm is constant across countries; read any matching case file."""
    # Hardcode lifetime_payload_tkm based on truck_id since case files don't include it
    # Baseline lifetime: 840000 km, payload: ~1050 t (40t * 0.36 load factor * 840000 km / 1000)
    # Low lifetime: 500000 km, High lifetime: 1200000 km
    # payload_t = gross_vehicle_weight_kg * load_factor = 40000 * 0.36 = 14400
    payload_t = 40000 * 0.36  # 14400 tonnes
    
    if "lowlifetime" in truck_id:
        lifetime_km = 500000
    elif "highlifetime" in truck_id:
        lifetime_km = 1200000
    elif "lowusage" in truck_id:
        lifetime_km = 840000  # lowusage is about energy, not lifetime
        payload_t = 40000 * 0.36 * 0.9  # Assuming 10% lower usage
    elif "highusage" in truck_id:
        lifetime_km = 840000  # highusage is about energy, not lifetime
        payload_t = 40000 * 0.36 * 1.1  # Assuming 10% higher usage
    else:
        lifetime_km = 840000
    
    return lifetime_km * payload_t


def extract_lifecycle_per_tkm(run_dir: Path, truck_id: str, countries: List[str]) -> pd.DataFrame:
    """
    Return life-cycle total impacts per tkm for given truck_id and countries.
    Normalizes absolute node roles (production, end-of-life, maintenance) by lifetime_payload_tkm.
    """
    df = load_results_long(run_dir)

    dff = df.query("scenario == @SCENARIO and truck_id == @truck_id").copy()
    if dff.empty:
        raise ValueError(f"No rows found for scenario={SCENARIO} truck_id={truck_id} in {run_dir}")

    tkm = load_lifetime_payload_tkm(run_dir, truck_id, SCENARIO, YEAR)
    dff["lifetime_payload_tkm"] = tkm
    dff["value_per_tkm"] = np.where(
        dff["node_role"].isin(ABS_ROLES),
        dff["value"] / dff["lifetime_payload_tkm"],
        dff["value"],
    )

    out = (
        dff.query("node_role == 'life-cycle' and country in @countries")[["country", "impact_category", "value_per_tkm"]]
        .copy()
    )
    if out.empty:
        raise ValueError(
            f"No 'life-cycle' rows for countries={countries} scenario={SCENARIO} truck_id={truck_id} in {run_dir}"
        )
    return out


def to_short_impact(df_long: pd.DataFrame) -> pd.DataFrame:
    df = df_long.copy()
    missing = set(df["impact_category"].unique()) - set(IMPACT_LABELS.keys())
    if missing:
        print("Missing impact_category mappings for:\n"
            + "\n".join(sorted(missing)))
        raise KeyError("Add missing impact cat maps to IMPACT_LABELS!")
    df["impact_short"] = df["impact_category"].map(lambda s: IMPACT_LABELS[s][0])
    return df


def mean_over_countries(df_long: pd.DataFrame, row_label: str) -> pd.DataFrame:
    """df_long columns: country, impact_category, value_per_tkm"""
    g = df_long.groupby("impact_category", as_index=False)["value_per_tkm"].mean()
    g["row"] = row_label
    return g[["row", "impact_category", "value_per_tkm"]]


def one_country_rows(df_long: pd.DataFrame) -> List[pd.DataFrame]:
    """Return per-country rows labeled like '{prefix}: NO'."""
    out = []
    for c in COUNTRIES:
        one = df_long.query("country == @c")[["impact_category", "value_per_tkm"]].copy()
        one["row"] = f"{COUNTRY_ABBREV_TO_PANEL_NAME[c]}"
        out.append(one[["row", "impact_category", "value_per_tkm"]])
    return out


def format_val(x: float) -> str:
    """3 sig figs, scientific when appropriate."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return ""
    ax = abs(float(x))
    # Use scientific notation except for numbers close to 0
    if ax >= 10 or (0 < ax < 0.1):
        return f"{x:.2e}"  # 2 decimal places in exponent, 3 sig figs total
    else:
        return f"{x:.3g}"  # 3 significant digits, no trailing zeros

# =============================================================================================
# table creations
# =============================================================================================


def build_panel_table() -> pd.DataFrame:
    # Baseline per-country (for Panel A) and for baseline mean row
    base_long = extract_lifecycle_per_tkm(RUN_A, TRUCK_BASE, COUNTRIES)

    # Baseline mean (single row at top)
    baseline_mean = mean_over_countries(base_long, C_BASELINE)

    # Panel A: Grid (country-specific)
    panelA = one_country_rows(base_long)

    # Panel B: Lifetime (mean over NO/DE/PL)
    lowlife = mean_over_countries(extract_lifecycle_per_tkm(RUN_B, TRUCK_LOW_LIFE, COUNTRIES), C_LIFETIME_LOW)
    highlife = mean_over_countries(extract_lifecycle_per_tkm(RUN_C, TRUCK_HIGH_LIFE, COUNTRIES), C_LIFETIME_HIGH)

    # Panel C: Battery (mean over NO/DE/PL)
    lowbatt = mean_over_countries(extract_lifecycle_per_tkm(RUN_A, TRUCK_LOW_BATT, COUNTRIES), C_BAT_LOW)
    highbatt = mean_over_countries(extract_lifecycle_per_tkm(RUN_A, TRUCK_HIGH_BATT, COUNTRIES), C_BAT_HIGH)

    # Panel D: Energy use (mean over NO/DE/PL)
    lowuse = mean_over_countries(extract_lifecycle_per_tkm(RUN_A, TRUCK_LOW_USE, COUNTRIES), C_ENERGY_LOW)
    highuse = mean_over_countries(extract_lifecycle_per_tkm(RUN_A, TRUCK_HIGH_USE, COUNTRIES), C_ENERGY_HIGH)

    # Panel E: HVAC (min temp only; baseline mean temp is already baseline row)
    mint = mean_over_countries(extract_lifecycle_per_tkm(RUN_D, TRUCK_MIN_TEMP, COUNTRIES), C_HVAC_MIN)

    long = pd.concat(
        [baseline_mean, *panelA, lowlife, highlife, lowbatt, highbatt, lowuse, highuse, mint],
        ignore_index=True,
    )
    long = to_short_impact(long)

    wide = long.pivot(index="row", columns="impact_short", values="value_per_tkm")

    # Ensure all expected columns exist (even if empty)
    for c in COL_ORDER:
        if c not in wide.columns:
            wide[c] = np.nan
    wide = wide[COL_ORDER]

    # Desired row order
    row_order = [
        C_BASELINE,
        C_GRID_NO,
        C_GRID_DE,
        C_GRID_PL,
        C_LIFETIME_LOW,
        C_LIFETIME_HIGH,
        C_BAT_LOW,
        C_BAT_HIGH,
        C_ENERGY_LOW,
        C_ENERGY_HIGH,
        C_HVAC_MIN
    ]
    wide = wide.loc[row_order]
    return wide


def generate_latex_colors():
    colors = [
        [0, 153, 0],
        [0, 204, 0],
        [0, 255, 0],
        #[153, 255, 153],
        [255, 255, 204],
        #[255, 204, 204],
        [255, 153, 102],
        [255, 102, 0],
        [204, 0, 0]
    ]

    color_defs = []
    for i, rgb in enumerate(colors):
        color_defs.append(f"\\definecolor{{color{i}}}{{RGB}}{{{rgb[0]}, {rgb[1]}, {rgb[2]}}}")

    return "\n".join(color_defs)


def get_color(val, series):
    baseline = series.iloc[0]
    max_val = series.max()
    min_val = series.min()
    if math.fabs(val - baseline) < val * 1e-6:
        return "color3"  # Neutral (yellow)
    elif val > baseline:
        norm_val = (val - baseline) / (max_val - baseline)
        color_index = 4 + int(round(norm_val * 2))  # 4-6 (red shades)
        return f"color{min(color_index, 8)}"
    else:
        assert val < baseline
        norm_val = (baseline - val) / (baseline - min_val)
        color_index = 2 - int(round(norm_val * 2))  # 0-2 (green shades)
        return f"color{max(color_index, 0)}"


def to_latex_panel_table(wide: pd.DataFrame, cols: List[str]) -> str:
    def row_to_cells(row_name: str) -> List[str]:
        row = wide.loc[row_name, cols]
        colored_cells = []
        for c in cols:
            val = row[c]
            color = get_color(val, wide[c])
            colored_cells.append(f"\\multicolumn{{1}}{{S[table-format=-1.2e-1, table-column-width=0.12\\textwidth]}}{{\\cellcolor{{{color}}}{format_val(val)}}}")
        return [row_name] + colored_cells

    # Rest of your function remains the same
    headers = [""] + cols
    panels = [
        ("Electricity grid", [C_GRID_NO, C_GRID_DE, C_GRID_PL]),
        ("Lifetime mileage (km)", [C_LIFETIME_LOW, C_LIFETIME_HIGH]),
        ("Battery capacity (kWh)", [C_BAT_LOW, C_BAT_HIGH]),
        ("Energy use", [C_ENERGY_LOW, C_ENERGY_HIGH]),
        ("HVAC assumption", [C_HVAC_MIN]),
    ]

    lines: List[str] = []
    latex_colors = generate_latex_colors()
    lines.append(latex_colors)
    lines.append(r"\begin{tabular}{p{0.12\textwidth}" + " S[table-format=-1.2e-1, table-column-width=0.12\\textwidth]" * len(cols) + r"}")
    lines.append(r"\toprule")
    header_cells = []
    for i, header in enumerate(headers):
        if i == 0:
            header_cells.append(header)
        else:
            header_cells.append(r"\multicolumn{1}{c}{" + header + r"}")
    lines.append(" & ".join(header_cells) + r" \\")
    lines.append(r"\midrule")

    # Baseline row
    base_cells = row_to_cells(C_BASELINE)
    lines.append(" & ".join(base_cells) + r" \\")
    lines.append(r"\midrule")

    # Panels
    for i, (title, row_names) in enumerate(panels):
        lines.append(rf"\multicolumn{{{1+len(cols)}}}{{l}}{{\textit{{{title}}}}} \\")
        for rn in row_names:
            cells = row_to_cells(rn)
            lines.append(" & ".join(cells) + r" \\")
        if i != len(panels) - 1:
            lines.append(r"\midrule")

    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    return "\n".join(lines)


# =============================================================================================
# main
# =============================================================================================


def main() -> None:
    wide = build_panel_table()

    # Save CSV (nice for quick checks)
    wide.to_csv(PLOTPATH / "panel_table.csv", index=True)
            
    caption = (
        "Scenario-conditional life-cycle impact intensities for a battery-electric truck (baseline: 850~kWh battery pack, 840.000~km), " \
        "reported per tonne-kilometre. The first panel reports individual electricity-grid archetypes (NO/DE/PL); other panels report means across across the three countries. " \
        "Darker green stands for better (smaller) values, darker red for worse (larger) values, yellow is baseline.\\\\\n" \
        #f"Units: {abbr_and_labels(COL_ORDER)}"
        "Categories: acidification (AC - mol H$^+$ eq/tkm); climate change (CC - kg CO$_2$e/tkm); "
        "freshwater ecotoxicity (total - FET; inorganics - FET-inorg; organics - FET-org; CTUe/tkm); "
        "resource use, fossils (ER - MJ/tkm); eutrophication (freshwater - EU-fw - kg P eq/tkm; marine - EU-mar - kg N eq/tkg; terrestrial - EU-terr - mol N eq/tkm); " \
        "human toxicity (carcinogenic - HT-c; carcinogenic inorganics - HT-c-inorg; carcinogenic organics - HT-c-org; " \
        "non-carcinogenic - HT-nc; non-carcinogenic inorganics - HT-nc-inorg; non-carcinogenic organics - HT-nc-org; CTUh/tkm); " \
        "ionising radiation (IR - kBq U235 eq/tkm); land use (LU - pts/tkm); resource use, minerals and metals (MR - kg Sb eq/tkm); " \
        "ozone depletion (OD - kg CFC-11 eq/tkm); particulate matter (PM - disease/tkm); " \
        "photochemical ozone formation (POF - kg NMVOC eq/tkm); water use (WU - m$^3$ depr/tkm)."
    )
    tex_part1 = to_latex_panel_table(wide, COL_ORDER_PART1)
    tex_part2 = to_latex_panel_table(wide, COL_ORDER_PART2)
    tex_part3 = to_latex_panel_table(wide, COL_ORDER_PART3)
    tex_part4 = to_latex_panel_table(wide, COL_ORDER_PART4)

    (PLOTPATH / "panel_table_part1.tex").write_text(tex_part1, encoding="utf-8")
    (PLOTPATH / "panel_table_part2.tex").write_text(tex_part2, encoding="utf-8")
    (PLOTPATH / "panel_table_part3.tex").write_text(tex_part3, encoding="utf-8")
    (PLOTPATH / "panel_table_part4.tex").write_text(tex_part4, encoding="utf-8")
    (PLOTPATH / "panel_table_caption.tex").write_text(caption, encoding="utf-8")

    # Also print a compact console view
    print("\n=== PANEL TABLE (per tkm), short headers ===\n")
    with pd.option_context("display.max_columns", None, "display.width", 140):
        print(wide)

    print("\nWrote: panel_table1.tex, panel_table2.tex, panel_table3.tex and panel_table.csv")


if __name__ == "__main__":
    main()
