"""
PLCA Truck Study - Main Runner

Run LCA studies for truck comparisons with different configurations.

Usage:
    # Run base year (for Figure 3 and SI table)
    python run.py base-year [--clean] [--skip-setup] [--create-prospective]

    # Run sensitivity analyses
    python run.py sensitivity [--clean] [--skip-setup]

    # Run prospective scenarios
    python run.py prospective [--clean] [--skip-setup] [--create-prospective]

    # Run all configurations
    python run.py all [--clean] [--skip-setup] [--create-prospective]

Examples:
    # Clean everything and run base year from scratch
    python run.py base-year --clean

    # Run sensitivity with existing databases (faster)
    python run.py sensitivity --skip-setup

    # Run prospective with existing DBs (fails if DBs missing)
    python run.py prospective

    # Run prospective and create missing DBs
    python run.py prospective --create-prospective

    # Full clean run of everything
    python run.py all --clean

Notes:
    - --clean: Deletes and recreates the entire Brightway project and ALL databases
    - --skip-setup: Skips project/databases setup, uses existing ones
    - --create-prospective: Create missing prospective databases (required for prospective runs)
    - Output is saved to study_results/<config>/<timestamp>/
    
    Database handling:
    - Prospective background DBs: Checked before use; created only with --create-prospective or --clean
    - Foreground DBs: Always deleted and recreated during hydration (avoids inconsistencies)
    - Background DBs (ecoinvent): Only imported once, reused
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple
import yaml
import warnings

# Silence warnings BEFORE importing bw2data/bw2calc
# scikits / pkg_resources deprecation warning
warnings.filterwarnings(
    "ignore",
    category=UserWarning,
    module="scikits"
)

# Silence bw2calc's scikit-umfpack warning
warnings.filterwarnings(
    "ignore",
    message=r"scikit-umfpack found but couldn't be imported.*",
    category=UserWarning,
)

import bw2data as bd

from setup.setup_project import create_brightway_project
from setup.hydrate import hydrate_library_db, hydrate_wear_db
from plca.pipelines.run_study import run_plca

# Import premise only when needed (prospective runs)
PROSPECTIVE_IMPORTED = False


# =============================================================================
# CONSTANTS
# =============================================================================

PROJECT_NAME = "pLCA_ei_312_trucks_paper"
EI_VERSION = "3.12"
SYSTEM_MODEL = "cutoff"
ECOINVENT_BASE_NAME = f"ecoinvent-{EI_VERSION}-{SYSTEM_MODEL}"
BIOSPHERE_NAME = f"ecoinvent-{EI_VERSION}-biosphere"

BASE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = BASE_DIR / "config"
STUDY_RESULTS_DIR = BASE_DIR / "study_results"


# =============================================================================
# RUN CONFIGURATIONS
# =============================================================================

RUN_CONFIGS: Dict[str, Dict[str, Any]] = {
    "base-year": {
        "description": "Base year 2022 - for subsection 3.1, 3.2 and SI subsection S3, S4",
        "study_config": "study_baseyear.yml",
        "output_subdir": "base_year",
        "needs_prospective": False,
    },
    "sensitivity": {
        "description": "Sensitivity analyses - for subsection 3.4",
        "study_configs": [
            "study_sens_a.yml",
            "study_sens_bh.yml", 
            "study_sens_bl.yml",
            "study_sens_ch.yml",
            "study_sens_cl.yml",
        ],
        "output_subdir": "sensitivity",
        "needs_prospective": False,
    },
    "prospective": {
        "description": "Prospective SSP2-NPi scenarios - for subsection 3.3",
        "study_configs": [
            "study_prospective_cc_all_scenarios.yml",
            "study_prospective_cc_pm_humantox_combo.yml",
        ],
        "output_subdir": "prospective", 
        "needs_prospective": True,
    },
}


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def load_years_from_study_config(config_path: Path) -> List[int]:
    """Load the years list from a study config YAML file."""
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)
    return config.get("years", [])


def expand_years_for_prospective(years: List[int]) -> List[int]:
    """
    Expand a list of years to include all years with +5 and +10 to be able to 
    use the necessary prospective dbs.
    Example: [2025, 2030, 2050] -> [2025, 2030, 2035, 2040, 2050, 2055, 2060]
    """
    if not years:
        return []
    return sorted([year + offset for year in years for offset in [0, 5, 10]])


def generate_db_names_from_years(years: List[int], is_prospective: bool = False) -> Dict[int, Dict[str, Any]]:
    """
    Generate db list from years.
    For prospective: SSP2-NPi dbs for each year.
    For non-prospective: single-year db.
    """
    if is_prospective:
        return {
            year: (
                {
                    # Where our background data lives:
                    "bg_db_name": f"{ECOINVENT_BASE_NAME}-SSP2-NPi-{year}",
                    # Where our existing subcomponents live:
                    "component_db_name": f"fg-{ECOINVENT_BASE_NAME}-SSP2-NPi-{year}",
                    # Where to store the resulting product activity
                    "product_db_name": f"{ECOINVENT_BASE_NAME}-SSP2-NPi-{year}::model_final"
                }
            )
            for year in years
        }
    else:
        # Non-prospective: single year, base DBs
        assert len(years) == 1, f"Non-prospective config must have exactly one year, got: {years}"
        return {
                years[0]: (
                    {
                        # Where our background data lives:
                        "bg_db_name": ECOINVENT_BASE_NAME,
                        # Where our existing subcomponents live:
                        "component_db_name": f"fg-{ECOINVENT_BASE_NAME}",
                        # Where to store the resulting product activity
                        "product_db_name": f"{ECOINVENT_BASE_NAME}::model_final"
                    }
                )
            }


def get_db_names(config: Dict[str, Any]) -> Dict[int, Dict[str, Any]]:
    """
    Get names of necessary dbs for a config by loading years from study config file(s).
    For prospective configs: loads years from all study configs, merges them,
    expands to include all years in range, and generates scenarios.
    For non-prospective: loads years from study config and asserts single year.
    """
    is_prospective = config.get("needs_prospective", False)
    
    # Collect all years from all study config files
    all_years: List[int] = []
    if "study_configs" in config:
        for sc_name in config["study_configs"]:
            years = load_years_from_study_config(CONFIG_DIR / sc_name)
            all_years.extend(years)
    elif "study_config" in config:
        years = load_years_from_study_config(CONFIG_DIR / config["study_config"])
        all_years.extend(years)
    
    # Remove duplicates
    all_years = sorted(list(set(all_years)))
    
    # Expand years for prospective
    if is_prospective:
        expanded_years = expand_years_for_prospective(all_years)
    else:
        expanded_years = all_years
    
    return generate_db_names_from_years(expanded_years, is_prospective)


# =============================================================================
# HELPER FUNCTIONS FOR INFRASTRUCTURE
# =============================================================================

def clean_project() -> None:
    """Delete and recreate the Brightway project."""
    print("Cleaning project...")
    if PROJECT_NAME in bd.projects:
        bd.projects.delete_project(name=PROJECT_NAME, delete_dir=True)
    bd.projects.set_current(PROJECT_NAME)
    print("Project cleaned.")


def setup_infrastructure(config: Dict[str, Any], db_names: Dict[int, Dict[str, Any]], clean: bool = False, create_prospective: bool = False) -> None:
    """Set up Brightway project, databases, and hydration for a run config."""
    global PROSPECTIVE_IMPORTED
    
    if clean:
        clean_project()
        create_prospective = True  # If cleaning, we need to recreate prospective DBs
    
    # Ensure project exists
    if PROJECT_NAME not in bd.projects:
        print(f"Creating project '{PROJECT_NAME}'...")
        create_brightway_project(PROJECT_NAME, ECOINVENT_BASE_NAME, EI_VERSION, SYSTEM_MODEL)
    else:
        bd.projects.set_current(PROJECT_NAME)
    
    # Create prospective databases if needed
    if config.get("needs_prospective", False):
        # Collect all required BACKGROUND DB names from scenarios
        # Note: Foreground DBs (fg-*) are created during hydration, not checked here
        required_dbs = set()
        for s in db_names.values():
            required_dbs.add(s["bg_db_name"])
        
        existing_dbs = set(bd.databases)
        missing_dbs = required_dbs - existing_dbs
        
        if missing_dbs:
            if create_prospective:
                print("Creating missing prospective databases...")
                # Lazy import to avoid premise dependency for non-prospective runs
                if not PROSPECTIVE_IMPORTED:
                    from setup.create_prospective_dbs import create_scenario_dbs
                    PROSPECTIVE_IMPORTED = True
                scenario_specs = [
                    {"model": "remind", "pathway": "SSP2-NPi", "year": expanded_year}
                    for expanded_year in db_names.keys()
                ]
                create_scenario_dbs(
                    PROJECT_NAME, EI_VERSION, ECOINVENT_BASE_NAME, BIOSPHERE_NAME, scenario_specs
                )
            else:
                print(f"\n{'='*60}")
                print("MISSING PROSPECTIVE BACKGROUND DATABASES")
                print(f"{'='*60}")
                print(f"Required background DBs: {sorted(required_dbs)}")
                print(f"Existing: {sorted(existing_dbs & required_dbs)}")
                print(f"Missing:  {sorted(missing_dbs)}")
                print("\nNote: Foreground DBs (fg-*) will be created during hydration.")
                print("Use --create-prospective to create the missing background databases (takes several minutes).")
                sys.exit(1)
        else:
            print("All required prospective background databases already exist, skipping creation.")
    
    # Hydrate foreground databases for ALL scenarios
    print("Hydrating foreground databases...")
    for scenario in db_names.values():
        bg_name = scenario["bg_db_name"]
        fg_name = scenario["component_db_name"]
        
        # Main foreground DB for this scenario
        hydrate_library_db(
            project=PROJECT_NAME,
            target_db=fg_name,
            yaml_folders=[BASE_DIR / "data", BASE_DIR / "data" / "subcomponents"],
            biosphere_db=BIOSPHERE_NAME,
            background_db=bg_name,
        )
    
    # Wear/acts FG DB (only needs to be done once, uses base background)
    hydrate_wear_db(
        project=PROJECT_NAME,
        target_db="fg-wear-ecoinvent-3.12-cutoff",
        biosphere_db=BIOSPHERE_NAME,
        background_db=ECOINVENT_BASE_NAME,
    )
    
    print("Infrastructure setup complete.")


def run_single_config(config: Dict[str, Any], skip_setup: bool = False, create_prospective: bool = False) -> List[Path]:
    """Run a single configuration and return list of output directories."""
    print(f"\n{'='*70}")
    print(f"Running: {config['description']}")
    print(f"{'='*70}")
    
    # Generate db names from study config file(s)
    db_names = get_db_names(config)
    
    if not skip_setup:
        setup_infrastructure(config, db_names, create_prospective=create_prospective)
    
    output_dirs = []
    
    # Base output directory (run_plca will add its own timestamp)
    base_out_dir = STUDY_RESULTS_DIR / config["output_subdir"]
    
    if "study_configs" in config:
        # Multiple study configs
        for sc_name in config["study_configs"]:
            print(f"  Running {sc_name}...")
            study_config_path = CONFIG_DIR / sc_name
            run_plca(
                PROJECT_NAME,
                CONFIG_DIR,
                base_out_dir,
                db_names,
                study_config_path,
            )
            # run_plca creates its own timestamped subdirectory
            # List the directories that were created
            created_dirs = sorted(base_out_dir.glob("*"))
            if created_dirs:
                output_dirs.append(created_dirs[-1])  # Take the most recent
                print(f"  Saved to: {created_dirs[-1]}")
    else:
        # Single study config
        print(f"  Running {config['study_config']}...")
        study_config_path = CONFIG_DIR / config["study_config"]
        run_plca(
            PROJECT_NAME,
            CONFIG_DIR,
            base_out_dir,
            db_names,
            study_config_path,
        )
        # run_plca creates its own timestamped subdirectory
        created_dirs = sorted(base_out_dir.glob("*"))
        if created_dirs:
            output_dirs.append(created_dirs[-1])
            print(f"  Saved to: {created_dirs[-1]}")
    
    return output_dirs


# =============================================================================
# MAIN
# =============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run PLCA truck study with different configurations"
    )
    parser.add_argument(
        "config",
        choices=list(RUN_CONFIGS.keys()) + ["all"],
        help="Run configuration: base-year, sensitivity, prospective, or all"
    )
    parser.add_argument(
        "-c", "--clean",
        action="store_true",
        help="Delete and recreate Brightway project and databases before running"
    )
    parser.add_argument(
        "-s", "--skip-setup",
        action="store_true", 
        help="Skip project/databases setup (use existing ones)"
    )
    parser.add_argument(
        "-n", "--dry-run",
        action="store_true",
        help="Show what would be run without actually executing"
    )
    parser.add_argument(
        "-p", "--create-prospective",
        action="store_true",
        help="Create missing prospective databases (required for prospective runs, takes several minutes)"
    )
    
    args = parser.parse_args()
    
    # Validate arguments
    if args.clean and args.skip_setup:
        parser.error("--clean and --skip-setup are mutually exclusive")
    
    # Determine which configs to run
    if args.config == "all":
        configs_to_run = list(RUN_CONFIGS.values())
    else:
        configs_to_run = [RUN_CONFIGS[args.config]]
    
    # Dry run mode
    if args.dry_run:
        print("DRY RUN - The following would be executed:\n")
        for config in configs_to_run:
            # Generate scenarios to determine years
            scenarios = get_db_names(config)
            years = sorted(set(s["year"] for s in scenarios))
            print(f"  - {config['description']}")
            if "study_configs" in config:
                for sc in config["study_configs"]:
                    print(f"    * {sc}")
            else:
                print(f"    * {config['study_config']}")
            print(f"    Years: {years}")
            print(f"    Output: study_results/{config['output_subdir']}/<timestamp>/")
            if args.clean:
                print(f"    Setup: Clean project + create ALL databases (including prospective)")
            elif args.skip_setup:
                print(f"    Setup: Use existing databases (no creation)")
            elif args.create_prospective and config.get("needs_prospective", False):
                print(f"    Setup: Create missing prospective databases if needed")
            else:
                print(f"    Setup: Use existing databases, fail if prospective DBs missing")
            print()
        return
    
    # Execute runs
    all_output_dirs = []
    for config in configs_to_run:
        try:
            output_dirs = run_single_config(
                config, 
                skip_setup=args.skip_setup, 
                create_prospective=args.create_prospective
            )
            all_output_dirs.extend(output_dirs)
        except Exception as e:
            print(f"ERROR running {config.get('description', 'unknown')}: {e}")
            sys.exit(1)
    
    # Summary
    print(f"\n{'='*70}")
    print("SUMMARY")
    print(f"{'='*70}")
    print(f"Completed {len(all_output_dirs)} run(s)")
    print("\nOutput directories:")
    for out_dir in all_output_dirs:
        print(f"  - {out_dir}")
    
    print("\nDone!")


if __name__ == "__main__":
    main()
