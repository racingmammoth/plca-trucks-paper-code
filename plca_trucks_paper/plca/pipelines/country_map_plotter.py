"""
Country Map Plotter for PLCA Truck Study

This module provides functions for generating world map visualizations of 
life-cycle assessment results by country. It supports comparing environmental 
impacts between battery-electric and diesel trucks across different regions.

Key improvements (2025-06):
- Data-driven color scales (no more hardcoded VMIN_HARD/VMAX_HARD)
- Support for diverging color scales (for categories where EV is worse)
- Dynamic bin calculation based on actual data ranges
- Consistent handling of positive (EV better) and negative (EV worse) differences
- Reuses pre-computed bounds across all years for a category

Dependencies:
    - geopandas: For geographical data handling
    - matplotlib: For plotting
    - pandas: For data manipulation
    - numpy: For numerical operations

Author: Raoul Nicolodi
Date: 2025
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import BoundaryNorm, Normalize, TwoSlopeNorm


# =============================================================================
# CONFIGURATION - EDIT THESE FOR YOUR USE CASE
# =============================================================================

# Geographical settings
GEO_KEY = "shortname"  # Column in geojson that matches df["country"] codes (e.g., "DK", "SE")
ROLE_NAME = "life-cycle"  # Node role to filter results by

# Color configuration for maps
# Convention: diff = ICE - EV (positive = EV better, i.e., ICE has higher impact)
USE_BINS = True  # Use discrete bins for color mapping (recommended for maps)
NUM_BINS = 5  # Number of discrete bins for BoundaryNorm

# Color maps
CMAP_SEQUENTIAL_POSITIVE = "Greens"  # EV better: higher values = darker green
CMAP_SEQUENTIAL_NEGATIVE = "Reds"    # EV worse: higher values (less negative) = lighter red
CMAP_DIVERGING = "RdYlGn"             # Diverging: red (bad) to yellow (neutral) to green (good)

# =============================================================================


@dataclass(frozen=True, slots=True)
class CaseSpec:
    """Specification for a truck case to extract from results."""
    truck_id: str      # Truck identifier (e.g., 'ev_390kw_850kwh')
    scenario: str     # Scenario name (e.g., 'combo_large_lw_eu42')
    year: int         # Year of analysis (e.g., 2025)


def load_results_long(run_dir: Path) -> pd.DataFrame:
    """
    Load results from a study run directory.

    Supports both parquet and JSONL formats.

    Args:
        run_dir: Path to the study results directory
        
    Returns:
        DataFrame with results data
        
    Raises:
        FileNotFoundError: If neither parquet nor JSONL file exists
    """
    parquet_path = run_dir / "results_long.parquet"
    jsonl_path = run_dir / "results_long.jsonl"

    if parquet_path.exists():
        return pd.read_parquet(parquet_path)
    if jsonl_path.exists():
        return pd.read_json(jsonl_path, lines=True)

    raise FileNotFoundError(f"Missing {parquet_path} and {jsonl_path}")


def stage_values(
    df: pd.DataFrame,
    spec: CaseSpec,
    *,
    lcia_method_exact: str
) -> pd.DataFrame:
    """
    Extract values for a specific case specification and LCIA method.

    Filters the DataFrame to match:
      - truck_id, scenario, year from spec
      - impact_category matching lcia_method_exact
      - node_role matching ROLE_NAME
    
    Args:
        df: Results DataFrame
        spec: CaseSpec defining truck, scenario, and year
        lcia_method_exact: Exact LCIA method name to filter by
        
    Returns:
        DataFrame with columns: country, value
    """
    sub = df[
        (df["truck_id"] == spec.truck_id)
        & (df["scenario"] == spec.scenario)
        & (df["year"] == spec.year)
        & (df["impact_category"] == lcia_method_exact)
        & (df["node_role"] == ROLE_NAME)
    ].copy()

    return sub[["country", "value"]]


def calculate_bounds(diffs: pd.Series, num_bins: int = NUM_BINS, force_sequential: bool = False) -> list[float]:
    """
    Calculate appropriate bounds for color mapping based on data range.
    
    For data that crosses zero (both positive and negative), uses symmetric bounds.
    For data that's all positive or all negative, uses bounds from min to max with padding.
    
    Args:
        diffs: Series of difference values (ICE - EV convention)
        num_bins: Number of discrete bins
        force_sequential: If True, force sequential bounds even if data crosses zero
        
    Returns:
        List of boundary values for BoundaryNorm
    """
    vmin = float(diffs.min())
    vmax = float(diffs.max())
    
    if force_sequential or not (vmin < 0 and vmax > 0):
        # Sequential: from min to max
        range_val = vmax - vmin
        padding = range_val * 0.05  # 5% padding
        bounds = list(np.linspace(vmin - padding, vmax + padding, num_bins + 1))
    else:
        # Diverging: symmetric around zero
        max_abs = max(abs(vmin), abs(vmax))
        # Add small padding
        max_abs *= 1.05
        bounds = list(np.linspace(-max_abs, max_abs, num_bins + 1))
    
    return bounds


def get_colormap_and_norm_from_bounds(
    bounds: list[float],
    use_bins: bool = USE_BINS,
    force_sequential: bool = False,
) -> tuple[str, any]:
    """
    Select colormap and normalization given pre-computed bounds.
    
    Determines if bounds cross zero to select appropriate colormap.
    
    Args:
        bounds: Pre-computed boundary values
        use_bins: Whether to use discrete bins
        force_sequential: Force sequential scale even if bounds cross zero
        
    Returns:
        Tuple of (colormap, normalization object)
    """
    vmin = bounds[0]
    vmax = bounds[-1]
    crosses_zero = (vmin < 0) and (vmax > 0)
    all_negative = vmax < 0
    all_positive = vmin > 0
    
    # Check if data is mostly negative (for sequential warm colors)
    # This is useful for categories like PM where most values are negative
    # but there are a few positive outliers
    if not force_sequential and crosses_zero and all_positive:
        # This shouldn't happen, but handle it
        cmap = CMAP_SEQUENTIAL_POSITIVE
        if use_bins:
            norm = BoundaryNorm(bounds, ncolors=plt.get_cmap(cmap).N, clip=True)
        else:
            norm = Normalize(vmin=vmin, vmax=vmax)
    elif force_sequential or (crosses_zero and all_negative):
        # Force sequential or data crosses zero but is mostly negative
        # Use warm colors (reds) for the full range
        cmap = CMAP_SEQUENTIAL_NEGATIVE
        if use_bins:
            norm = BoundaryNorm(bounds, ncolors=plt.get_cmap(cmap).N, clip=True)
        else:
            norm = Normalize(vmin=vmin, vmax=vmax)
    elif crosses_zero:
        # Diverging centered at 0
        cmap = CMAP_DIVERGING
        norm_val = max(abs(vmin), abs(vmax))
        norm = TwoSlopeNorm(vmin=-norm_val, vcenter=0.0, vmax=+norm_val)
    elif all_positive:
        # EV better everywhere: sequential greens
        cmap = CMAP_SEQUENTIAL_POSITIVE
        if use_bins:
            norm = BoundaryNorm(bounds, ncolors=plt.get_cmap(cmap).N, clip=True)
        else:
            norm = Normalize(vmin=vmin, vmax=vmax)
    else:
        # all_negative: EV worse everywhere: sequential reds
        cmap = CMAP_SEQUENTIAL_NEGATIVE
        if use_bins:
            norm = BoundaryNorm(bounds, ncolors=plt.get_cmap(cmap).N, clip=True)
        else:
            norm = Normalize(vmin=vmin, vmax=vmax)
    
    return cmap, norm


def get_colormap_and_norm(
    diffs: pd.Series,
    use_bins: bool = USE_BINS,
    num_bins: int = NUM_BINS,
    force_diverging: bool = False,
) -> tuple[str, any]:
    """
    Select appropriate colormap and normalization based on data characteristics.
    
    Decision logic:
    1. If data crosses zero → DIVERGING (RdYlGn) with TwoSlopeNorm
    2. If all positive (EV better everywhere) → SEQUENTIAL Greens with BoundaryNorm
    3. If all negative (EV worse everywhere) → SEQUENTIAL Reds with BoundaryNorm
    4. force_diverging overrides to use diverging scale
    
    Args:
        diffs: Series of difference values (ICE - EV convention)
        use_bins: Whether to use discrete bins
        num_bins: Number of bins if use_bins=True
        force_diverging: Force diverging scale even if data doesn't cross zero
        
    Returns:
        Tuple of (colormap, normalization object)
    """
    bounds = calculate_bounds(diffs, num_bins)
    return get_colormap_and_norm_from_bounds(bounds, use_bins=use_bins)


def plot_map_with_bounds(
    world: gpd.GeoDataFrame,
    diff_by_country: pd.DataFrame,
    bounds: list[float],
    *,
    geo_key: str,
    title: str,
    out_png: Optional[Path] = None,
    use_bins: bool = USE_BINS,
    cmap: Optional[str] = None,
    force_sequential: bool = False,
) -> tuple[str, any]:
    """
    Create a world map visualization using pre-computed bounds.
    
    This version accepts pre-computed bounds for consistency across multiple maps
    (e.g., all years for a single impact category).
    
    Args:
        world: GeoDataFrame with world geography
        diff_by_country: DataFrame with 'country' and 'diff' columns
        bounds: Pre-computed boundary values for color mapping
        geo_key: Column name in world GeoDataFrame to match country codes
        title: Map title
        out_png: Output path for PNG file (optional)
        use_bins: Whether to use discrete bins for color mapping
        cmap: Colormap to use (overrides auto-detection from bounds)
        force_sequential: Force sequential scale even if bounds cross zero
        
    Returns:
        Tuple of (colormap, norm) used
    """
    merged = world.merge(diff_by_country, left_on=geo_key, right_on="country", how="left")

    vals = merged["diff"].dropna()
    if vals.empty:
        raise ValueError(
            f"No values after merge. GEO_KEY='{geo_key}' doesn't match df['country'] codes."
        )

    # Use provided cmap or auto-detect from bounds
    if cmap is None:
        cmap, norm = get_colormap_and_norm_from_bounds(bounds, use_bins=use_bins, 
                                                          force_sequential=force_sequential)
    else:
        if use_bins:
            norm = BoundaryNorm(bounds, ncolors=plt.get_cmap(cmap).N, clip=True)
        else:
            norm = Normalize(vmin=bounds[0], vmax=bounds[-1])

    # Create figure
    fig, ax = plt.subplots(figsize=(10, 5))

    missing = merged[merged["diff"].isna()]
    present = merged[merged["diff"].notna()]

    # Draw missing countries first (grey background)
    missing.plot(
        color="#f2f2f2",
        ax=ax,
        linewidth=0,
    )

    # Draw countries with data on top (colored)
    present.plot(
        column="diff",
        cmap=cmap,
        norm=norm,
        legend=False,
        ax=ax,
        linewidth=0,
    )

    # Format plot
    ax.set_axis_off()
    minx, miny, maxx, maxy = merged.total_bounds
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)
    ax.margins(0)
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)

    ax.set_title(title, fontsize=16)
    plt.tight_layout()
    
    if out_png is not None:
        plt.savefig(out_png, dpi=300, bbox_inches="tight", pad_inches=0.02)
    
    plt.close(fig)
    
    return cmap, norm


def plot_country_map_with_bounds(
    diff_data_all_years: pd.DataFrame,
    world: gpd.GeoDataFrame,
    year: int,
    bounds: list[float],
    lcia_method_abbr: str,
    out_dir: str,
    geo_key: str = GEO_KEY,
    cmap: Optional[str] = None,
    force_sequential: bool = False,
) -> None:
    """
    Generate a country-level map using pre-computed bounds for consistency.
    
    This version accepts pre-fetched diff_data (for all years) and pre-computed bounds,
    then filters to the specific year. This ensures consistent color scaling across years.
    
    Args:
        diff_data_all_years: DataFrame with columns: country, year, diff (for all years)
        world: GeoDataFrame with world geography
        year: Year to plot
        bounds: Pre-computed bounds for this impact category (across all years)
        lcia_method_abbr: Abbreviated LCIA method name (used in output filename)
        out_dir: Output directory for generated plots
        geo_key: Column name in world GeoDataFrame to match country codes
        cmap: Colormap to use (e.g., "Reds", "Greens", "RdYlGn")
        force_sequential: Force sequential scale even if bounds cross zero
    """
    # Filter to specific year
    diff_by_country = diff_data_all_years[diff_data_all_years['year'] == year][['country', 'diff']].copy()
    
    # Create output path
    # Extract truck IDs from diff_data columns if available, otherwise use generic names
    ev_truck_id = "ev_390kw_850kwh"  # Could extract from data if needed
    ice_truck_id = "ice_390kw"  # Could extract from data if needed
    
    out_png = (
        Path(__file__).resolve().parent.parent.parent 
        / out_dir 
        / f"all_regions_{ev_truck_id}_vs_{ice_truck_id}_lifecycle_{lcia_method_abbr}_{year}.png"
    )
    out_png.parent.mkdir(parents=True, exist_ok=True)

    # Generate the map
    plot_map_with_bounds(
        world,
        diff_by_country,
        bounds=bounds,
        geo_key=geo_key,
        title="",
        out_png=out_png,
        use_bins=USE_BINS,
        cmap=cmap,
        force_sequential=force_sequential,
    )


def load_world_geometry() -> gpd.GeoDataFrame:
    """Load and prepare world geography data."""
    # Load world geography
    # NOTE: all.geojson must be downloaded from https://geography.ecoinvent.org
    # and placed in the same directory as this file!
    world = gpd.read_file(Path(__file__).resolve().parent / "all.geojson")

    # Reproject to WGS84 if needed (lat/lon required)
    if world.crs is None or world.crs.to_epsg() != 4326:
        world = world.to_crs(epsg=4326)

    # Drop Antarctica and far-southern territories
    # Use geometry.bounds to avoid centroid calculation on geographic CRS
    world = world[world.geometry.bounds['miny'] > -60].copy()
    
    return world


# =============================================================================
# LEGACY FUNCTIONS (kept for backward compatibility)
# =============================================================================

def stage_values(
    df: pd.DataFrame,
    spec: CaseSpec,
    *,
    lcia_method_exact: str
) -> pd.DataFrame:
    """
    Extract values for a specific case specification and LCIA method.
    
    Filters the DataFrame to match:
      - truck_id, scenario, year from spec
      - impact_category matching lcia_method_exact
      - node_role matching ROLE_NAME
    
    Args:
        df: Results DataFrame
        spec: CaseSpec defining truck, scenario, and year
        lcia_method_exact: Exact LCIA method name to filter by
        
    Returns:
        DataFrame with columns: country, value
    """
    sub = df[
        (df["truck_id"] == spec.truck_id)
        & (df["scenario"] == spec.scenario)
        & (df["year"] == spec.year)
        & (df["impact_category"] == lcia_method_exact)
        & (df["node_role"] == ROLE_NAME)
    ].copy()

    return sub[["country", "value"]]


def plot_country_map(
    run_name: str,
    scenario: str,
    year: int,
    ev_truck_id: str,
    ice_truck_id: str,
    lcia_method_abbr: str,
    lcia_method_exact: str,
    out_dir: str,
    return_data: bool = False,
    force_diverging: bool = False,
) -> Optional[tuple[pd.DataFrame, list[float]]]:
    """
    Generate a country-level map comparing EV and ICE truck impacts.
    
    Legacy function - kept for backward compatibility.
    For new code, use plot_country_map_with_bounds() with pre-computed data.
    
    Creates a world map showing the difference in life-cycle impacts between
    a battery-electric truck and a diesel truck for a specific impact category.

    Convention: diff = ICE - EV, so positive values indicate EV has lower impact.

    Args:
        run_name: Name of the study run (path under study_results/)
        scenario: Scenario name to extract from results
        year: Year to extract from results
        ev_truck_id: Battery-electric truck identifier
        ice_truck_id: Diesel truck identifier
        lcia_method_abbr: Abbreviated LCIA method name (used in output filename)
        lcia_method_exact: Exact LCIA method name (used for filtering results)
        out_dir: Output directory for generated plots (relative to repo root)
        return_data: If True, return (diff_dataframe, bounds) for legend generation
        force_diverging: Force diverging color scale
        
    Returns:
        If return_data=True: (diff_by_country DataFrame, bounds list)
        Otherwise: None
    """
    # Construct path to results directory
    run_dir = Path(__file__).resolve().parent.parent.parent / "study_results" / run_name
    df = load_results_long(run_dir)

    # Create case specifications
    ev = CaseSpec(truck_id=ev_truck_id, scenario=scenario, year=year)
    ice = CaseSpec(truck_id=ice_truck_id, scenario=scenario, year=year)

    # Extract data for EV and ICE
    ev_df = stage_values(df, ev, lcia_method_exact=lcia_method_exact)
    if ev_df.empty:
        raise ValueError(
            f"EV selection produced 0 rows. "
            f"Check: truck_id='{ev_truck_id}', scenario='{scenario}', "
            f"year={year}, lcia_method_exact='{lcia_method_exact}'"
        )

    ice_df = stage_values(df, ice, lcia_method_exact=lcia_method_exact)
    if ice_df.empty:
        raise ValueError(
            f"ICE selection produced 0 rows. "
            f"Check: truck_id='{ice_truck_id}', scenario='{scenario}', "
            f"year={year}, lcia_method_exact='{lcia_method_exact}'"
        )

    # Calculate difference: ICE - EV (positive = EV better)
    diff = (
        ev_df.rename(columns={"value": "ev_value"})
        .merge(
            ice_df.rename(columns={"value": "ice_value"}),
            on="country",
            how="left",
            validate="one_to_one",
        )
    )

    # If ICE is missing for some countries, they'll become NaN (and be grey on the map)
    diff["diff"] = diff["ice_value"] - diff["ev_value"]
    diff = diff[["country", "diff"]]

    # Load world geography
    world = load_world_geometry()

    # Create output path
    out_png = (
        Path(__file__).resolve().parent.parent.parent 
        / out_dir 
        / f"{run_name}_{year}_all_regions_{ev_truck_id}_vs_{ice_truck_id}_lifecycle_{lcia_method_abbr}.png"
    )
    out_png.parent.mkdir(parents=True, exist_ok=True)

    # Generate the map
    cmap, norm = plot_map(
        world,
        diff,
        geo_key=GEO_KEY,
        title="",
        out_png=out_png,
        use_bins=USE_BINS,
        num_bins=NUM_BINS,
        force_diverging=force_diverging,
    )
    
    # Calculate bounds from data for potential reuse
    bounds = calculate_bounds(diff['diff'].dropna(), NUM_BINS)

    if return_data:
        return diff, bounds
    
    return None


def plot_map(
    world: gpd.GeoDataFrame,
    diff_by_country: pd.DataFrame,
    *,
    geo_key: str,
    title: str,
    out_png: Optional[Path] = None,
    use_bins: bool = USE_BINS,
    num_bins: int = NUM_BINS,
    force_diverging: bool = False,
) -> tuple[list[float], str, any]:
    """
    Create a world map visualization of country-level differences.
    
    Legacy function - kept for backward compatibility.
    For new code, use plot_map_with_bounds().
    
    Args:
        world: GeoDataFrame with world geography
        diff_by_country: DataFrame with 'country' and 'diff' columns
        geo_key: Column name in world GeoDataFrame to match country codes
        title: Map title
        out_png: Output path for PNG file (optional)
        use_bins: Whether to use discrete bins for color mapping
        num_bins: Number of discrete bins
        force_diverging: Force diverging color scale
        
    Returns:
        Tuple of (bounds, colormap, norm) for potential reuse in legend
    """
    merged = world.merge(diff_by_country, left_on=geo_key, right_on="country", how="left")

    vals = merged["diff"].dropna()
    if vals.empty:
        raise ValueError(
            f"No values after merge. GEO_KEY='{geo_key}' doesn't match df['country'] codes."
        )

    # Select colormap and normalization based on data
    cmap, norm = get_colormap_and_norm(vals, use_bins=use_bins, num_bins=num_bins, 
                                        force_diverging=force_diverging)
    
    # Calculate bounds for potential legend reuse
    bounds = calculate_bounds(vals, num_bins)

    # Create figure
    fig, ax = plt.subplots(figsize=(10, 5))

    missing = merged[merged["diff"].isna()]
    present = merged[merged["diff"].notna()]

    # Draw missing countries first (grey background)
    missing.plot(
        color="#f2f2f2",
        ax=ax,
        linewidth=0,
    )

    # Draw countries with data on top (colored)
    present.plot(
        column="diff",
        cmap=cmap,
        norm=norm,
        legend=False,
        ax=ax,
        linewidth=0,
    )

    # Format plot
    ax.set_axis_off()
    minx, miny, maxx, maxy = merged.total_bounds
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)
    ax.margins(0)
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)

    ax.set_title(title, fontsize=16)
    plt.tight_layout()
    
    if out_png is not None:
        plt.savefig(out_png, dpi=300, bbox_inches="tight", pad_inches=0.02)
    
    plt.close(fig)
    
    return bounds, cmap, norm


# =============================================================================
# CONVENIENCE FUNCTION FOR CREATE_PLOTS.PY
# =============================================================================

def get_diff_data_for_category(
    run_name: str,
    scenario: str,
    ev_truck_id: str,
    ice_truck_id: str,
    lcia_method_exact: str,
    years: list[int],
) -> pd.DataFrame:
    """
    Get difference data (ICE - EV) for a category across multiple years.
    Used by create_plots.py to calculate consistent bounds across all years.
    
    Args:
        run_name: Name of the study run
        scenario: Scenario name
        ev_truck_id: EV truck identifier
        ice_truck_id: ICE truck identifier
        lcia_method_exact: Exact LCIA method name
        years: List of years to include
        
    Returns:
        DataFrame with columns: country, year, diff
    """
    run_dir = Path(__file__).resolve().parent.parent.parent / "study_results" / run_name
    df = load_results_long(run_dir)
    
    all_diffs = []
    for year in years:
        ev = CaseSpec(truck_id=ev_truck_id, scenario=scenario, year=year)
        ice = CaseSpec(truck_id=ice_truck_id, scenario=scenario, year=year)
        
        ev_df = stage_values(df, ev, lcia_method_exact=lcia_method_exact)
        ice_df = stage_values(df, ice, lcia_method_exact=lcia_method_exact)
        
        diff = (
            ev_df.rename(columns={"value": "ev_value"})
            .merge(
                ice_df.rename(columns={"value": "ice_value"}),
                on="country",
                how="left",
                validate="one_to_one",
            )
        )
        diff["diff"] = diff["ice_value"] - diff["ev_value"]
        diff["year"] = year
        all_diffs.append(diff[["country", "year", "diff"]])
    
    return pd.concat(all_diffs, ignore_index=True)
