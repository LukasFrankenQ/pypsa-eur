# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Scale the existing fleet to the capacity targets in ``backcast: capacity_targets``.

The composed network carries the fleet PyPSA-Eur builds from its plant and
statistics data. For a backcast it should match what was installed in 2025.
Targets are given in GW per country and technology group (see
``scripts/backcast/common.py`` for the groups). Every unit of a group in a
country is scaled by the same factor, so the model's spatial distribution is
kept. Groups without a target are left as built.

Outputs the adjusted network and a table comparing the fleet before and after
with the reference statistics.
"""

import logging

import pandas as pd
import pypsa

from scripts._helpers import configure_logging, set_scenario_config
from scripts.backcast.common import CARRIER_TO_GROUP, fleet_by_country_and_group

logger = logging.getLogger(__name__)


def scale_fleet(n: pypsa.Network, targets: dict) -> None:
    """Scale p_nom of generators and storage units to the targets (GW), in place."""
    before = fleet_by_country_and_group(n)
    for country, groups in (targets or {}).items():
        for group, target in (groups or {}).items():
            current = before.get((country, group), 0.0)
            if current <= 0:
                if target > 0:
                    logger.warning(
                        f"{country} {group}: target {target} GW but nothing installed "
                        "in the model to scale. Left unchanged."
                    )
                continue
            factor = target / current
            for c in ("Generator", "StorageUnit"):
                df = n.static(c)
                sel = (df.carrier.map(CARRIER_TO_GROUP) == group) & (
                    df.bus.map(n.buses.country) == country
                )
                df.loc[sel, "p_nom"] *= factor
                # limits of a fixed unit; kept consistent with its capacity
                df.loc[sel, "p_nom_min"] = df.loc[sel, "p_nom"]
                df.loc[sel, "p_nom_max"] = df.loc[sel, "p_nom"]
            logger.info(
                f"{country} {group}: {current:.2f} GW -> {target:.2f} GW (x{factor:.3f})"
            )


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake("adjust_fleet")
    configure_logging(snakemake)
    set_scenario_config(snakemake)

    n = pypsa.Network(snakemake.input.network)
    targets = snakemake.params.capacity_targets or {}

    before = fleet_by_country_and_group(n)
    scale_fleet(n, targets)
    after = fleet_by_country_and_group(n)

    table = pd.DataFrame({"model_before_gw": before, "model_after_gw": after})
    reference = pd.read_csv(snakemake.input.reference, index_col=["country", "group"])
    table = table.join(reference[["gw_mid_2025"]], how="outer").rename(
        columns={"gw_mid_2025": "reference_gw"}
    )
    table["target_gw"] = pd.Series(
        {(c, g): v for c, gs in targets.items() for g, v in (gs or {}).items()},
        dtype=float,
    )
    table = table[["model_before_gw", "reference_gw", "target_gw", "model_after_gw"]]
    table = table.fillna({"model_before_gw": 0.0, "model_after_gw": 0.0}).round(3)
    table.to_csv(snakemake.output.table)

    n.export_to_netcdf(snakemake.output.network)
