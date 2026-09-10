# Prospective Life Cycle Assessment of Electric Heavy-Duty Trucks

This repository contains the code and data to reproduce all results from the manuscript *"Future Environmental Impacts of Electric Heavy-Duty Trucks"* by Nicolodi, Laurent, and Rich.

**Status:** Manuscript under review at *Journal of Cleaner Production* (2026).

## 📁 Project Structure

```
.
├── plca_trucks_paper/           # Main code and data directory
│   ├── config/                  # Configuration files for scenarios
│   ├── data/                    # Input data (REMIND scenarios)
│   ├── data_analysis/           # Analysis scripts (*.py)
│   ├── plca/                    # PLCA framework code
│   ├── plots/                   # Generated figures (gitignored)
│   ├── setup/                   # Project setup and data processing scripts
│   ├── study_results/           # Output of run.py runs
│   └── run.py                   # Main workflow entry point
└── README.md                    # This file
```

**Note on generated files:** `study_results/` directory contain generated output and is excluded from version control via `.gitignore`.

## 🛠️ Requirements

- **Python:** 3.8+
- **Core packages:** `brightway2`, `premise`, `pandas`, `numpy`, `matplotlib`, `seaborn`
- **Data:** ecoinvent v3.12 (commercial license required), REMIND SSP2-NPi scenario data

## 🚀 How to Reproduce Results

### Prerequisites

Before running any code, you must obtain and place the following files in their respective locations:

1. **ecoinvent v3.12 license** (commercial): Create `plca_trucks_paper/setup/keys.py` with:
   ```python
   EI_USERNAME = "your_ecoinvent_username"
   EI_PASSWORD = "your_ecoinvent_password"
   ```

2. **PREMISE key** for REMIND scenarios: Add to the same `keys.py`:
   ```python
   PREMISE_KEY = "your_premise_api_key"
   ```
   *Note: PREMISE_KEY can be obtained from the [premise developers](https://github.com/polca/premise).*

3. **Geographical data**: Download `all.geojson` from [https://geography.ecoinvent.org](https://geography.ecoinvent.org) (free tier) and place it in `plca_trucks_paper/plca/pipelines/`

### Quick Start
1. Clone this repository
2. Install dependencies: `pip install brightway2 premise pandas numpy matplotlib seaborn pyyaml`
3. Navigate to code directory: `cd plca_trucks_paper`
4. Run the main workflow: `python run.py --help` to see available options

### Detailed Workflow
1. **Setup:** Run `python setup/setup_project.py` to initialize the Brightway project and import ecoinvent
2. **LCA computations:** Run `run.py` with specific configurations
2. **Scenario data:** For prospective analyses, run with `--create-prospective` flag to generate REMIND SSP2-NPi scenario databases
3. **Analysis:** Run individual scripts from `data_analysis/`
4. **Output:** Results will be saved in `study_results/` (`run.py`) and `plots/` (data analysis scripts)

## 📊 Key Scripts

- `run.py` - Main workflow entry point (run `python run.py --help` for options)
- Additional analysis scripts in `data_analysis/` and `plca/pipelines/`

## 📜 Data Sources

- **Life Cycle Inventory (LCI):** ecoinvent v3.12 (cutoff system model); used, augmented and adjusted by `data/` as described in the main manuscript
  - *Note: Requires commercial license from [ecoinvent.org](https://ecoinvent.org)*
- **Prospective Scenarios:** REMIND SSP2-NPi pathway (2025-2050)
  - Accessed via [premise](https://premise.readthedocs.io) library
- **Truck specifications:** 40-tonne diesel and battery-electric variants (360kWh, 850kWh battery capacities)
- **Geographical data:** Global administrative boundaries from [geography.ecoinvent.org](https://geography.ecoinvent.org)

## 🔐 Required Local Files (Not in Git)

The following files are **required for reproduction** but excluded from version control:

- `plca_trucks_paper/setup/keys.py` - API credentials for ecoinvent and premise
- `plca_trucks_paper/plca/pipelines/all.geojson` - Geographical boundary data (~172MB)

**Template for `keys.py`:**
```python
"""
API keys for external data access.
NEVER commit this file to version control.
"""

# ecoinvent credentials (required for LCI data)
EI_USERNAME = "your_institutional_username"
EI_PASSWORD = "your_institutional_password"

# premise key (required for REMIND SSP scenarios)
PREMISE_KEY = "your_premise_api_key"
```

**Note:** The `all.geojson` file can be downloaded for free from [https://geography.ecoinvent.org](https://geography.ecoinvent.org).

## 📄 License

MIT License.

**Note:** This license applies only to the code in this repository. The following data requires separate licensing:
- ecoinvent v3.12: Commercial license required from [ecoinvent.org](https://ecoinvent.org)
- REMIND SSP scenarios: Accessed via premise with valid API key

## 📞 Citation

If you use this code, please cite:

> Nicolodi, R., Laurent, A., Rich, J. (2026). Future Environmental Impacts of Electric Heavy-Duty Trucks. *Environmental Science & Technology*. (manuscript in preparation)
