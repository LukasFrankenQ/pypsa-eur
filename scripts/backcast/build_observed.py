# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Build the observed series the backcast is scored against, one file per week.

Not a workflow rule; run by hand by the organisers:

    pixi run python scripts/backcast/build_observed.py \
        --price day_ahead_price_DE-LU_2025_energy-charts.json \
        --redispatch redispatch_measures_2025_netztransparenz.csv \
        --weeks 2025-01-06 2025-06-23 --outdir data/backcast/observed

Inputs
------
price
    Day-ahead price of the DE-LU bidding zone from the Energy-Charts API
    (``/price?bzn=DE-LU``; data: Bundesnetzagentur | SMARD.de, CC BY 4.0).
    Hourly until 30 Sep 2025, quarter-hourly from 1 Oct 2025; averaged to hours.
redispatch
    Redispatch measures of the four German TSOs from netztransparenz.de
    (CSV export, UTC or local time). Rows with primary energy ``Erneuerbar``
    and direction ``Wirkleistungseinspeisung reduzieren`` are renewable
    curtailment ordered by a TSO. Each measure's energy is spread evenly from
    its start to its end.

Output per week: ``<outdir>/<monday>.csv`` with columns ``time_utc``,
``price_eur_mwh`` and ``curtailment_mw``, 168 rows (169/167 in weeks with a
clock change).
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.backcast.common import week_window

UTC_OFFSET = {"CET": 1, "CEST": 2, "UTC": 0}


def hourly_price(fn: str) -> pd.Series:
    d = json.load(open(fn))
    s = pd.Series(d["price"], index=pd.to_datetime(d["unix_seconds"], unit="s"))
    return s.groupby(s.index.floor("h")).mean()


def hourly_curtailment(fn: str) -> pd.Series:
    df = pd.read_csv(fn, sep=";", decimal=",", encoding="utf-8-sig")
    df = df[
        (df.PRIMAERENERGIEART == "Erneuerbar")
        & df.RICHTUNG.str.contains("reduzieren")
    ]

    def to_utc(date, time, zone):
        t = pd.to_datetime(date + " " + time, format="%d.%m.%Y %H:%M")
        return t - pd.to_timedelta(zone.map(UTC_OFFSET), unit="h")

    start = to_utc(df.BEGINN_DATUM, df.BEGINN_UHRZEIT, df.ZEITZONE_VON)
    end = to_utc(df.ENDE_DATUM, df.ENDE_UHRZEIT, df.ZEITZONE_BIS)
    quarters = ((end - start) / pd.Timedelta("15min")).round().clip(lower=1).astype(int)
    energy = df.GESAMTE_ARBEIT_MWH.astype(float) / quarters

    parts = []
    for s, q, e in zip(start, quarters, energy):
        parts.append(pd.Series(e, index=pd.date_range(s, periods=q, freq="15min")))
    mwh = pd.concat(parts)
    return mwh.groupby(mwh.index.floor("h")).sum()  # MWh per hour = MW


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--price", required=True)
    p.add_argument("--redispatch", required=True)
    p.add_argument("--weeks", nargs="+", required=True)
    p.add_argument("--outdir", required=True)
    p.add_argument("--timezone", default="Europe/Berlin")
    args = p.parse_args()

    price = hourly_price(args.price)
    curt = hourly_curtailment(args.redispatch)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    for week in args.weeks:
        _, start, end = week_window(week, 0, args.timezone)
        idx = pd.date_range(start, end, freq="h", inclusive="left", name="time_utc")
        out = pd.DataFrame(
            {
                "price_eur_mwh": price.reindex(idx),
                "curtailment_mw": curt.reindex(idx).fillna(0.0),
            }
        )
        if out.price_eur_mwh.isna().any():
            raise ValueError(f"Price data does not cover the week of {week}.")
        out.round(3).to_csv(outdir / f"{week}.csv")
        print(
            f"{week}: mean price {out.price_eur_mwh.mean():.1f} EUR/MWh, "
            f"curtailment {out.curtailment_mw.sum() / 1e3:.0f} GWh -> {outdir / (week + '.csv')}"
        )
