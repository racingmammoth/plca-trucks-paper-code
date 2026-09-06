### For this is a the version of this file which creating the more compact form of the
### Plot, used in the presentation. Probably the figure needs to be updated a bit, maybe this
### file can be used therein! 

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

# Parse command line arguments
parser = argparse.ArgumentParser(description='Generate compact life cycle stages impact categories plot')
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

IMPACT_CATEGORY_IMPACT_MAP = {
    "ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)": "Climate change",
    "ecoinvent-3.12 - EF v3.1 - ecotoxicity: freshwater - comparative toxic unit for ecosystems (CTUe)": "Freshw. ecotox.",
    "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic - comparative toxic unit for human (CTUh)": "Human tox. (nc)",
    "ecoinvent-3.12 - EF v3.1 - land use - soil quality index": "Land Use",
    "ecoinvent-3.12 - EF v3.1 - particulate matter formation - impact on human health": "PM health",
    "ecoinvent-3.12 - EF v3.1 - material resources: metals/minerals - abiotic depletion potential (ADP): elements (ultimate reserves)": "Metals/Minerals",
}

# Units shown in SI tables (all per tkm)
IMPACT_UNITS = {
    "ADP metals/minerals": r"kg Sb eq",
    "Climate change": r"kg CO$_2$ eq",
    "Freshwater ecotoxicity": r"CTUe",
    "Human toxicity (non-carcinogenic)": r"CTUh",
    "Land Use": r"Pt",
    "PM impact on health": r"DALY",
}

analyzed_categories = IMPACT_CATEGORY_IMPACT_MAP.keys()

ROLE_MAP = {
    'el_supply':            "Electricity supply",
    'fuel_prod':            "Fuel production",
    'exhaust-emissions':    "Exhaust emissions",
    'life-cycle':           "Life cycle",
    'infra_and_maint':      "Infra. and Maint.",
    'ne_emissions':         "Non-exh. emissions",
    'veh_prod_eol':         "Vehicle Prod and EoL"
}

ROLE_ORDER_PREF = ["veh_prod_eol", "infra_and_maint", "el_supply", "fuel_prod", "ne_emissions", "exhaust_emissions"]

COLOR_MAPPING = {
    "veh_prod_eol": "#e377c2",       # Pink
    "infra_and_maint": "#9467bd",    # Purple
    "el_supply": "#1f77b4",          # Blue
    "fuel_prod": "#ff7f0e",          # Orange
    "ne_emissions": "#7f7f7f",       # Gray
    "exhaust-emissions": "#d62728",  # Red
}


# List of roles with absolute impacts (instead of per tkm)
ABS_ROLES = {'veh_prod_eol', 'maint'}


TRUCK_LABEL_MAP = {
    "ev_390kw_360kwh": "EV360",
    "ev_390kw_850kwh": "EV850",
    "ice_390kw": "ICE",
}


#### FUNCTIONS ####


# TODO this is exact copy to neighbouring file, deduplicate!
def load_results_long(run_dir: Path) -> pd.DataFrame:
    parquet_path = run_dir / "results_long.parquet"
    jsonl_path = run_dir / "results_long.jsonl"

    if parquet_path.exists():
        return pd.read_parquet(parquet_path)
    if jsonl_path.exists():
        return pd.read_json(jsonl_path, lines=True)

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
    - Uses fixed notation for 'normal' magnitudes
    - Uses scientific for very small/large magnitudes
    """
    if x == 0.0:
        return "0"
    ax = abs(x)
    if 1e-3 <= ax < 1e3:
        return f"{x:.{sig_figs}g}"
    return f"{x:.{sig_figs}e}"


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


def plot_to_latex(dfp: pd.DataFrame):
    # =========================
    # CONFIG: set your columns
    # =========================
    COL_TRUCK = "truck_id"
    COL_CAT = "impact_category"
    COL_STAGE = "node_role"
    COL_VALUE = "value_per_tkm"

    df_long = dfp.copy()

    # ---- map raw ids to nice labels BEFORE categoricals ----
    df_long[COL_TRUCK] = df_long[COL_TRUCK].map(TRUCK_LABEL_MAP).fillna(df_long[COL_TRUCK])
    df_long[COL_STAGE] = df_long[COL_STAGE].map(ROLE_MAP).fillna(df_long[COL_STAGE])
    df_long[COL_CAT] = df_long[COL_CAT].map(IMPACT_CATEGORY_IMPACT_MAP).fillna(df_long[COL_CAT])

    # enforce ordering
    truck_order = ["ICE", "EV360", "EV850"]
    cat_order = [
        "Metals/Minerals",
        "Climate change",
        "Freshw. ecotox.",
        "Human tox. (nc)",
        "Land Use",
        "PM health",
    ]
    stage_order = [
        "Vehicle Prod and EoL",
        "Infra. and Maint.",
        "Non-exh. emissions",
        "Electricity supply",
        "Fuel production",
        "Exhaust emissions",
    ]

    df_long[COL_TRUCK] = pd.Categorical(df_long[COL_TRUCK], categories=truck_order, ordered=True)
    df_long[COL_CAT] = pd.Categorical(df_long[COL_CAT], categories=cat_order, ordered=True)
    df_long[COL_STAGE] = pd.Categorical(df_long[COL_STAGE], categories=stage_order, ordered=True)

    # Totals (per tkm)
    df_totals = (
        df_long.groupby([COL_CAT, COL_TRUCK], observed=True)[COL_VALUE]
        .sum()
        .unstack(COL_TRUCK)
        .reindex(index=cat_order, columns=truck_order)
    )

    # Stage breakdown (impact_category, truck) x stage
    df_stage = (
        df_long.groupby([COL_CAT, COL_TRUCK, COL_STAGE], observed=True)[COL_VALUE]
        .sum()
        .unstack(COL_STAGE)
        .reindex(index=pd.MultiIndex.from_product([cat_order, truck_order], names=[COL_CAT, COL_TRUCK]))
        .reindex(columns=stage_order)
    )

    # Short column names for stage table
    col_title_map = {
        "Vehicle Prod and EoL": "Veh.",
        "Infra. and Maint.": "Infra. and Maint.",
        "Non-exh. emissions": "Non-exh.",
        "Electricity supply": "El. supply",
        "Fuel production": "Fuel prod.",
        "Exhaust emissions": "Exhaust",
    }
    group_title_map = {
        "Metals/Minerals": "Metals/Minerals",
        "Freshw. ecotox.": "Freshw. ecotox.",
        "Human tox. (nc)": "Human tox. (nc)",
        "PM health": "PM health",
        "Land use": "Land use",
        "Climate change": "Climate change",
    }
    item_title_map = {"ICE": "ICE", "EV360": "EV360", "EV850": "EV850"}

    plots_dir = Path(__file__).resolve().parent / "Plots"

    # Export totals table with units (Table 2)
    to_latex_numtable_with_units(
        df_totals,
        units_map=IMPACT_UNITS,
        caption_latex=(
            "Absolute EF v3.1 midpoint results per tonne-kilometre (tkm) for the three truck archetypes. "
            "Values correspond to total life-cycle impacts (sum of all life-cycle stages)."
        ),
        label="tab:abs_results_totals",
        path=plots_dir / "table_abs_results_totals.tex",
        row_label="Impact category",
        fontsize=r"\small",
        tabcolsep_pt=4.0,
        sig_figs=3,
    )

    # Export stage table with left grouping + units (Table 3)
    to_latex_stage_table_leftgroup_with_units(
        df_stage,
        units_map=IMPACT_UNITS,
        caption_latex=(
            "Absolute EF v3.1 midpoint results per tkm by life-cycle stage "
        ),
        label="tab:abs_results_by_stage",
        path=plots_dir / "table_abs_results_by_stage.tex",
        col_title_map=col_title_map,
        group_title_map=group_title_map,
        item_title_map=item_title_map,
        fontsize=r"\footnotesize",
        tabcolsep_pt=3.0,
        sig_figs=3,
        use_resizebox=True,
    )


# --------------------- DO NOT TOUCH: plotting stays as-is ---------------------


# TODO obviously need to get more comments, get refactored etc etc!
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
    impact_cats = [
        "Metals/Minerals",
        "Climate change",
        "Freshw. ecotox.",
        "Human tox. (nc)",
        "Land Use",
        "PM health",
    ]
    trucks = sorted(dfp["truck_id"].unique())

    # Prefer a nice role order if roles exist; append any extras at the end
    ROLE_ORDER_PREF = ["veh_prod_eol", "infra_and_maint", "el_supply", "fuel_prod", "ne_emissions", "exhaust-emissions"]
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
    print(role_color)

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
            ax.text(truck_mid_angle, r_label, label_txt, ha=ha, va="center", fontsize=16, alpha=0.9)

            t += truck_w + gap_trucks

        # thick boundary between sectors
        sep = sector_end + gap_cats / 2
        ax.plot([sep, sep], [0, 1.12], color="black", linewidth=2.0, zorder=10)

        theta = sector_end + gap_cats

    ax.spines["polar"].set_linewidth(1.8)
    ax.spines["polar"].set_color("black")

    ax.set_xticks([])  # remove default tick labels entirely

    r_cat = 1.27  # radius for category labels (tune)
    for ang, lab in zip(cat_tick_pos, cat_tick_lab):
        rot = (-np.degrees(ang)) % 360
        if 90 < rot <= 270:
            rot = (rot + 180) % 360
        ax.text(
            ang, r_cat, lab,
            ha="center", va="center",
            rotation=rot, rotation_mode="anchor",
            fontsize=16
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
        bbox_to_anchor=(0.5, 1.26),
        ncol=min(len(roles), 3),
        frameon=False,
        fontsize=16,
        title_fontsize=18,
    )

    plt.tight_layout()
    plt.savefig(Path(__file__).resolve().parent / "Plots" / "lc_stages_sector_impacts_new_cats3.png")
    plt.show()


#### MAIN FUNCTION ####

# TODO clean this up more!
def make_impact_category_plot(run_dir: Path, year: int, scenario: str):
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

    print(final_result)
    energy_supply_mask = final_result['node_role'] == 'energy-upstream'
    final_result.loc[energy_supply_mask, 'node_role'] = final_result.loc[energy_supply_mask, 'truck_id'].map(lambda t: 'fuel_prod' if t == 'ice_390kw' else 'el_supply')

    final_result.to_csv(Path(__file__).resolve().parent / "Plots" / "stages_impactcats_new_cats3.csv")
    plot_to_latex(final_result)
    make_pie_plot_new(final_result)


if __name__ == "__main__":
    make_impact_category_plot(
        run_dir=RUN_DIR,
        year=YEAR,
        scenario=SCENARIO,
    )
