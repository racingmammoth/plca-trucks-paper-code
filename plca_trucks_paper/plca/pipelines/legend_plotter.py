"""
Legend Plotter for PLCA Truck Study

Generates standalone colorbar legends for world map visualizations.
Color scales are now data-driven, calculated from the actual impact data ranges.

Usage:
    # Call once per impact category with calculated bounds
    from legend_plotter import plot_colorbar_only
    
    bounds = calculate_bounds_from_data(category_data)  # Your function
    plot_colorbar_only(
        bounds=bounds,
        out_path=output_path,
        cmap="Greens" or "RdYlGn",
        label="Your label"
    )

For diverging scales (crossing zero), use cmap="RdYlGn" with bounds like [-x, 0, x]
For sequential scales (all positive or all negative), use cmap="Greens" with bounds [0, x]

Author: Raoul Nicolodi
Date: 2025
"""

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.colors import BoundaryNorm
import numpy as np
from pathlib import Path
from typing import Optional


def plot_colorbar_only(
    *,
    bounds: list[float],
    out_path: Path,
    cmap: str = "Greens",
    label: str = "",
    tick_labels: Optional[list[str]] = None,
    figsize: tuple[float, float] = (6, 0.6),
    labelfontsize: float = 10,
    textfontsize: float = 9
) -> None:
    """
    Create a standalone colorbar legend with specified bounds.
    
    Args:
        bounds: List of boundary values for color bins (e.g., [0, 0.028, 0.056, 0.084, 0.112, 0.14])
        out_path: Output path for the PNG file
        cmap: Colormap name ("Greens" for sequential, "RdYlGn" for diverging)
        label: Label text for the colorbar
        tick_labels: Optional custom labels for each bin. If None, uses range labels like "0.0-0.028"
        figsize: Figure dimensions (width, height) in inches. Default is (6, 0.6).
    """
    norm = BoundaryNorm(bounds, ncolors=plt.get_cmap(cmap).N, clip=True)

    fig, ax = plt.subplots(figsize=figsize)
    fig.subplots_adjust(bottom=0.5)

    sm = mpl.cm.ScalarMappable(norm=norm, cmap=cmap)
    sm.set_array([])

    cbar = fig.colorbar(
        sm,
        cax=ax,
        orientation="horizontal",
        ticks=[],  # No ticks at all
        spacing="proportional",
    )
    cbar.set_label(label, fontsize=labelfontsize, labelpad=10)

    # Add range labels centered under each segment
    if tick_labels is None:
        # Generate default range labels
        tick_labels = []
        for i in range(len(bounds)-1):
            lower = bounds[i]
            upper = bounds[i+1]
            # Format based on magnitude
            if abs(upper - lower) < 1e-6:
                label = f"{lower:.2e}–{upper:.2e}"
            elif abs(upper - lower) < 0.01:
                label = f"{lower:.4f}–{upper:.4f}"
            elif abs(upper - lower) < 1:
                label = f"{lower:.3f}–{upper:.3f}"
            else:
                label = f"{lower:.1f}–{upper:.1f}"
            tick_labels.append(label)
    
    for i, label in enumerate(tick_labels):
        x = (bounds[i] + bounds[i+1]) / 2
        cbar.ax.text(x, -0.3, label, ha='center', va='top', fontsize=textfontsize)

    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def calculate_bounds(
    diff_values: np.ndarray,
    num_bins: int = 5,
    force_sequential: bool = False,
    padding: float = 0.05,
) -> list[float]:
    """
    Calculate appropriate bounds for a color scale based on data.
    
    Args:
        diff_values: Array of difference values (ICE - EV convention)
        num_bins: Number of discrete color bins
        force_sequential: If True, always use sequential scale even if data crosses zero
        padding: Fraction of range to add as padding (default 5%)
    
    Returns:
        List of boundary values for BoundaryNorm
    """
    vmin = float(np.nanmin(diff_values))
    vmax = float(np.nanmax(diff_values))
    
    if not force_sequential and vmin < 0 and vmax > 0:
        # Diverging: symmetric around zero
        max_abs = max(abs(vmin), abs(vmax))
        max_abs *= (1 + padding)  # Add padding
        bounds = list(np.linspace(-max_abs, max_abs, num_bins + 1))
    else:
        # Sequential: from min to max
        range_val = vmax - vmin
        padding_val = range_val * padding
        bounds = list(np.linspace(vmin - padding_val, vmax + padding_val, num_bins + 1))
    
    return bounds


if __name__ == "__main__":
    # Example usage for climate change (backward compatibility)
    # These bounds are in kg CO2-eq/tkm * 1000, so divide by 1000 for actual values
    # But the actual values from data should be used instead
    
    # For demonstration, show climate change with data-driven bounds
    # In practice, this should be called from create_plots.py with actual data
    
    # Default climate change bounds (for backward compatibility)
    # These correspond to [0, 0.028, 0.056, 0.084, 0.112, 0.14] in kg CO2-eq/tkm
    CC_BOUNDS = [0, 28, 56, 84, 112, 140]  # Values * 1000 for display
    
    plot_colorbar_only(
        bounds=CC_BOUNDS,
        out_path=Path(__file__).resolve().parent.parent.parent / "plots" / "colorbar_climate_change.png",
        cmap="Greens",
        label="Avoided climate change vs diesel (Diesel - EV850) [g CO₂-eq / tkm]",
        tick_labels=["0-28", "28-56", "56-84", "84-112", "112-140"],
    )
    
    print("Generated default climate change colorbar.")
    print("Note: For other categories, call this function with data-driven bounds.")
