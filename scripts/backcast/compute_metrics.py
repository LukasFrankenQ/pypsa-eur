# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Score one solved week against observed day-ahead prices and curtailment.

Modelled quantities
-------------------
Price
    Marginal price of the price zone in the ``market`` run, per hour.
Curtailment
    Wind and solar energy that is available but not used in the scored country
    in the ``grid`` run, minus the same quantity in the ``market`` run, per
    hour and not below zero. The subtraction removes surplus the market itself
    sheds, so what is left is what the grid caused. This is the counterpart of
    the reductions transmission system operators order.

Scores
------
Price
    Mean absolute error per hour, in EUR/MWh.
Curtailment
    Mean absolute error of daily energy, in GWh per day. Daily because the
    observed hourly values come from spreading each measure evenly over its
    duration.

Lead-in days are not scored. Without an observed file only the predictions are
written and the scores are empty.
"""

import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pypsa

from scripts._helpers import configure_logging, set_scenario_config
from scripts.backcast.common import week_window

logger = logging.getLogger(__name__)


def zone_price(n: pypsa.Network, countries: list[str]) -> pd.Series:
    """Load-weighted price of the zone's buses (they are equal in the market run)."""
    buses = n.buses.index[n.buses.country.isin(countries) & (n.buses.carrier == "AC")]
    prices = n.buses_t.marginal_price[buses]
    spread = (prices.max(axis=1) - prices.min(axis=1)).max()
    if spread > 0.5:
        logger.warning(f"Prices inside the zone differ by up to {spread:.2f} EUR/MWh.")
    load = n.loads_t.p_set.T.groupby(n.loads.bus).sum().T.reindex(columns=buses).fillna(0)
    return (prices * load).sum(axis=1) / load.sum(axis=1)


def curtailment(n: pypsa.Network, country: str, carriers: list[str]) -> pd.Series:
    """Available minus dispatched power of the given carriers in a country, in MW."""
    gens = n.generators.index[
        n.generators.carrier.isin(carriers)
        & (n.generators.bus.map(n.buses.country) == country)
    ]
    p_max_pu = n.get_switchable_as_dense("Generator", "p_max_pu")[gens]
    available = p_max_pu * n.generators.p_nom[gens]
    return (available - n.generators_t.p[gens]).clip(lower=0).sum(axis=1)


def load_shedding(n: pypsa.Network) -> float:
    gens = n.generators.index[n.generators.carrier == "load shedding"]
    return float(n.generators_t.p[gens].sum().sum())


def make_plot(df: pd.DataFrame, tz: str, metrics: dict, fn: str) -> None:
    root = next(
        p for p in [Path.cwd(), *Path.cwd().parents] if (p / "workshop/plotstyle").is_dir()
    )
    sys.path.insert(0, str(root / "workshop/plotstyle"))
    import studystyle as st

    st.use()
    model_color, obs_color = "#0072B2", "#222222"
    has_obs = "price_observed" in df
    t = df.index.tz_localize("UTC").tz_convert(tz).tz_localize(None)  # local time
    fig, axes = plt.subplots(2, 1, figsize=(7.2, 5.2), sharex=True)

    ax = axes[0]
    if has_obs:
        ax.plot(t, df.price_observed, color=obs_color, lw=1.2, label="Observed")
    ax.plot(t, df.price_model, color=model_color, lw=1.4, label="Model")
    ax.axhline(0, color="#222222", lw=0.5)
    title = "Day-ahead price, EUR/MWh"
    if has_obs:
        title += f"   (mean absolute error {metrics['price_mae']:.1f})"
    ax.set_title(title, loc="left")
    ax.legend(loc="upper right", ncols=2, frameon=False)

    ax = axes[1]
    if has_obs:
        ax.step(t, df.curtailment_observed / 1e3, where="post", color=obs_color, lw=1.2,
                label="Observed")
    ax.step(t, df.curtailment_model / 1e3, where="post", color=model_color, lw=1.4,
            label="Model")
    title = "Grid-caused curtailment of wind and solar, GW"
    if has_obs:
        title += (
            f"   (week: model {metrics['curtailment_model_gwh']:.0f} GWh, "
            f"observed {metrics['curtailment_observed_gwh']:.0f} GWh)"
        )
    ax.set_title(title, loc="left")
    ax.set_ylim(bottom=0)
    days = pd.date_range(t[0].normalize(), periods=7, freq="D")
    ax.set_xticks(days + pd.Timedelta(hours=12), [d.strftime("%a %d %b") for d in days])
    ax.set_xlim(t[0], t[-1] + pd.Timedelta(hours=1))
    fig.tight_layout()
    fig.savefig(fn, dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake("backcast_metrics", week="2025-01-06")
    configure_logging(snakemake)
    set_scenario_config(snakemake)

    params = snakemake.params
    week = snakemake.wildcards.week
    tz = params.timezone
    _, score_start, end = week_window(week, params.lead_in_days, tz)

    grid = pypsa.Network(snakemake.input.grid)
    market = pypsa.Network(snakemake.input.market)
    sns = grid.snapshots[(grid.snapshots >= score_start) & (grid.snapshots < end)]

    country, carriers = params.score_country, params.curtailment_carriers
    curt_grid = curtailment(grid, country, carriers)
    curt_market = curtailment(market, country, carriers)

    df = pd.DataFrame(
        {
            "price_model": zone_price(market, params.price_zone),
            "curtailment_model": (curt_grid - curt_market).clip(lower=0),
            "curtailment_grid_run": curt_grid,
            "curtailment_market_run": curt_market,
        }
    ).loc[sns]
    df.index.name = "time_utc"

    metrics = {
        "week": week,
        "price_model_mean": df.price_model.mean(),
        "curtailment_model_gwh": df.curtailment_model.sum() / 1e3,
        "curtailment_grid_run_gwh": df.curtailment_grid_run.sum() / 1e3,
        "curtailment_market_run_gwh": df.curtailment_market_run.sum() / 1e3,
        "negative_price_hours_model": int((df.price_model < 0).sum()),
        "load_shedding_grid_mwh": load_shedding(grid),
        "load_shedding_market_mwh": load_shedding(market),
    }

    if snakemake.input.observed:
        obs = pd.read_csv(snakemake.input.observed, index_col="time_utc", parse_dates=True)
        obs = obs.reindex(df.index)
        if obs.isna().any().any():
            raise ValueError(f"Observed data of week {week} does not cover every hour.")
        df["price_observed"] = obs.price_eur_mwh
        df["curtailment_observed"] = obs.curtailment_mw

        local_day = df.index.tz_localize("UTC").tz_convert(tz).date
        daily = df[["curtailment_model", "curtailment_observed"]].groupby(local_day).sum() / 1e3
        metrics.update(
            {
                "price_mae": (df.price_model - df.price_observed).abs().mean(),
                "price_bias": (df.price_model - df.price_observed).mean(),
                "price_correlation": df.price_model.corr(df.price_observed),
                "price_observed_mean": df.price_observed.mean(),
                "negative_price_hours_observed": int((df.price_observed < 0).sum()),
                "curtailment_daily_mae_gwh": (
                    daily.curtailment_model - daily.curtailment_observed
                ).abs().mean(),
                "curtailment_observed_gwh": df.curtailment_observed.sum() / 1e3,
                "curtailment_daily_correlation": (
                    daily.curtailment_model.corr(daily.curtailment_observed)
                    if daily.curtailment_model.std() > 0
                    else np.nan
                ),
            }
        )

    df.insert(0, "time_local", df.index.tz_localize("UTC").tz_convert(tz).strftime("%Y-%m-%d %H:%M"))
    df.round(3).to_csv(snakemake.output.predictions)
    pd.DataFrame([metrics]).round(3).to_csv(snakemake.output.metrics, index=False)
    make_plot(df, tz, metrics, snakemake.output.plot)
    logger.info(f"Scores of week {week}: {metrics}")
