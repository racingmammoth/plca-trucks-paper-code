"""
Create Plots for PLCA Truck Study

This script generates country-level world maps comparing life-cycle impacts
of battery-electric and diesel trucks. It uses results from prospective
study runs to visualize geographical variations.

NEW (2025-06):
- Data-driven color scales per impact category
- Consistent bounds across all years for each category
- Generates one legend per impact category (not per map)
- Passes pre-fetched data to avoid redundant loading
- Uses absolute values for CC, relative/percentage for others (configurable)

Usage:
    python plca/pipelines/create_plots.py --run-dir /path/to/prospective/run

Configuration:
    Edit the constants at the top of this file to match your study setup:
    - SCENARIO: Scenario name to extract from results
    - EV_TRUCK_ID, ICE_TRUCK_ID: Truck identifiers
    - LCIA_METHODS: List of impact categories to visualize
    - YEARS: Years to generate maps for
    - OUT_DIR_MAPS: Output directory for maps (default: Plots/all_countries)
    - OUT_DIR_LEGENDS: Output directory for legends (default: Plots)

Dependencies:
    - country_map_plotter: For map generation functions
    - legend_plotter: For legend generation

Author: Raoul Nicolodi
Date: 2025
"""

import argparse
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime

from country_map_plotter import (
    get_diff_data_for_category,
    calculate_bounds,
    load_world_geometry,
    plot_country_map_with_bounds,
    NUM_BINS,
)
from legend_plotter import plot_colorbar_only


# =============================================================================
# CONFIGURATION - EDIT THESE FOR YOUR STUDY
# =============================================================================

# Parse command line arguments
parser = argparse.ArgumentParser(description='Create country-level world maps')
parser.add_argument('--run-dir', type=str, action='append', default=[],
                    help='Path to run directories (can be specified multiple times)')
args = parser.parse_args()

if not args.run_dir:
    raise ValueError("At least one --run-dir must be provided")

# For create_plots, we need the prospective run directory
# Use the first provided directory
PROSP_RUN_PATH = Path(args.run_dir[0])
if not PROSP_RUN_PATH.exists():
    raise FileNotFoundError(f"Prospective run directory not found: {PROSP_RUN_PATH}")

SCENARIO = "combo_large_lw_eu42"  # Scenario name in the results

# Truck identifiers
EV_TRUCK_ID = "ev_390kw_850kwh"
ICE_TRUCK_ID = "ice_390kw"

# Impact category configuration
LCIA_METHOD_ABBR_EXACT_MAP = {
    "climate_change": "ecoinvent-3.12 - EF v3.1 - climate change - global warming potential (GWP100)",
    "ionising_radiation": "ecoinvent-3.12 - EF v3.1 - ionising radiation: human health - human exposure efficiency relative to u235",
    "land_use": "ecoinvent-3.12 - EF v3.1 - land use - soil quality index",
    "particulate_matter": "ecoinvent-3.12 - EF v3.1 - particulate matter formation - impact on human health",
    "material_resources": "ecoinvent-3.12 - EF v3.1 - material resources: metals/minerals - abiotic depletion potential (ADP): elements (ultimate reserves)",
    "human_toxicity_nc": "ecoinvent-3.12 - EF v3.1 - human toxicity: non-carcinogenic - comparative toxic unit for human (CTUh)",
}

# Select which impact categories to generate maps for
LCIA_METHODS = ["climate_change", "particulate_matter", "human_toxicity_nc"]

# Years to generate maps for (will add 2050 when available)
YEARS = [2025, 2030, 2040, 2050]

# Output directories
OUT_DIR_MAPS = "Plots/all_countries"
OUT_DIR_LEGENDS = "Plots"

# Label configurations for each impact category
# Convention: diff = ICE - EV, so positive = EV better
LCIA_LABELS = {
    "climate_change": "Climate change difference (ICE - EV850) [kg CO₂-eq / tkm]",
    "particulate_matter": "Particulate matter difference (ICE - EV850) [as % of ICE]",
    "human_toxicity_nc": "Human toxicity difference (ICE - EV850) [as % of ICE]",
    "ionising_radiation": "Ionising radiation difference (ICE - EV850) [as % of ICE]",
    "land_use": "Land use difference (ICE - EV850) [as % of ICE]",
    "material_resources": "Material resources difference (ICE - EV850) [as % of ICE]",
}

# For categories with all negative values (EV worse), use percentage-based bounds
# This makes the legend more interpretable
USE_PERCENTAGE_FOR_NON_CC = True

# =============================================================================


def get_ice_values_for_category(
    run_path: Path,
    scenario: str,
    ice_truck_id: str,
    lcia_method_exact: str,
    years: list[int],
) -> pd.DataFrame:
    """
    Get ICE values for a category across multiple years.
    Used to convert absolute differences to percentages for legend labels.
    
    Args:
        run_path: Path to the run directory
        scenario: Scenario name
        ice_truck_id: ICE truck identifier
        lcia_method_exact: Exact LCIA method name
        years: List of years to include
    """
    from country_map_plotter import load_results_long, CaseSpec, stage_values, ROLE_NAME
    
    df = load_results_long(run_path)
    
    all_ice = []
    for year in years:
        ice = CaseSpec(truck_id=ice_truck_id, scenario=scenario, year=year)
        ice_df = stage_values(df, ice, lcia_method_exact=lcia_method_exact)
        ice_df['year'] = year
        all_ice.append(ice_df.rename(columns={'value': 'ice_value'}))
    
    return pd.concat(all_ice, ignore_index=True)


def convert_diff_to_percentage(diff_data: pd.DataFrame, ice_data: pd.DataFrame, negate_diff: bool = False) -> pd.DataFrame:
    """
    Convert absolute differences to percentage differences.
    
    Args:
        diff_data: DataFrame with columns: country, year, diff (ICE - EV)
        ice_data: DataFrame with columns: country, year, ice_value
        negate_diff: If True, negate the percentage (for categories where EV is worse)
        
    Returns:
        DataFrame with columns: country, year, pct_diff
    """
    # Merge diff with ICE values
    merged = pd.merge(
        diff_data,
        ice_data,
        on=['country', 'year'],
        how='left'
    )
    
    # Calculate percentage: (ICE - EV) / ICE * 100 = diff / ice_value * 100
    merged['pct_diff'] = (merged['diff'] / merged['ice_value']) * 100
    
    # For categories where EV is worse (negative diff), negate to make positive = EV worse
    if negate_diff:
        merged['pct_diff'] = -merged['pct_diff']
    
    return merged[['country', 'year', 'pct_diff']]


def main():
    # Validate configuration
    for lcia_method in LCIA_METHODS:
        if lcia_method not in LCIA_METHOD_ABBR_EXACT_MAP:
            raise ValueError(
                f"LCIA_METHOD '{lcia_method}' not in LCIA_METHOD_ABBR_EXACT_MAP. "
                f"Available options: {list(LCIA_METHOD_ABBR_EXACT_MAP.keys())}"
            )

    # Base path
    repo_root = Path(__file__).resolve().parent.parent.parent

    # Load world geometry once (shared across all maps)
    print("Loading world geometry...")
    world = load_world_geometry()
    print(f"  Loaded {len(world)} countries")

    print("\n" + "="*80)
    print("GENERATING WORLD MAPS AND LEGENDS")
    print("="*80)
    print(f"Run: {PROSP_RUN_PATH}")
    print(f"Scenario: {SCENARIO}")
    print(f"EV Truck: {EV_TRUCK_ID}")
    print(f"ICE Truck: {ICE_TRUCK_ID}")
    print(f"Years: {YEARS}")
    print(f"Categories: {LCIA_METHODS}")
    print()

    # Process each impact category
    for lcia_method in LCIA_METHODS:
        lcia_method_exact = LCIA_METHOD_ABBR_EXACT_MAP[lcia_method]
        
        print(f"Processing {lcia_method}...")
        print(f"  Full name: {lcia_method_exact}")
        
        # Step 1: Get difference data for all years
        print(f"  Fetching data across all years...")
        diff_data_all_years = get_diff_data_for_category(
            run_path=PROSP_RUN_PATH,
            scenario=SCENARIO,
            ev_truck_id=EV_TRUCK_ID,
            ice_truck_id=ICE_TRUCK_ID,
            lcia_method_exact=lcia_method_exact,
            years=YEARS,
        )
        
        if len(diff_data_all_years) == 0:
            print(f"  WARNING: No data for {lcia_method}, skipping")
            continue
        
        # Step 2: Calculate consistent bounds from ALL years
        all_diffs = diff_data_all_years['diff'].dropna()
        bounds_abs = calculate_bounds(all_diffs, num_bins=NUM_BINS)
        
        # Determine data characteristics
        crosses_zero = (all_diffs.min() < 0) and (all_diffs.max() > 0)
        all_negative = all_diffs.max() < 0
        all_positive = all_diffs.min() > 0
        mostly_negative = all_diffs.mean() < 0  # For categories like PM that cross zero but are mostly negative
        
        print(f"  Data range: [{all_diffs.min():.6g}, {all_diffs.max():.6g}]")
        print(f"  Mean: {all_diffs.mean():.6g}")
        print(f"  Bounds (absolute): {bounds_abs}")
        
        # For all non-CC categories, use percentage-based bounds
        use_percentage = lcia_method != "climate_change"
        
        # For categories with only negative OR mostly negative values (EV worse),
        # we negate the diff so that positive values = EV worse, higher = more red
        # This includes human_toxicity_nc and particulate_matter
        negate_diff = (all_negative or mostly_negative) and lcia_method != "climate_change"
        
        if use_percentage:
            # Get ICE values to convert to percentages
            print(f"  Fetching ICE values for percentage conversion...")
            ice_data = get_ice_values_for_category(
                run_path=PROSP_RUN_PATH,
                scenario=SCENARIO,
                ice_truck_id=ICE_TRUCK_ID,
                lcia_method_exact=lcia_method_exact,
                years=YEARS,
            )
            
            # Convert diff to percentage: (diff / ice_value) * 100
            # For negated categories, this gives (EV - ICE) / ICE * 100 (positive = EV worse)
            pct_data = convert_diff_to_percentage(diff_data_all_years, ice_data, negate_diff=negate_diff)
            all_pcts = pct_data['pct_diff'].dropna()
            
            # Calculate bounds from the (potentially negated) percentages
            # For negated categories (EV worse), force sequential bounds even if slightly crossing zero
            bounds_pct = calculate_bounds(all_pcts, num_bins=NUM_BINS, force_sequential=negate_diff)
            print(f"  Percentage range: [{all_pcts.min():.1f}%, {all_pcts.max():.1f}%]")
            
            print(f"  Bounds (percentage): {bounds_pct}")
            
            # Use percentage bounds for legend
            bounds_for_legend = bounds_pct
            
            # Update label to reflect the actual convention
            if negate_diff:
                # Convention: (EV - ICE) / ICE * 100, positive = EV worse
                label = LCIA_LABELS.get(lcia_method, f"{lcia_method} difference").replace(
                    "(ICE - EV850)", "(EV850 - ICE)"
                )
            else:
                label = LCIA_LABELS.get(lcia_method, f"{lcia_method} difference")
        else:
            # Use absolute bounds
            bounds_for_legend = bounds_abs
            label = LCIA_LABELS.get(lcia_method, f"{lcia_method} difference")
        
        # Auto-select colormap based on data (considering negation)
        # After negation, all data is positive (EV worse)
        if negate_diff:
            cmap = "Reds"  # Sequential: higher positive = more red = EV worse
            print(f"  Scale: SEQUENTIAL Reds (negated: positive = EV worse)")
        elif all_positive:
            cmap = "Greens"  # Sequential: EV better everywhere
            print(f"  Scale: SEQUENTIAL Greens (all positive, EV better)")
        else:
            # Should not happen for our data, but default to diverging
            cmap = "RdYlGn"  # Diverging: crosses zero
            print(f"  Scale: DIVERGING (crosses zero)")
        
        # Step 3: Generate legend for this category
        print(f"  Generating legend...")
        legend_path = repo_root / OUT_DIR_LEGENDS / f"colorbar_{lcia_method}.png"
        legend_label = label  # Use the label (with potential convention swap for negated categories)
        
        # For percentage-based legends, format tick labels as percentages
        if use_percentage:
            # Create percentage labels for bins
            tick_labels = []
            for i in range(len(bounds_for_legend) - 1):
                lower = bounds_for_legend[i]
                upper = bounds_for_legend[i + 1]
                bin_label = f"{lower:.0f}%–{upper:.0f}%"
                tick_labels.append(bin_label)
            
            plot_colorbar_only(
                bounds=bounds_for_legend,
                out_path=legend_path,
                cmap=cmap,
                label=legend_label,
                tick_labels=tick_labels,
                figsize=(7, 0.6),
                labelfontsize=13,
                textfontsize=12

            )
        else:
            plot_colorbar_only(
                bounds=bounds_for_legend,
                out_path=legend_path,
                cmap=cmap,
                label=legend_label,
                figsize=(10, 0.6),
                labelfontsize=13,
                textfontsize=12
            )
        print(f"  Legend saved: {legend_path}")
        
        # If negating diff, we need to modify the data
        if negate_diff:
            # Create a copy with negated diff values
            diff_data_for_map = diff_data_all_years.copy()
            diff_data_for_map['diff'] = -diff_data_for_map['diff']
            # Recalculate bounds for the negated data (may still slightly cross zero)
            # Force sequential bounds to avoid symmetric colorbar
            bounds_for_map = calculate_bounds(diff_data_for_map['diff'].dropna(), num_bins=NUM_BINS, force_sequential=True)
            print(f"  Using negated diff for map (positive = EV worse)")
            print(f"  Map bounds (negated): {bounds_for_map}")
        else:
            diff_data_for_map = diff_data_all_years
            bounds_for_map = bounds_abs
        
        # Step 4: Generate maps for each year using the SAME bounds and cmap
        for year in YEARS:
            print(f"  Generating map for year {year}...")
            try:
                plot_country_map_with_bounds(
                    diff_data_all_years=diff_data_for_map,
                    world=world,
                    year=year,
                    bounds=bounds_for_map,  # Use bounds matching the data
                    lcia_method_abbr=lcia_method,
                    out_dir=OUT_DIR_MAPS,
                    geo_key="shortname",
                    cmap=cmap,  # Pass the selected colormap
                )
                print(f"    Map saved for {year}")
            except Exception as e:
                print(f"    ERROR for {year}: {e}")
                raise

    print()
    print("="*80)
    print("ALL MAPS AND LEGENDS GENERATED SUCCESSFULLY!")
    print(f"Maps: {OUT_DIR_MAPS}/")
    print(f"Legends: {OUT_DIR_LEGENDS}/")
    print("="*80)


if __name__ == "__main__":
    main()
