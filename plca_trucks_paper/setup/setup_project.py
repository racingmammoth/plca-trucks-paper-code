"""
Create a Brightway project and import ecoinvent via bw2io.

Notes:
  - This uses the "ecoinvent unofficial API" through ecoinvent_interface.
  - Prefer storing credentials in environment variables rather than hardcoding.
"""

from pathlib import Path
from typing import Optional

import bw2data as bd
import bw2io

from setup.keys import EI_PASSWORD, EI_USERNAME


def create_brightway_project(
    project_name: str,
    db_name: str,
    ei_version: str,
    system_model: str,
    delete_existing: bool = True,
) -> None:
    """
    Create a Brightway project and import ecoinvent.
    
    Args:
        project_name: Name of the Brightway project
        db_name: Name for the ecoinvent database (e.g., "ecoinvent-3.12-cutoff")
        ei_version: ecoinvent version (e.g., "3.12")
        system_model: System model (e.g., "cutoff")
        delete_existing: If True, delete project if it already exists
    """
    print(f"Creating project '{project_name}'...")
    
    if delete_existing and project_name in bd.projects:
        print(f"Deleting existing project '{project_name}'...")
        bd.projects.delete_project(name=project_name, delete_dir=True)
    
    bd.projects.set_current(project_name)

    # Import only if not already present
    if db_name in bd.databases:
        print(f"Database already present: {db_name}")
        return

    username = EI_USERNAME
    password = EI_PASSWORD

    print(f"Importing ecoinvent {ei_version} ({system_model}) as '{db_name}'...")

    # Import the ecoinvent release. This will download/decrypt and build BW database.
    bw2io.import_ecoinvent_release(
        version=ei_version,
        system_model=system_model,
        username=username,
        password=password,
    )

    print("Done.")
    print("Databases in project:", list(bd.databases))


if __name__ == "__main__":
    # Example usage - not typically called directly
    create_brightway_project("pLCA_ei_312_trucks_paper", "ecoinvent-3.12-cutoff", "3.12", "cutoff")
