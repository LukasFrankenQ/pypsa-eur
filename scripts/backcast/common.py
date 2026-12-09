# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Shared helpers of the 2025 backcast rules (rules/backcast.smk).
"""

import pandas as pd

# Technology groups the fleet is compared and scaled in. The reference
# statistics do not split further than this.
GROUPS = {
    "solar": ["solar", "solar-hsat", "solar rooftop"],
    "onwind": ["onwind"],
    "offwind": ["offwind-ac", "offwind-dc", "offwind-float"],
    "nuclear": ["nuclear"],
    "lignite": ["lignite"],
    "coal": ["coal"],
    "gas": ["CCGT", "OCGT"],
    "oil": ["oil"],
    "biomass": ["biomass"],
    "hydro": ["ror", "hydro"],  # run-of-river and reservoirs
    "PHS": ["PHS"],
}
CARRIER_TO_GROUP = {c: g for g, cs in GROUPS.items() for c in cs}


def week_window(week: str, lead_in_days: int, timezone: str):
    """
    Return (start, score_start, end) of a week as timezone-naive UTC timestamps.

    `week` is the date of its Monday. The week runs from Monday 00:00 to the
    next Monday 00:00 local time; `start` lies `lead_in_days` before that.
    Network snapshots are timezone-naive UTC, hence the conversion.
    """
    monday = pd.Timestamp(week, tz=timezone)
    if monday.dayofweek != 0:
        raise ValueError(f"{week} is not a Monday.")
    to_utc = lambda t: t.tz_convert("UTC").tz_localize(None)
    score_start = to_utc(monday)
    end = to_utc(monday + pd.Timedelta(days=7))
    start = to_utc(monday - pd.Timedelta(days=lead_in_days))
    return start, score_start, end


def fleet_by_country_and_group(n) -> pd.Series:
    """Installed capacity in GW per (country, group) of generators and storage units."""
    parts = []
    for c in ("Generator", "StorageUnit"):
        df = n.static(c)
        group = df.carrier.map(CARRIER_TO_GROUP)
        country = df.bus.map(n.buses.country)
        keep = group.notna()
        parts.append(df.p_nom[keep].groupby([country[keep], group[keep]]).sum())
    fleet = pd.concat(parts).groupby(level=[0, 1]).sum() / 1e3
    fleet.index.names = ["country", "group"]
    return fleet
