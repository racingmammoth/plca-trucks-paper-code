from __future__ import annotations

import argparse
from pathlib import Path
from datetime import datetime
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

TRUCK_LABEL = {
    "ev_390kw_360kwh": "EV360",
    "ev_390kw_850kwh": "EV850",
    "ice_390kw": "ICE",
}

TRUCK_COLOR = {
    "ev_390kw_360kwh": "C0",
    "ev_390kw_850kwh": "C1",
    "ice_390kw": "C2",
}

SCENARIO_MAP = {
    "Baseline (bg only)": "baseline",
    "Battery density": "density",
    "Lightweighting": "lightweighting",
    "GVW allowance": "eu_42t_only",
    "Combined": "combo_large_lw_eu42",
}

# Parse command line arguments
parser = argparse.ArgumentParser(description='Generate improvements figure')
parser.add_argument('--run-dir', type=str, action='append', default=[],
                    help='Path to run directories - needs base_year and prospective')
args = parser.parse_args()

if len(args.run_dir) < 2:
    raise ValueError(f"improvements.py requires exactly 2 --run-dir arguments (base_year and prospective), got {len(args.run_dir)}")

# First argument is base_year run, second is prospective run
baseline_run_path = Path(args.run_dir[0])
pros_run_path = Path(args.run_dir[1])

if not baseline_run_path.exists():
    raise FileNotFoundError(f"Base year run directory not found: {baseline_run_path}")
if not pros_run_path.exists():
    raise FileNotFoundError(f"Prospective run directory not found: {pros_run_path}")

# Extract relative paths for compatibility with existing function signatures
baseline_run_dir = f"base_year/{baseline_run_path.name}"
pros_run_dir = f"prospective/{pros_run_path.name}"

# Year is SSP2 scenario year (2025), NOT extracted from directory name
baseline_true_year = 2022

# OUT_DIR needs to be the parent of baseline_run_path for path resolution in _read_timeseries_inputs
OUT_DIR = baseline_run_path.parent.parent

# TODO this should be a function common to multiple scripts -> move to utils.py or similar
def _load_results_long(run_dir: Path) -> pd.DataFrame:
    parquet_path = run_dir / "results_long.parquet"
    jsonl_path = run_dir / "results_long.jsonl"

    if jsonl_path.exists():
        return pd.read_json(jsonl_path, lines=True)
    if parquet_path.exists():
        return pd.read_parquet(parquet_path)

    raise FileNotFoundError(f"Missing {parquet_path} and {jsonl_path}")


def _aggregate_countries(df: pd.DataFrame) -> pd.DataFrame:
    """
    Mirrors lc_stages_impact_categories.ipynb:

    - mean over all non-GLO countries (country != 'GLO'), grouped by keys
    - assign country='AVG'
    - append global rows (country == 'GLO') unchanged
    """
    required = {"truck_id", "scenario", "year", "country", "impact_category", "node_role", "value"}
    missing = required - set(df.columns)
    assert not missing, f"Missing columns: {sorted(missing)}"

    keys = ["truck_id", "scenario", "year", "impact_category", "node_role"]

    # sanity: we expect only GLO + ISO codes; AVG is reserved for our aggregate
    assert "AVG" not in set(df["country"].astype(str).unique()), "Found country=='AVG' in input data."

    # mean over countries (non-GLO)
    df_country_avg = (
        df.query("country != 'GLO'")
          .groupby(keys, as_index=False)["value"]
          .mean()
          .assign(country="AVG")
    )
    assert not df_country_avg.empty, "Country-average selection produced 0 rows (no non-GLO rows?)."

    # keep global rows
    df_global = (
        df.query("country == 'GLO'")
          .copy()
    )[keys + ["value", "country"]]  # keep same columns as avg after reorder below

    assert not df_global.empty, "Global selection produced 0 rows (no country=='GLO' rows?)."

    # align column order
    df_country_avg = df_country_avg[keys + ["value", "country"]]

    df_aggr = pd.concat([df_country_avg, df_global], ignore_index=True)
    return df_aggr


def _read_timeseries_inputs(
    *,
    baseline_run_dir: str | Path,
    pros_run_dir: str | Path,
    baseline_true_year: int,
    baseline_label: str = "base",
) -> pd.DataFrame:
    """
    Read baseline + prospective results, clean, and aggregate .

    Baseline run:
      - keep only scenario == 'baseline' (others are meaningless)
      - overwrite year to baseline_true_year
      - relabel scenario -> baseline_label (so it doesn't collide with pros 'baseline')

    Pros run:
      - keep scenarios as-is (baseline, density_small, ..., combo_...)
      - keep years as-is

    Returns aggregated DF with both AVG + GLO rows appended:
      columns: truck_id, scenario, year, impact_category, node_role, value, country
      where scenario contains baseline_label (from baseline run) and pros scenarios.
    """
    baseline_run_dir = Path(baseline_run_dir)
    pros_run_dir = Path(pros_run_dir)

    df_base_raw = _load_results_long(baseline_run_dir)
    df_pros_raw = _load_results_long(pros_run_dir)

    # ---- baseline cleanup ----
    assert "scenario" in df_base_raw.columns, "Baseline df missing 'scenario' column"
    df_base = df_base_raw.query("scenario == 'baseline'").copy()
    assert not df_base.empty, "Baseline: scenario=='baseline' produced 0 rows."

    # overwrite year + relabel scenario
    df_base["year"] = int(baseline_true_year)
    df_base["scenario"] = str(baseline_label)

    # ---- combine then aggregate ----
    df = pd.concat([df_base, df_pros_raw], ignore_index=True)

    df_aggr = _aggregate_countries(df)

    # strong sanity checks: we expect both AVG and GLO in the output
    countries_out = set(df_aggr["country"].astype(str).unique())
    assert "AVG" in countries_out, "Output missing country=='AVG' aggregate."
    assert "GLO" in countries_out, "Output missing country=='GLO' rows."

    return df_aggr


def _subset_ts(
    df_ts: pd.DataFrame,
    impact_category: str,
    node_role: str,
) -> pd.DataFrame:
    req = {"truck_id", "scenario", "year", "country", "impact_category", "node_role", "value"}
    missing = req - set(df_ts.columns)
    assert not missing, f"df_ts missing columns: {sorted(missing)}"

    sub = df_ts[
          (df_ts["impact_category"] == impact_category)
        & (df_ts["node_role"] == node_role)
    ].copy()

    assert not sub.empty, "Selection produced 0 rows. Check filters."
    # keep only what we need
    sub = sub[["truck_id", "year", "scenario", "value"]].copy()
    sub["year"] = sub["year"].astype(int)
    sub["scenario"] = sub["scenario"].astype(str)
    sub = sub.sort_values(["scenario", "year"])
    return sub


def _plot_prospective(df):
    truck_order = ["ev_390kw_360kwh", "ev_390kw_850kwh", "ice_390kw"]

    scenario_specs = {
        "base":      dict(ls=":",  marker="s", lw=0.8, alpha=0.4, ms=3, label="Static"),
        "baseline":  dict(ls="-",  marker=None, lw=1, alpha=1.00, ms=0, label="Baseline"),
        "combo_large_lw_eu42": dict(ls="--", marker="o", lw=1, alpha=1.00, ms=3, label="Combined"),
    }
    scenario_order = ["base", "baseline", "combo_large_lw_eu42"]

    # years to plot (>=2025)
    years = sorted(df.loc[df["year"] >= 2025, "year"].astype(int).unique())
    if not years:
        raise ValueError("No data for year >= 2025.")

    fig, ax = plt.subplots(figsize=(3.7, 2.5))

    # --- plot lines ---
    for tid in truck_order:
        color = TRUCK_COLOR[tid]

        # base: flat from 2025 onwards using 2022 base value
        d_base = df[(df["truck_id"] == tid) & (df["scenario"] == "base") & (df["year"] == 2022)]
        if not d_base.empty:
            y0 = float(d_base["value"].iloc[0])
            spec = scenario_specs["base"]
            ax.plot(
                years, [y0] * len(years),
                color=color, linestyle=spec["ls"], linewidth=spec["lw"], alpha=spec["alpha"],
                marker=spec["marker"], markersize=spec["ms"],
                markevery=max(1, len(years)//6)
            )

        # baseline + combo
        for sc in ["baseline", "combo_large_lw_eu42"]:
            d = df[(df["truck_id"] == tid) & (df["scenario"] == sc) & (df["year"] >= 2025)].copy()
            if d.empty:
                continue
            d = d.sort_values("year")
            spec = scenario_specs[sc]
            ax.plot(
                d["year"].astype(int), d["value"].astype(float),
                color=color, linestyle=spec["ls"], linewidth=spec["lw"], alpha=spec["alpha"],
                marker=spec["marker"], markersize=spec["ms"],
                markevery=max(1, len(d)//6)
            )

    ax.set_xlabel("Year", fontsize=5)
    ax.set_ylabel("Life-cycle kg CO₂-eq per t·km", fontsize=5)
    ax.set_xlim(min(years), max(years))
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.25)
    ax.tick_params(axis='both', which='major', labelsize=4)
    ax.set_yticks(np.arange(0, 0.2, 0.025))

    # --- build 3-row legend placed above the axes ---
    # one row per truck, each row shows: truck name + 3 scenario symbols
    handles = []
    labels = []

    for tid in truck_order:
        color = TRUCK_COLOR[tid]

        # "header" handle for the row (truck name only)
        handles.append(Line2D([0], [0], color=color, lw=0))
        labels.append(TRUCK_LABEL[tid])

        # three scenario handles for this truck
        for sc in scenario_order:
            spec = scenario_specs[sc]
            handles.append(Line2D(
                [0], [0],
                color=color,
                linestyle=spec["ls"],
                linewidth=spec["lw"],
                marker=spec["marker"],
                markersize=spec["ms"] if spec["marker"] else 0,
                alpha=spec["alpha"],
            ))
            labels.append(spec["label"])

    # Arrange as 4 rows: [Truck] [Base] [Baseline] [Combined]
    ax.legend(
        handles, labels,
        ncol=3,
        frameon=False,
        loc="lower left",
        bbox_to_anchor=(0.0, 1.02, 1.0, 0.0),   # above the plot
        borderaxespad=0.0,
        columnspacing=10,
        handlelength=1.8,
        handletextpad=0.4,
        fontsize=5,
    )

    # Give the legend some room on top
    plt.tight_layout(rect=[0, 0, 1, 0.88])
    plt.subplots_adjust(left=0.15, right=0.95, top=0.75, bottom=0.15)
    fig.savefig(Path(__file__).resolve().parent.parent / "Plots" / "improvements.png", dpi=1200, bbox_inches='tight', pad_inches=0.1)
    plt.close(fig)


def _make_relative_improvement_table(df):
    # --- choose trucks and years ---
    trucks = ["ev_390kw_360kwh", "ev_390kw_850kwh"]
    years = [2025, 2030, 2035, 2040, 2045, 2050]

    # filter
    d = df[df["truck_id"].isin(trucks) & df["year"].isin(years) & df["scenario"].isin(SCENARIO_MAP.values())].copy()
    d["year"] = d["year"].astype(int)
    d["value"] = d["value"].astype(float)

    # pivot to wide: index=(truck_id, scenario), columns=year
    wide = d.pivot_table(index=["truck_id", "scenario"], columns="year", values="value", aggfunc="mean")

    # compute relative change vs baseline for each truck, year:
    # (scenario / baseline - 1) * 100
    out_blocks = []
    for tid in trucks:
        base = wide.loc[(tid, SCENARIO_MAP["Baseline (bg only)"])]
        block = {}
        for rowname, sc in SCENARIO_MAP.items():
            vals = wide.loc[(tid, sc)]
            rel = (vals / base - 1.0) * 100.0
            block[rowname] = rel
        block_df = pd.DataFrame(block).T
        block_df.index.name = TRUCK_LABEL[tid]
        out_blocks.append(block_df)

    out = pd.concat(out_blocks, axis=0)

    # format nicely (1 decimal; add %+)
    out_fmt = out.applymap(lambda x: f"{x:+.1f}\\%")
    return out, out_fmt


def create_plot_and_latex_formatted_table(baseline_run_dir: str,
                                          pros_run_dir: str,
                                          # TODO delete this as soon as the true year is inherently encoded!
                                          baseline_true_year: int,
                                          lcia_method: str):
    df_ts = _read_timeseries_inputs(
        baseline_run_dir = OUT_DIR / baseline_run_dir,
        pros_run_dir = OUT_DIR / pros_run_dir,
        baseline_true_year = baseline_true_year,
        baseline_label="base",
    )

    subset = _subset_ts(df_ts, lcia_method, "life-cycle")

    _plot_prospective(subset)

    _, table_fmt = _make_relative_improvement_table(subset)

    latex = table_fmt.to_latex(escape=False, column_format="l" + "r"*table_fmt.shape[1])

    with open(Path(__file__).resolve().parent.parent / "Plots" / "improvements.txt", "w") as text_file:
        text_file.write(latex)


if __name__ == "__main__":
    create_plot_and_latex_formatted_table(
        baseline_run_dir=baseline_run_dir,
        pros_run_dir=pros_run_dir,
        baseline_true_year=baseline_true_year,
        lcia_method="ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)"
    )
