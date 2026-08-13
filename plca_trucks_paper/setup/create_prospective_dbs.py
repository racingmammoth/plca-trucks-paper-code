"""
Generate prospective databases with premise.

Creates scenario-specific background databases for prospective LCA.
"""

from typing import Any, Dict, List

import bw2data as bd
from premise import NewDatabase

from setup.keys import PREMISE_KEY


def create_scenario_dbs(
    project_name: str,
    ei_version: str,
    ecoinvent_db_name: str,
    biosphere_db_name: str,
    scenarios: List[Dict[str, Any]],
) -> None:
    """
    Create prospective scenario databases using premise.
    
    Args:
        project_name: Brightway project name
        ei_version: ecoinvent version (e.g., "3.12")
        ecoinvent_db_name: Base ecoinvent database name (e.g., "ecoinvent-3.12-cutoff")
        biosphere_db_name: Biosphere database name (e.g., "ecoinvent-3.12-biosphere")
        scenarios: List of scenario dicts with keys: model, pathway, year
    """
    print(f"Creating {len(scenarios)} scenario databases...")
    bd.projects.set_current(project_name)

    created_count = 0
    skipped_count = 0
    
    for scenario in scenarios:
        model = scenario["model"]
        pathway = scenario["pathway"]
        year = scenario["year"]
        db_suffix = f"{pathway}-{year}"
        scenario_db_name = f"{ecoinvent_db_name}-{db_suffix}"
        
        # Skip if database already exists
        if scenario_db_name in bd.databases:
            print(f"  Skipping {model} {pathway} {year} (database already exists)")
            skipped_count += 1
            continue
        
        print(f"  Creating: {model} {pathway} {year}")

        try:
            ndb = NewDatabase(
                scenarios=[scenario],
                source_db=ecoinvent_db_name,
                source_version=ei_version,
                key=PREMISE_KEY,
                biosphere_name=biosphere_db_name,
            )

            # Update electricity sector (most important for our case)
            ndb.update("electricity")

            # Disable report generation (avoids pyxl issues)
            ndb.generate_scenario_report = lambda *args, **kwargs: None
            ndb.generate_change_report = lambda *args, **kwargs: None
            
            # Write the new scenario database into the current BW project
            ndb.write_db_to_brightway(name=scenario_db_name)
            created_count += 1
            
        except Exception:
            print(f"  ERROR creating scenario {scenario}")
            raise

    # Print summary
    print(f"Created {created_count} scenario databases, skipped {skipped_count} existing.")
    scenario_dbs = [db for db in bd.databases if "remind" in db.lower() or "ssp" in db.lower()]
    print(f"Total scenario databases: {len(scenario_dbs)}")


if __name__ == "__main__":
    # Example - not typically called directly
    from datetime import datetime
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    scenarios = [
        {"model": "remind", "pathway": "SSP2-NPi", "year": 2025},
    ]
    create_scenario_dbs(
        "pLCA_ei_312_trucks_paper",
        "3.12",
        "ecoinvent-3.12-cutoff",
        "ecoinvent-3.12-biosphere",
        scenarios,
    )
