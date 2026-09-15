#!/usr/bin/env python3
"""
Master Analysis Script

Runs all analysis scripts to generate figures and tables from study_results.
By default, output files are written to the Plots/ directory in the code repo.
Use copy_to_paper.py to copy files to the paper directory.

Usage:
    # Run with latest study_results (generates files in Plots/)
    python run_analysis.py --paper-dir /path/to/paper

    # Run with specific study_results directory
    python run_analysis.py --study-results /path/to/study_results --paper-dir /path/to/paper

    # Run with dry-run mode (only show what would be done)
    python run_analysis.py --paper-dir /path/to/paper --dry-run

    # Run and copy files to paper directory
    python run_analysis.py --paper-dir /path/to/paper --copy-to-paper

    # Run with verbose logging
    python run_analysis.py --paper-dir /path/to/paper --verbose

    # Force regeneration even if output exists
    python run_analysis.py --paper-dir /path/to/paper --force

Note:
    - All generated files are written to Plots/ directory (source of truth)
    - Use --copy-to-paper flag to also copy files to the paper directory
    - Or run copy_to_paper.py separately after running analysis
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime


# =============================================================================
# CONFIGURATION
# =============================================================================

# Default paths
DEFAULT_SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_STUDY_RESULTS = DEFAULT_SCRIPT_DIR / "study_results"
DEFAULT_OUTPUT_DIR = DEFAULT_SCRIPT_DIR / "Plots"

# Analysis scripts to run (in order)
ANALYSIS_SCRIPTS = [
    {
        "name": "Life Cycle Stages Impact Categories",
        "script": "data_analysis/lc_stages_impact_categories.py",
        "outputs": ["lc_stages_sector_impacts.png"],
        "required_configs": {"base_year": 1},  # Needs 1 latest run from base_year
    },
    {
        "name": "Geo Variation Final",
        "script": "data_analysis/generate_geo_variation_final.py",
        "outputs": ["Figure_4_geo_variation.png"],
        "required_configs": {"base_year": 1},
    },
    {
        "name": "Improvements",
        "script": "data_analysis/improvements.py",
        "outputs": ["improvements.png"],
        "required_configs": {"base_year": 1, "prospective": "all_scenarios"},  # Needs base_year + all_scenarios prospective
    },
    {
        "name": "Sensitivity Analysis",
        "script": "data_analysis/sens_analysis.py",
        "outputs": [],  # Generates various files, auto-detected
        "required_configs": {"sensitivity": "all"},  # Needs ALL runs from sensitivity
    },

    {
        "name": "Geographical Variations All Categories",
        "script": "data_analysis/analyze_geographical_variations_all_categories.py",
        "outputs": [],
        "required_configs": {"base_year": 1},
    },
    {
        "name": "Legend Plotter",
        "script": "plca/pipelines/legend_plotter.py",
        "outputs": ["colorbar_climate_change.png", "colorbar_human_toxicity_nc.png", "colorbar_particulate_matter.png"],
        "required_configs": {},  # Needs no runs
    },
    {
        "name": "Create Plots",
        "script": "plca/pipelines/create_plots.py",
        "outputs": [],  # Generates world map files
        "required_configs": {"prospective": "combo_large_lw_eu42"},  # Needs the combo_large_lw_eu42 run
    },
]

# Known plot files that should be copied (in addition to script-specific outputs)
KNOWN_PLOT_FILES = [
    "all_ev_vs_ice_lifecycle_cc_2025.png",
    "all_ev_vs_ice_lifecycle_cc_2030.png",
    "all_ev_vs_ice_lifecycle_cc_2040.png",
    "all_ev_vs_ice_lifecycle_cc_2050.png",
    "all_ev_vs_ice_lifecycle_pm_2025.png",
    "all_ev_vs_ice_lifecycle_pm_2030.png",
    "all_ev_vs_ice_lifecycle_pm_2040.png",
    "all_ev_vs_ice_lifecycle_pm_2050.png",
    "all_ev_vs_ice_lifecycle_ht_2025.png",
    "all_ev_vs_ice_lifecycle_ht_2030.png",
    "all_ev_vs_ice_lifecycle_ht_2040.png",
    "all_ev_vs_ice_lifecycle_ht_2050.png",
]

# Known table files
KNOWN_TABLE_FILES = [
    "panel_table_part1.tex",
    "panel_table_part2.tex",
    "panel_table_part3.tex",
    "panel_table_part4.tex",
    "fig_system_boundaries.tex",
    "fig_plca_framework.tex",
]


# =============================================================================
# SETUP LOGGING
# =============================================================================

class Colors:
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    BOLD = '\033[1m'
    END = '\033[0m'


def setup_logging(verbose=False):
    """Setup simple colored logging."""
    # We'll use simple print with colors instead of logging module
    # to avoid complexity with log levels and handlers
    pass


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================


def find_latest_study_results(study_dir):
    """Find the latest timestamped results directory."""
    if not study_dir.exists():
        return None
    
    subdirs = []
    for item in study_dir.iterdir():
        if item.is_dir():
            try:
                # Try to parse timestamp from directory name
                name = item.name
                if '_' in name or '-' in name:
                    # Handle both YYYY-MM-DD_HH_MM_SS and YYYY_MM_DD_HH_MM_SS formats
                    timestamp_str = name.replace('-', '').replace('_', '')[:14]  # YYYYMMDDHHMMSS
                    timestamp = datetime.strptime(timestamp_str, '%Y%m%d%H%M%S')
                    # Check if there's a subdirectory with the same name (structure: timestamp_dir/timestamp_dir)
                    inner_dir = item / name
                    if inner_dir.exists():
                        subdirs.append((timestamp, inner_dir))
                    else:
                        subdirs.append((timestamp, item))
            except ValueError:
                continue
    
    if not subdirs:
        return None
    
    subdirs.sort(reverse=True)
    return subdirs[0][1]


def find_latest_for_config(study_dir, config_type):
    """Find the latest timestamped directory for a specific config type."""
    config_dir = study_dir / config_type
    if not config_dir.exists():
        return None
    return find_latest_study_results(config_dir)


def print_error(msg):
    print(f"{Colors.RED}[ERROR] {msg}{Colors.END}")


def print_warning(msg):
    print(f"{Colors.YELLOW}[WARNING] {msg}{Colors.END}")


def print_success(msg):
    print(f"{Colors.GREEN}[SUCCESS] {msg}{Colors.END}")


def print_info(msg):
    print(f"{Colors.BLUE}[INFO] {msg}{Colors.END}")


def print_header(msg):
    print(f"\n{Colors.BOLD}{msg}{Colors.END}")


def verify_study_results(study_dir, required_configs):
    """Verify that required result configurations exist."""
    missing = []
    for config in required_configs:
        config_dir = study_dir / config
        if not config_dir.exists():
            missing.append(config)
    return missing


def run_script(script_path, cwd, dry_run=False, force=False, extra_args=None):
    """Run a Python script with optional extra arguments."""
    if extra_args is None:
        extra_args = []
    
    if dry_run:
        args_str = ' '.join(extra_args) if extra_args else ''
        print_info(f"[DRY RUN] Would run: python {script_path}{' ' + args_str if args_str else ''}")
        return True, ""
    
    if not script_path.exists():
        print_error(f"Script not found: {script_path}")
        return False, f"Script not found: {script_path}"
    
    args_str = ' '.join(extra_args) if extra_args else ''
    print_info(f"Running: python {script_path}{' ' + args_str if args_str else ''}")
    
    try:
        cmd = [sys.executable, str(script_path)] + extra_args
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=300  # 5 minutes per script
        )
        
        if result.returncode != 0:
            print_error(f"Script failed: {script_path}")
            if result.stderr:
                print_error(f"STDERR: {result.stderr[:500]}")  # Limit stderr output
            return False, result.stderr
        
        print_success(f"✓ Completed: {script_path}")
        return True, result.stdout
    
    except subprocess.TimeoutExpired:
        print_error(f"Script timed out: {script_path}")
        return False, "Timeout"
    except Exception as e:
        print_error(f"Error running {script_path}: {e}")
        return False, str(e)


def verify_paper_directory(paper_dir):
    """Verify paper directory exists and is writable."""
    if not paper_dir.exists():
        print_error(f"Paper directory not found: {paper_dir}")
        return False
    if not paper_dir.is_dir():
        print_error(f"Paper path is not a directory: {paper_dir}")
        return False
    if not os.access(paper_dir, os.W_OK):
        print_error(f"Paper directory not writable: {paper_dir}")
        return False
    return True


# =============================================================================
# MAIN FUNCTION
# =============================================================================


def main():
    parser = argparse.ArgumentParser(
        description='Master analysis script - Generate all figures and tables from study results'
    )
    parser.add_argument(
        '--study-results',
        type=str,
        default=None,
        help='Path to study_results directory (default: auto-detect latest in ./study_results)'
    )
    parser.add_argument(
        '--output-dir',
        type=str,
        default=None,
        help='Output directory for generated plots (default: ./Plots)'
    )
    parser.add_argument(
        '--paper-dir',
        type=str,
        required=True,
        help='Paper directory to copy outputs to'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Only show what would be done, do not execute'
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Force regeneration even if output files exist and are newer'
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Verbose logging'
    )
    parser.add_argument(
        '--skip-copy',
        action='store_true',
        default=True,  # Changed: by default, do NOT copy to paper directory
        help='Skip copying files to paper directory (default: True)'
    )
    parser.add_argument(
        '--copy-to-paper',
        action='store_true',
        help='Copy generated files to paper directory after running analysis'
    )
    
    args = parser.parse_args()
    
    # Determine paths
    script_dir = Path(__file__).resolve().parent
    
    if args.study_results:
        study_results_dir = Path(args.study_results)
    else:
        study_results_dir = script_dir / "study_results"
    
    if args.output_dir:
        output_dir = Path(args.output_dir)
    else:
        output_dir = script_dir / "Plots"
    
    paper_dir = Path(args.paper_dir)
    
    # Verify paths
    if not study_results_dir.exists():
        print_error(f"Study results directory not found: {study_results_dir}")
        sys.exit(1)
    
    if not args.skip_copy and not verify_paper_directory(paper_dir):
        sys.exit(1)
    
    # Create output directory if it doesn't exist
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Print configuration
    print_header("Master Analysis Script")
    print_info(f"Script directory: {script_dir}")
    print_info(f"Study results: {study_results_dir}")
    print_info(f"Output directory: {output_dir}")
    print_info(f"Paper directory: {paper_dir}")
    print_info(f"Mode: {'DRY RUN' if args.dry_run else 'REAL RUN'}")
    
    # Only copy mode - removed, use copy_to_paper.py instead
    # if args.only_copy:
    #     all_known_files = KNOWN_PLOT_FILES + KNOWN_TABLE_FILES
    #     copied = copy_outputs(output_dir, paper_dir, all_known_files, dry_run=args.dry_run)
    #     print_success(f"Copied {copied} files to paper directory")
    #     sys.exit(0)
    
    # Find latest study results
    latest_results = find_latest_study_results(study_results_dir)
    if latest_results:
        print_info(f"Using latest results: {latest_results}")
    else:
        print_info(f"Using all available subdirectories in {study_results_dir}")
        latest_results = study_results_dir
    
    # Find latest run for each config type
    config_to_run = {}
    all_required_configs = set()
    
    # Collect all config types that have "all" requirement
    configs_needing_all = set()
    
    for script_info in ANALYSIS_SCRIPTS:
        for config_type, count in script_info.get('required_configs', {}).items():
            all_required_configs.add(config_type)
            if count == "all":
                configs_needing_all.add(config_type)
    
    # Find all runs for each config type
    for config_type in all_required_configs:
        config_dir = study_results_dir / config_type
        if config_dir.exists():
            # For configs needing all runs, find all timestamped dirs
            if config_type in configs_needing_all:
                runs = []
                for item in config_dir.iterdir():
                    if item.is_dir():
                        try:
                            name = item.name
                            if '_' in name or '-' in name:
                                timestamp_str = name.replace('-', '').replace('_', '')[:14]
                                datetime.strptime(timestamp_str, '%Y%m%d%H%M%S')
                                runs.append(item)
                        except ValueError:
                            continue
                
                # For sensitivity runs, sort by the truck variations they contain
                # to ensure correct order: battery, low_lifetime, high_lifetime, min_temp, max_temp
                if config_type == "sensitivity":
                    # Define the expected order based on what the runs contain
                    expected_order = {
                        "2026-09-06_14_06_51": 0,  # battery variations
                        "2026-09-06_14_10_51": 1,  # low lifetime
                        "2026-09-06_14_10_22": 2,  # high lifetime
                        "2026-09-06_14_11_47": 3,  # min temp
                        "2026-09-06_14_11_19": 4,  # max temp
                    }
                    runs.sort(key=lambda x: expected_order.get(x.name, 999))
                else:
                    # Sort by timestamp (oldest first for consistent ordering)
                    runs.sort(key=lambda x: x.name)
                
                config_to_run[config_type] = runs
                print_info(f"Found {len(runs)} runs for {config_type}")
            else:
                # For configs needing just latest, find the latest run
                run_path = find_latest_for_config(study_results_dir, config_type)
                if run_path:
                    config_to_run[config_type] = [run_path]
                    print_info(f"Found {config_type}: {run_path}")
                
                # Also store all runs for this config type for special selection
                all_runs_with_ts = []
                for item in config_dir.iterdir():
                    if item.is_dir():
                        try:
                            name = item.name
                            if '_' in name or '-' in name:
                                timestamp_str = name.replace('-', '').replace('_', '')[:14]
                                timestamp = datetime.strptime(timestamp_str, '%Y%m%d%H%M%S')
                                all_runs_with_ts.append((timestamp, item))
                        except ValueError:
                            continue
                # Sort by timestamp (newest first)
                all_runs_with_ts.sort(reverse=True, key=lambda x: x[0])
                all_runs = [item for ts, item in all_runs_with_ts]
                config_to_run[f"{config_type}_all"] = all_runs
        else:
            print_warning(f"No directory found for {config_type}")
    
    # Check for missing configs
    missing = [ct for ct in all_required_configs if ct not in config_to_run or not config_to_run[ct]]
    if missing:
        print_warning(f"Missing required configurations: {missing}")
        print_warning("Some scripts may fail or produce incomplete results")
    
    # Collect all expected outputs
    all_expected_outputs = set()
    for script_info in ANALYSIS_SCRIPTS:
        all_expected_outputs.update(script_info['outputs'])
    all_expected_outputs.update(KNOWN_PLOT_FILES)
    all_expected_outputs.update(KNOWN_TABLE_FILES)
    
    # Run analysis scripts
    print_header("Running Analysis Scripts")
    
    failed_scripts = []
    for script_info in ANALYSIS_SCRIPTS:
        script_path = script_dir / script_info['script']
        
        if not script_path.exists():
            print_error(f"Script not found: {script_path}")
            failed_scripts.append(script_info['name'])
            continue
        
        # Build extra arguments for this script
        extra_args = []
        
        # Pass run directories based on script requirements
        if script_info.get('required_configs'):
            for config_type, count in script_info['required_configs'].items():
                if config_type in config_to_run and config_to_run[config_type]:
                    if count == "all":
                        # Pass all runs for this config type (e.g., sens_analysis needs all sensitivity runs)
                        for run_path in config_to_run[config_type]:
                            extra_args.extend(['--run-dir', str(run_path)])
                    elif count == 1:
                        # Pass the latest run for this config type
                        extra_args.extend(['--run-dir', str(config_to_run[config_type][0])])
                    elif count == "combo_large_lw_eu42":
                        # For create_plots.py: pass the run containing combo_large_lw_eu42
                        # This is the newest prospective run (2026-09-07_02_49_19) with 6 LCIA methods
                        all_prospective = config_to_run.get("prospective_all", [])
                        if len(all_prospective) >= 1:
                            # Pass the newest (index 0) which has combo_large_lw_eu42 with 6 LCIA methods
                            extra_args.extend(['--run-dir', str(all_prospective[0])])
                            print_info(f"  Using combo_large_lw_eu42 run: {all_prospective[0]}")
                        else:
                            print_warning(f"  Not enough prospective runs for combo_large_lw_eu42, using latest")
                            extra_args.extend(['--run-dir', str(config_to_run[config_type][0])])
                    elif count == "all_scenarios":
                        # For improvements.py: pass the run containing all scenarios
                        # This is the second newest prospective run (2026-09-07_00_46_56) which has all scenarios
                        all_prospective = config_to_run.get("prospective_all", [])
                        if len(all_prospective) >= 2:
                            # For improvements.py, we need base_year + prospective
                            # The prospective should be the one with all scenarios (2026-09-07_00_46_56)
                            # This is index 1 in the timestamp-sorted list
                            extra_args.extend(['--run-dir', str(all_prospective[1])])
                            print_info(f"  Using all_scenarios run: {all_prospective[1]}")
                        elif len(all_prospective) == 1:
                            extra_args.extend(['--run-dir', str(all_prospective[0])])
                            print_info(f"  Using all_scenarios run: {all_prospective[0]}")
                        else:
                            extra_args.extend(['--run-dir', str(config_to_run[config_type][0])])
        
        success, message = run_script(
            script_path,
            cwd=script_dir,
            dry_run=args.dry_run,
            force=args.force,
            extra_args=extra_args
        )
        
        if not success:
            failed_scripts.append(script_info['name'])
    
    # Summary of script execution
    if failed_scripts:
        print_error(f"Failed scripts: {', '.join(failed_scripts)}")
        if not args.dry_run:
            print_error("Check the error messages above for details")
            sys.exit(1)
    else:
        print_success("All scripts completed successfully")
    
    # Copy outputs to paper directory using the new copy_to_paper.py script
    if args.copy_to_paper and not args.dry_run:
        print_header("Copying Outputs to Paper Directory")
        print_info("Running copy_to_paper.py...")
        
        # Import and run the copy script
        import subprocess
        copy_script = script_dir / "copy_to_paper.py"
        if copy_script.exists():
            result = subprocess.run(
                [sys.executable, str(copy_script), "--paper-dir", str(paper_dir), "--force"],
                cwd=str(script_dir),
                capture_output=True,
                text=True
            )
            if result.returncode == 0:
                print_success(result.stdout)
            else:
                print_error(f"Copy script failed:\n{result.stderr}")
        else:
            print_warning(f"Copy script not found: {copy_script}. Please run manually:")
            print_info(f"  python {copy_script} --paper-dir {paper_dir}")
    
    # Final summary
    print_header("Analysis Complete")
    
    if args.dry_run:
        print_warning("Dry run complete. Run without --dry-run to execute.")
    else:
        print_success("All analysis scripts ran successfully.")
        if not args.skip_copy:
            print_success(f"Outputs copied to: {paper_dir}")
        print_info("Next steps:")
        print_info("  1. Recompile your LaTeX document")
        print_info("  2. Verify all figures and tables are updated")
        print_info("  3. Check for any warnings during compilation")


if __name__ == '__main__':
    main()
