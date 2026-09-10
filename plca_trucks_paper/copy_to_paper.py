#!/usr/bin/env python3
"""
Copy Script for pLCA Paper

Copies ALL generated files from Plots/ directory and SI tables from tables/ directory 
to the paper directory.
This ensures the code repo (Plots/ and tables/) is the source of truth, and the paper
directory is just a copy for LaTeX compilation.

Features:
- FLAT structure: All files copied directly to paper directory root (no subdirectories)
- SI tables copied to si/tables/ subdirectory
- AUTO-RENAME: Files with long names are automatically renamed to match submission
  platform filename length requirements (e.g., all_regions_...climate_change_... -> all_ev_vs_ice_lifecycle_cc_...)

Usage:
    python copy_to_paper.py --paper-dir /path/to/paper

    # With force overwrite (default)
    python copy_to_paper.py --paper-dir /path/to/paper --force

    # Dry run (show what would be copied)
    python copy_to_paper.py --paper-dir /path/to/paper --dry-run

    # Keep subdirectory structure (not recommended for submission)
    python copy_to_paper.py --paper-dir /path/to/paper --no-flatten
"""

import argparse
import os
import shutil
from pathlib import Path


class Colors:
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'


def print_info(msg):
    print(f"{Colors.BLUE}[INFO] {msg}{Colors.END}")


def print_success(msg):
    print(f"{Colors.GREEN}[SUCCESS] {msg}{Colors.END}")


def print_warning(msg):
    print(f"{Colors.YELLOW}[WARNING] {msg}{Colors.END}")


def print_error(msg):
    print(f"{Colors.RED}[ERROR] {msg}{Colors.END}")


def rename_for_submission(filename):
    """
    Rename files to match submission platform requirements (short names).
    Infers the pattern from the filename structure.
    
    Examples:
        all_regions_ev_390kw_850kwh_vs_ice_390kw_lifecycle_climate_change_2025.png
        -> all_ev_vs_ice_lifecycle_cc_2025.png
    
        all_regions_ev_390kw_850kwh_vs_ice_390kw_lifecycle_human_toxicity_nc_2025.png
        -> all_ev_vs_ice_lifecycle_ht_nc_2025.png
    
        all_regions_ev_390kw_850kwh_vs_ice_390kw_lifecycle_particulate_matter_2025.png
        -> all_ev_vs_ice_lifecycle_pm_2025.png
    """
    name = str(filename)
    
    # Separate name and extension
    name_parts = name.rsplit('.', 1)
    if len(name_parts) == 2:
        basename, extension = name_parts
    else:
        basename, extension = name, ""
    
    # Pattern: all_regions_ev_390kw_850kwh_vs_ice_390kw_lifecycle_{category}_{year}
    prefix = "all_regions_ev_390kw_850kwh_vs_ice_390kw_lifecycle_"
    if basename.startswith(prefix):
        # Extract the part after the prefix
        rest = basename[len(prefix):]
        
        # Impact category patterns in filenames (inferred from existing files)
        # The new files use abbreviated category names like "human_toxicity_nc", "climate_change"
        # We need to map these to the short codes used in old filenames
        category_replacements = [
            ("human_toxicity_nc", "ht"),
            ("human_toxicity", "ht"),
            ("climate_change", "cc"),
            ("particulate_matter", "pm"),
            ("pm_formation", "pm"),
        ]
        
        # Apply replacements (check each pattern)
        for pattern, replacement in category_replacements:
            if pattern in rest.lower():
                rest = rest.lower().replace(pattern, replacement)
                break
        
        # Clean up the rest: keep alphanumeric, underscores, hyphens, and dots
        cleaned_rest = []
        for c in rest:
            if c.isalnum() or c in "_-.":
                cleaned_rest.append(c)
        rest = "".join(cleaned_rest)
        
        # Remove consecutive underscores
        while "__" in rest:
            rest = rest.replace("__", "_")
        
        # Strip leading/trailing underscores
        rest = rest.strip("_")
        
        # Reconstruct with short prefix
        new_basename = f"all_ev_vs_ice_lifecycle_{rest}"
        
        # Add extension back
        if extension:
            return f"{new_basename}.{extension}"
        return new_basename
    
    # If no pattern matches, return original filename
    return name


def copy_files(source_dir, target_dir, dry_run=False, force=True, extensions=None, flatten=True):
    """
    Copy all files with specified extensions from source_dir to target_dir.
    
    Args:
        source_dir: Path to source directory (Plots/)
        target_dir: Path to target directory (paper directory)
        dry_run: If True, only show what would be copied
        force: If True, overwrite existing files
        extensions: List of file extensions to copy (default: .png, .tex, .csv)
        flatten: If True, copy all files directly to target_dir (no subdirectories)
    
    Returns:
        Number of files copied
    """
    if extensions is None:
        extensions = ['.png', '.tex', '.csv', '.txt']
    
    source_dir = Path(source_dir)
    target_dir = Path(target_dir)
    
    if not source_dir.exists():
        print_error(f"Source directory not found: {source_dir}")
        return 0
    
    if not target_dir.exists():
        print_error(f"Target directory not found: {target_dir}")
        return 0
    
    copied_count = 0
    
    # Walk through source directory
    for source_file in source_dir.rglob('*'):
        if source_file.is_file():
            # Check if file has one of the target extensions
            if any(source_file.name.endswith(ext) for ext in extensions):
                # Skip files not used in manuscript
                if source_file.name.endswith('_by_country.png'):
                    print_info(f"Skipping (not in manuscript): {source_file.name}")
                    continue
                
                # Auxiliary files for manuscript generation (not included in manuscript itself)
                auxiliary_files = [
                    'all_categories_by_country.csv', 
                    'stages_impactcats_all_categories.csv',
                    'panel_table.csv', 
                    'panel_table_caption.tex', 
                    'improvements.txt'
                ]
                
                is_auxiliary = source_file.name in auxiliary_files or source_file.name.startswith('panel_table_part')
                
                target_filename = source_file.name
                
                # Apply filename renaming for submission platform
                target_filename = rename_for_submission(target_filename)
                
                if flatten:
                    # Auxiliary files go to source_data/ subfolder
                    if is_auxiliary:
                        target_file = target_dir / "source_data" / target_filename
                    else:
                        # Copy directly to target_dir (flat structure)
                        target_file = target_dir / target_filename
                else:
                    # Maintain subdirectory structure
                    rel_path = source_file.relative_to(source_dir)
                    target_file = target_dir / rel_path
                
                if dry_run:
                    print_info(f"[DRY RUN] Would copy: {source_file.name} -> {target_file}")
                    copied_count += 1
                else:
                    # Check if we should copy
                    should_copy = force
                    if not force and target_file.exists():
                        # Only skip if source is older
                        if source_file.stat().st_mtime <= target_file.stat().st_mtime:
                            should_copy = False
                    
                    if should_copy:
                        try:
                            # Create parent directory if it doesn't exist
                            target_file.parent.mkdir(parents=True, exist_ok=True)
                            
                            shutil.copy2(source_file, target_file)
                            print_success(f"✓ Copied: {source_file.name} -> {target_filename}")
                            copied_count += 1
                        except Exception as e:
                            print_error(f"Failed to copy {source_file.name}: {e}")
                    else:
                        print_info(f"⏭  Skipped (up-to-date): {source_file.name}")
    
    return copied_count


def main():
    parser = argparse.ArgumentParser(
        description='Copy generated files from Plots/ to paper directory'
    )
    parser.add_argument(
        '--paper-dir',
        type=str,
        required=True,
        help='Path to paper directory'
    )
    parser.add_argument(
        '--source-dir',
        type=str,
        default=None,
        help='Path to source Plots/ directory (default: auto-detect)'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Only show what would be copied, do not execute'
    )
    parser.add_argument(
        '--force',
        action='store_true',
        default=True,
        help='Overwrite existing files (default: True)'
    )
    parser.add_argument(
        '--no-force',
        action='store_true',
        help='Do not overwrite existing files'
    )
    parser.add_argument(
        '--extensions',
        type=str,
        nargs='+',
        default=None,
        help='File extensions to copy (default: .png .tex .csv .txt)'
    )
    parser.add_argument(
        '--no-flatten',
        action='store_true',
        help='Keep subdirectory structure (default: flatten to root)'
    )
    
    args = parser.parse_args()
    
    # Determine source directory
    if args.source_dir:
        source_dir = Path(args.source_dir)
    else:
        script_dir = Path(__file__).resolve().parent
        source_dir = script_dir / "Plots"
    
    # For backward compatibility, also check data_analysis/Plots/ if files exist there
    data_analysis_plots = script_dir / "data_analysis" / "Plots"
    if data_analysis_plots.exists():
        print_warning(f"Found files in data_analysis/Plots/ - these should be moved to Plots/ root")
        # Note: We don't auto-copy from here to avoid confusion, but warn the user
    
    # Also check tables/ directory for SI tables
    tables_dir = script_dir / "tables"
    copy_tables = tables_dir.exists()
    
    paper_dir = Path(args.paper_dir)
    
    # Handle force flag
    if args.no_force:
        force = False
    else:
        force = args.force
    
    # Print configuration
    print_info(f"Source directory: {source_dir}")
    print_info(f"Paper directory: {paper_dir}")
    print_info(f"Mode: {'DRY RUN' if args.dry_run else 'REAL RUN'}")
    print_info(f"Force overwrite: {force}")
    
    # Verify directories
    if not source_dir.exists():
        print_error(f"Source directory not found: {source_dir}")
        return 1
    
    if not paper_dir.exists():
        print_error(f"Paper directory not found: {paper_dir}")
        return 1
    
    # Parse extensions
    if args.extensions:
        extensions = [ext if ext.startswith('.') else f'.{ext}' for ext in args.extensions]
    else:
        extensions = ['.png', '.tex', '.csv', '.txt']
    
    print_info(f"Copying files with extensions: {', '.join(extensions)}")
    
    # Copy files from Plots/
    flatten = not args.no_flatten  # Default is True (flatten)
    copied = copy_files(
        source_dir=source_dir,
        target_dir=paper_dir,
        dry_run=args.dry_run,
        force=force,
        extensions=extensions,
        flatten=flatten
    )
    
    # Copy SI tables from tables/ to si/tables/
    if copy_tables:
        print_info(f"Copying SI tables from {tables_dir} to {paper_dir}/si/tables/")
        si_target_dir = paper_dir / "si" / "tables"
        tables_copied = copy_files(
            source_dir=tables_dir,
            target_dir=si_target_dir,
            dry_run=args.dry_run,
            force=force,
            extensions=extensions,
            flatten=True  # SI tables go directly into si/tables/
        )
        copied += tables_copied
    
    if args.dry_run:
        print_info(f"\nDry run complete. Would copy {copied} files.")
    else:
        print_success(f"\nCopied {copied} files to {paper_dir}")
    
    return 0


if __name__ == '__main__':
    exit(main())
