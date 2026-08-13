import pandas as pd
import numpy as np
import pycountry
import bw2data as bd
from pathlib import Path

# TODO add a few minor comments and move to a better place. Low prio though,
# looks already quite nice!

OUT_DIR = Path(__file__).resolve().parent


bd.projects.set_current("pLCA_ei_310_trucks_v2")
db = bd.Database("ecoinvent-3.10-cutoff")

loc_to_iso3 = {}
for act in db:
    if act["name"] == "market for electricity, medium voltage":
        loc = act["location"]
        loc_prefix = loc.split("-")[0]
        assert len(loc_prefix) == 2
        if loc_prefix == "XK":
            mapped = "KSV"
        else:
            py_country = pycountry.countries.get(alpha_2=loc_prefix)
            assert py_country
            mapped = py_country.alpha_3
        loc_to_iso3[loc] = mapped 


bins = pd.read_csv(OUT_DIR / "hvac_bins.csv")
bins["t_low_C"]  = bins["t_low_C"].replace({"-inf": -np.inf, "inf": np.inf}).astype(float)
bins["t_high_C"] = bins["t_high_C"].replace({"-inf": -np.inf, "inf": np.inf}).astype(float)
bins = bins.sort_values("t_low_C").reset_index(drop=True)


# loc_to_iso3: dict mapping ecoinvent location -> ISO3 (e.g. "US-NEWE" -> "USA")
loc_map = (
    pd.Series(loc_to_iso3, name="iso3")
      .rename_axis("ei_loc")
      .reset_index()
)


for average_type in ["tas", "tasmin", "tasmax"]:
    hvac_req = pd.read_excel(OUT_DIR / "cru-x0.5_climatology_tasmax,tas,tasmin_climatology_monthly_1991-2020_mean_historical_cru_ts4.09_mean.xlsx", sheet_name=average_type)
    month_map = {
        "1991-01": 1, "1991-02": 2, "1991-03": 3, "1991-04": 4,
        "1991-05": 5, "1991-06": 6, "1991-07": 7, "1991-08": 8,
        "1991-09": 9, "1991-10": 10, "1991-11": 11, "1991-12": 12,
    }

    hvac_req = hvac_req.rename(columns=month_map)

    hvac_long = hvac_req.melt(
        id_vars=["code", "name"],
        value_vars=list(range(1, 13)),
        var_name="month",
        value_name="tas"
    )

    hvac_long = hvac_long.dropna(subset=["tas"])
        
    # hvac_long has: code (ISO3), name, month, tas
    # rename for clarity: World Bank ISO3 code -> iso3
    hvac_long2 = hvac_long.rename(columns={"code": "iso3"})

    # Expand climate data from ISO3 countries to each ecoinvent location that maps to that ISO3
    mapped = loc_map.merge(hvac_long2, on="iso3", how="left")

    # If some ecoinvent locations don't find climate data, fail loudly
    missing = mapped[mapped["tas"].isna()]["ei_loc"].unique()
    if len(missing) > 0:
        raise ValueError(f"Missing climate data for ecoinvent locations (after ISO3 join): {sorted(missing)[:20]} ...")

    # --- helper: map temperature to bin row ---
    def bin_lookup(t: float) -> pd.Series:
        r = bins[(bins["t_low_C"] <= t) & (t < bins["t_high_C"])]
        if r.empty:
            raise ValueError(f"No HVAC bin found for temperature {t}")
        return r.iloc[0][["heating_bev_kw", "heating_diesel_incremental_kw", "cooling_kw"]]

    mapped[["heating_bev_kw", "heating_diesel_incremental_kw", "cooling_kw"]] = (
        mapped["tas"].apply(bin_lookup).apply(pd.Series)
    )

    # --- averages over months (per ecoinvent location) ---
    ei_location = (
        mapped.groupby(["ei_loc", "iso3", "name"], as_index=False)[
            ["heating_bev_kw", "heating_diesel_incremental_kw", "cooling_kw"]
        ]
        .mean()
    )

    ei_location = ei_location.rename(columns={"ei_loc": "code"})

    ei_location.to_csv(OUT_DIR / f"hvac_ei_location_annual_mean_kw_{average_type}.csv", index=False)

    print(f"Wrote hvac_ei_location_monthly.csv and hvac_ei_location_annual_mean_kw_{average_type}.csv")
    print(ei_location.head())
