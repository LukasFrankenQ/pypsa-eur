# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Fetch installed capacities per country and technology group for 2025.

Not a workflow rule; run by hand by the organisers:

    pixi run python scripts/backcast/build_fleet_reference.py \
        --countries DE DK NL BE LU FR CH AT CZ PL \
        --out data/backcast/fleet_2025_reference.csv

Source: Energy-Charts API of Fraunhofer ISE (``/installed_power``, yearly),
which collects national statistics. Values are year-end capacities in GW.
``gw_mid_2025`` is the mean of end-2024 and end-2025, a fair figure for the
whole year when capacity grows steadily.

Solar is taken as module (DC) capacity where the source gives it, because the
model's solar capacity is module capacity too.
"""

import argparse
import json
import time
import urllib.error
import urllib.request

import pandas as pd

API = "https://api.energy-charts.info/installed_power?country={}&time_step=yearly&installation_decommission=false"

# source name -> group of scripts/backcast/common.py
MAPPING = {
    "Solar DC": "solar",
    "Solar AC": "solar_ac",
    "Solar": "solar_ac",
    "Wind onshore": "onwind",
    "Wind offshore": "offwind",
    "Nuclear": "nuclear",
    "Fossil brown coal / lignite": "lignite",
    "Fossil hard coal": "coal",
    "Fossil gas": "gas",
    "Fossil oil": "oil",
    "Biomass": "biomass",
    "Hydro": "hydro",
    "Hydro Run-of-River": "hydro",
    "Hydro water reservoir": "hydro",
    "Hydro pumped storage": "PHS",
}


def fetch(country: str) -> pd.DataFrame:
    req = urllib.request.Request(API.format(country.lower()), headers={"User-Agent": "pypsa-eur-workflow"})
    for attempt in range(6):
        try:
            d = json.load(urllib.request.urlopen(req, timeout=60))
            break
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 5:
                raise
            time.sleep(20 * (attempt + 1))  # the API limits requests per minute
    years = [str(y) for y in d["time"]]
    rows = {}
    for p in d["production_types"]:
        group = MAPPING.get(p["name"])
        if group is None:
            continue
        s = pd.Series(p["data"], index=years, dtype=float).fillna(0.0)
        rows[group] = rows.get(group, 0.0) + s
    df = pd.DataFrame(rows).T
    if "solar" not in df.index or df.loc["solar"].get("2025", 0) == 0:
        df.loc["solar"] = df.loc["solar_ac"]  # no module capacity given
    df = df.drop(index="solar_ac", errors="ignore")
    out = pd.DataFrame(
        {"gw_end_2024": df.get("2024"), "gw_end_2025": df.get("2025")}
    ).fillna(0.0)
    out["gw_mid_2025"] = out.mean(axis=1)
    out.insert(0, "country", country)
    return out.rename_axis("group").reset_index()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--countries", nargs="+", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args()

    tables = []
    for c in args.countries:
        tables.append(fetch(c))
        time.sleep(3)
    table = pd.concat(tables)
    table = table[["country", "group", "gw_end_2024", "gw_end_2025", "gw_mid_2025"]]
    table.round(3).to_csv(args.out, index=False)
    print(table.pivot(index="group", columns="country", values="gw_mid_2025").round(1).to_string())
