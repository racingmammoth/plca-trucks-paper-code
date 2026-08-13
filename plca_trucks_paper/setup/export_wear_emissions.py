import yaml
from typing import List, Dict, Optional
from pathlib import Path

import bw2data as bd

bd.projects.set_current("pLCA_ei_312_trucks_paper")
biosphere_db = bd.Database("ecoinvent-3.12-biosphere")

# TODO comment!
# TODO is this file needed??? Wjat does if do again??

# PM size distributions for each wear type
PM_DISTRIBUTIONS = {
    "tyre": {
        "PMlarge": 0.40,
        "PM10": 0.18,
        "PM2.5": 0.42,
        "air_fraction": 0.03,  # TODO not sure if correct. Maybe 0.03 should be used?? max 3% airborne -> we choose 3%!
    },
    "brake": {
        "PMlarge": 0.02,
        "PM10": 0.49,
        "PM2.5": 0.39,
        "air_fraction": 1.0,  # TODO not sure if correct or 50% should be used...
    },
    "road": {
        "PMlarge": 0.50,
        "PM10": 0.23,
        "PM2.5": 0.27,
        "air_fraction": 1.00,  # 100% airborne
    }
}

# Define the mapping for elements to ecoinvent biosphere flows
ELEMENT_TO_BIOSPHERE = {
    "Ag": "Silver",
    "Al": "Aluminium III",
    "As": "Arsenic ion",
    "Ba": "Barium II",
    "Br": "Bromine",
    "Ca": "Calcium II",
    "Cd": "Cadmium II",
    "Cl": "Chlorine",
    "Cl-": "Chloride",
    "Co": "Cobalt II",
    "Cr": "Chromium III",
    "Cu": "Copper ion",
    "Fe": "Iron ion",
    "K": "Potassium I",
    "Li": "Lithium I",
    "Mg2+": "Magnesium",
    "Mn": "Manganese II",
    "Mo": "Molybdenum VI",
    "Na+": "Sodium I",
    "NH4+": "Ammonia",
    "Ni": "Nickel II",
    "NO3-": "Nitrate",
    "Pb": "Lead II",
    "Rb": "Rubidium",
    "S": "Sulfur dioxide",
    "Sb": "Antimony ion",
    "Se": "Selenium IV",
    "Si": "Silicon",
    "SO4--": "Sulfate",
    "Sn": "Tin",
    "Sr": "Strontium II",
    "Ti": "Titanium ion",
    "V": "Vanadium V",
    "Zn": "Zinc II",
    "P": "Phosphorus",
    "SO4--": "Sulfate",
}


# PM size classes mapping
PM_SIZE_CLASSES = {
    "PMlarge": "Particulate Matter, > 10 um",
    "PM10": "Particulate Matter, > 2.5 um and < 10um",
    "PM2.5": "Particulate Matter, < 2.5 um"
}


def get_biosphere_uuid(name: str, compartments: list[str]) -> str:
    """Fetch the UUID for a biosphere flow."""
    key = ""
    num_matches = 0
    for flow in biosphere_db:
        if flow["name"] == name and flow.get("categories") == compartments:
            key = flow.key[1]
            num_matches += 1
    assert num_matches == 1, ValueError(f"Not exactly one match found for biosphere flow: {name}")
    return key


def generate_exchange(name: str, amount: float, compartments: list[str]) -> Dict:
    """Generate a biosphere exchange dictionary with real UUID."""
    uuid = get_biosphere_uuid(name, compartments)
    return {
        "type": "biosphere",
        "input_db": "bio",
        "input_code": uuid,
        "amount": amount,
        "input_name": name,
        "input_unit": "kilogram",
    }

def calculate_pm_amounts(mean: float, distributions: Dict[str, float]) -> Dict[str, float]:
    """Calculate the amount of an element in each PM size class."""
    pm_amounts = {}
    for size_class, fraction in distributions.items():
        if size_class.startswith("PM"):
            pm_amounts[PM_SIZE_CLASSES[size_class]] = mean * fraction
    return pm_amounts


def generate_yaml(wear_type: str, elements: List[List], output_file: str) -> None:
    """Generate YAML file for a given wear type."""
    yaml_content = {
        "code": f"treatment_of_{wear_type}_wear_emissions_v1",
        "name": f"treatment of {wear_type} wear emissions, lorry",
        "unit": "kilogram",
        "location": "RER",
        "reference_product": f"treatment of {wear_type} wear emissions, lorry",
        "comment": "",
        "exchanges": []
    }

    total_mass = 0
    distributions = PM_DISTRIBUTIONS[wear_type]

    for element in elements:
        abbr, *rest = element
        mean = rest[0] if rest else None

        if mean is None:
            continue

        biosphere_name = ELEMENT_TO_BIOSPHERE[abbr]

        # Air emissions
        if biosphere_name not in ["Chloride", "Rubidium", "Tin", "Lithium I"]: # No air emissions for these in Biosphere, skip for now!
            air_amount = mean * distributions["air_fraction"] / 1e6
            air_exchange = generate_exchange(biosphere_name, air_amount, ("air",))
            yaml_content["exchanges"].append(air_exchange)
            total_mass += air_amount

        # Water/soil emissions for tyre wear
        if wear_type == "tyre":
            if biosphere_name not in ["Ammonia", "Sulfur dioxide"]: # No water/soil emissions for these in Biosphere, skip for now!
                non_air_fraction = 1 - distributions["air_fraction"]
                water_amount = mean * non_air_fraction * 0.5 / 1e6
                soil_amount = mean * non_air_fraction * 0.5 / 1e6

                water_exchange = generate_exchange(biosphere_name, water_amount, ("water", "ground-"))
                soil_exchange = generate_exchange(biosphere_name, soil_amount, ("soil",))

                yaml_content["exchanges"].extend([water_exchange, soil_exchange])
                total_mass += water_amount + soil_amount

    # handle PM
    pm_amounts = calculate_pm_amounts(distributions["air_fraction"], distributions)

    for class_name, amount in pm_amounts.items():
        exchange = generate_exchange(
            class_name,
            amount,
            ("air",)
        )
        yaml_content["exchanges"].append(exchange)
        total_mass += amount

    
    print(f"Total mass for {wear_type} wear: {total_mass:.6f} kg/kg")

    with open(output_file, 'w') as file:
        yaml.dump(yaml_content, file, sort_keys=False)

# Taken from EEA 2024 report!
ELEMENTS_TYRE = [
#    ["OC", 360000],
#    ["EC", 153000],
    ["Al", 324],
    ["As", 3.8],
    ["Ba", 125.0],
    ["Br", 20.0],
    ["Ca", 892],
    ["Cd", 4.7],
    ["Cl", 520],
    ["Cl-", 600],
    ["Co", 12.8],
    ["Cr", 23.8],
    ["Cu", 174],
    ["Fe", 1712],
    ["K", 280],
    ["Li", 1.3],
    ["Mg2+", 166],
    ["Mn", 51],
    ["Mo", 2.8],
    ["Na+", 645],
    ["NH4+", 190],
    ["Ni", 29.9],
    ["NO3-", 1500],
    ["Pb", 176],
    ["S", 1100],
    ["Sb", 2.0],
    ["Se", 20.0],
    ["Si", 1800],
    ["SO4--", 2500],
    ["Sr", 14.4],
    ["Ti", 378],
    ["V", 1.0],
    ["Zn", 7434]
]

ELEMENTS_BRAKE = [
#    ["OC", 107000],
#    ["EC", 26100],
    ["Al", 2050],
    ["As", 67.5],
    ["Ba", 38520],
    ["Br", 40.0],
    ["Ca", 7700],
    ["Cd", 22.4],
    ["Cl", 1500],
    ["Cl-", 1500],
    ["Co", 6.4],
    ["Cr", 2311],
    ["Cu", 51112],
    ["Fe", 209667],
    ["K", 523.5],
    ["Li", 55.6],
    ["Mg2+", 44570],
    ["Mn", 2460],
    ["Mo", 10000],
    ["Na+", 7740],
    ["NH4+", 30.0],
    ["Ni", 327],
    ["NO3-", 1600],
    ["Pb", 6072],
    ["Rb", 50.0],
    ["S", 12800],
    ["Sb", 10000],
    ["Se", 20.0],
    ["Si", 67900],
    ["SO4--", 33400],
    ["Sn", 7000],
    ["Sr", 520],
    ["Ti", 3600],
    ["V", 660],
    ["Zn", 8676]
]

ELEMENTS_ROAD = [
]

data_path = Path(__file__).resolve().parent.parent / "data"

# Generate YAML files for tyre, brake, and road wear
generate_yaml("tyre", ELEMENTS_TYRE, data_path / "tyre_wear_emissions.yaml")
generate_yaml("brake", ELEMENTS_BRAKE, data_path / "brake_wear_emissions.yaml")
generate_yaml("road", ELEMENTS_ROAD, data_path / "road_wear_emissions.yaml")

print("YAML files have been generated: tyre_wear_emissions.yaml, brake_wear_emissions.yaml, road_wear_emissions.yaml")
