<!--
SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>

SPDX-License-Identifier: CC-BY-4.0
-->

# Workshop baseline: backcast of Germany, 2025

This branch holds the baseline every group starts from: the power system of
2025 with Germany at 100 nodes and its nine land neighbours (DK, NL, BE, LU,
FR, CH, AT, CZ, PL) at 1 to 4 nodes each. Weather and demand are those of
2025, the fleet and the grid are fixed, nothing is built. The settings are in
[`config/config.backcast.yaml`](../config/config.backcast.yaml) (run name
`de-backcast-2025`); everything not set there keeps its value in
`config/config.default.yaml`.

Your task is to make the model reproduce two things that were observed in
Germany in 2025:

1. the **day-ahead price** of the German-Luxembourgish bidding zone, per hour;
2. the **curtailment of wind and solar ordered by transmission system
   operators** because of grid congestion.

You tune on two training weeks, 6 to 12 January and 23 to 29 June 2025. At the
end, you run your model on the test week, 15 to 21 September 2025, and hand in
its price and curtailment (see "Handing in"). The observed data of the test
week stays with the organisers, who score what you hand in.

The baseline is PyPSA-Eur with its default assumptions and scores poorly, on
purpose. Finding out why is the work.

## In your workspace

Everything is ready in `~/pypsa-eur`: the environment, the raw data the
workflow reads (2025 weather included), the clustered network, wind, solar
and hydro profiles of 2025, demand, power plants and the solved baseline of
both training weeks. Open one right away:

```python
import pypsa
n = pypsa.Network("results/de-backcast-2025/backcast/weeks/2025-01-06/solved_grid.nc")
```

A copy of the baseline scores and plots stays in
[`workshop/backcast-baseline/`](backcast-baseline/), so you can always compare
with where you started.

## How a week is solved and scored

Three rules in [`rules/backcast.smk`](../rules/backcast.smk) follow the
standard workflow:

| Rule | What it does | Output |
|---|---|---|
| `adjust_fleet` | scales the installed capacities to the 2025 fleet (`backcast: capacity_targets`) | `resources/de-backcast-2025/networks/backcast_2025.nc`, `fleet_comparison.csv` |
| `solve_week` | cuts one week plus two lead-in days out of the year, applies your `calibrate()` and solves the dispatch, once per variant | `results/de-backcast-2025/backcast/weeks/<monday>/solved_{grid,market}.nc` |
| `backcast_metrics` | compares both solves with the observed series | `predictions.csv`, `metrics.csv`, `comparison.png` in the same folder |

Each week is solved twice:

- **`market`**: Germany and Luxembourg are one price zone. All lines inside
  the zone are replaced by links without a limit, as the day-ahead market
  assumes. Lines to and between the neighbours keep their limits.
- **`grid`**: the same network with every line limit.

The two modelled quantities:

- **Price** = marginal price of the German zone in the `market` run.
- **Curtailment** = wind and solar energy in Germany that is available but not
  used in the `grid` run, minus the same in the `market` run, per hour and not
  below zero. The subtraction removes surplus the market sheds by itself, so
  what remains is caused by the grid.

The scores (in `metrics.csv`, lower is better):

| Score | Meaning |
|---|---|
| `price_mae` | mean absolute error of the hourly price, EUR/MWh |
| `curtailment_daily_mae_gwh` | mean absolute error of daily curtailed energy, GWh per day |

Curtailment is scored per day because the observed hourly values are made by
spreading each curtailment order evenly over its duration. The other columns
(bias, correlation, weekly totals, negative-price hours, load shedding) help
to see what is wrong. The lead-in days are not scored.

### Where the observed data comes from

`data/backcast/observed/<monday>.csv`, hourly, UTC:

- `price_eur_mwh`: day-ahead price DE-LU (Bundesnetzagentur | SMARD.de via
  Energy-Charts, CC BY 4.0).
- `curtailment_mw`: redispatch measures published by the four transmission
  system operators on netztransparenz.de, rows with renewable plants and
  direction "reduce feed-in". It covers what transmission operators ordered.
  Curtailment ordered by distribution grid operators for their own grids
  (about a third of all curtailment in 2025) is not in it, and the model has
  no distribution grid either.

These files are for scoring. Feeding them into the model, or tuning numbers
until they match them, fits the model to these two weeks and usually makes it
worse on the test week.

## Running the model

```bash
pixi run snakemake backcast_all -c4 --configfile config/config.backcast.yaml
```

Put the target first: `--configfile` takes several values and would swallow
it. Snakemake reruns only what your change affects. The result is
`results/de-backcast-2025/backcast/metrics_summary.csv` and one
`comparison.png` per week.

One round (both weeks, both variants, scoring) takes under 2 minutes on 4
CPUs and stays near 2 GB of memory, well below the 15 GB limit of a workspace.
A single solve takes about 25 seconds. The very first round in a new
workspace also composes the year once and takes about 2.5 minutes.

To solve another week of 2025, ask for it by its Monday:

```bash
pixi run snakemake results/de-backcast-2025/backcast/weeks/2025-03-10/predictions.csv -c4 \
  --configfile config/config.backcast.yaml
```

Without an observed file, the predictions are written and the scores stay
empty.

## Where to make your changes

**1. `workshop/calibration.py`, the fast way.** Its function
`calibrate(n, variant, config)` gets the network of one week right before it
is solved. Change `n` in place: costs, capacities, availabilities, line
limits, new components. Snakemake reruns the solves when the file changes.
Your test-week predictions are made with it too, so write changes that hold
for any week of 2025.

**2. The capacity targets** in `backcast: capacity_targets` of the config (or
your own config file listed after it). Reruns `adjust_fleet` and the solves.

**3. The workflow itself**, for changes that happen before the network is
composed: fuel prices in the cost data, how plants or renewables are placed,
line ratings, demand, the number of nodes. All raw data is in the workspace,
so the same command works; Snakemake rebuilds what the change touches.

| Change | Steps rerun | Time |
|---|---|---|
| Cost data (`costs:`), plant settings (`conventional:`) | 9 to 10 | about 3 minutes |
| Monthly fuel prices (`conventional: dynamic_fuel_price: true`) | 10 | about 3 minutes |
| Wind or solar settings (`renewable:`) | 13 | up to 15 minutes |
| Demand (`load:`), node count (`clustering:`), grid (`lines:`) | 28 to 31 | about 15 minutes |

For the longer ones use `-c2` instead of `-c4`, to stay within the memory of
a workspace. The monthly fuel prices come from the World Bank's commodity
price table (in `data/`); PyPSA-Eur converts them to euros of 2020 and
smooths them over 6 months (`conventional: fuel_price_rolling_window`), and
fetches the deflators once from the IMF, which needs internet.

Constraints of your own on the optimisation problem go into
`data/custom_extra_functionality.py`.

### A lead worth checking: wind availability

Compared with measured German output over 2025 (September left out), the
model's wind is off, and in windy hours by several GW (in the January week
about 9 GW more wind on average than really ran, in June about 5 GW):

- **Offshore is about 1.5 times too high:** capacity factor 0.48 in the model
  against 0.32 measured. Three things in the input add up: about half of the
  capacity sits at Baltic nodes although most farms are in the North Sea
  (PyPSA-Eur spreads the national total by near-shore potential, not by where
  the farms are); the turbine is a low-wind design (229 W/m²) that reaches
  full output too early; and the flat wake factor (0.8855) misses the large
  losses at moderate wind speeds in dense farm clusters.
- **Onshore is right on average (0.18) but too peaky:** one turbine type at
  the average wind speed of a weather cell gives about 78 % of capacity in
  hours when the real fleet delivered 55 to 60 %, and slightly too little at
  low wind.

Some of this can be corrected in `calibrate()`, where availability is
`n.generators_t.p_max_pu` and capacity is `n.generators.p_nom`: moving
offshore capacity between nodes, or mapping the model's hourly capacity factor
onto a curve fitted to measured output. That costs nothing beyond the normal
solve and touches no weather data. Fixing the cause in the workflow instead
(`renewable:` settings such as another turbine or `smooth: true`) rebuilds
the profiles from the 7 GB weather file, about 15 minutes per change.

Two cautions. Measured output is after curtailment, so a profile scaled down
to it removes the curtailment the `grid` run is supposed to produce; only
losses such as wakes, outages and cable losses belong in the profile. And
measured output of the test week is off limits (see below), so leave
September out of any fit.

### Outside data

You may bring in any data from outside, for example fuel and CO2 prices,
plant availability, or the trade limits of flow-based market coupling (JAO
Publication Tool). The one exception: no observed outcomes of the test week,
15 to 21 September 2025. That rules out prices of any bidding zone,
redispatch and curtailment, generation per plant or technology, cross-border
flows and net positions for those days, and weekly or monthly figures that
include them. What was known before the day-ahead auction (fuel and CO2
prices, capacities, announced outages, trade limits) is fine for any week.

## Handing in

When your model is final, solve the test week and write the file to hand in:

```bash
pixi run snakemake backcast_test -c4 --configfile config/config.backcast.yaml
```

Add your own config files after `config/config.backcast.yaml` if you use
any. This solves 13 to 21 September (two lead-in days) in both variants and
writes `workshop/submission/2025-09-15.csv`: 168 hours, UTC, with
`price_eur_mwh` and `curtailment_mw`, the same columns as the observed files.
Send it to the organisers with the names of your group, either committed and
pushed to your group's repository or by email. Its scores are not shown to you; the
plot `comparison.png` of the test week has the model lines only.

## What the baseline assumes

Only what a backcast of 2025 cannot run without was changed from the PyPSA-Eur
defaults:

- 2025 weather (`europe-2025-sarah3-era5` from the PyPSA-Eur cutout archive)
  and 2025 demand (ENTSO-E).
- Existing fleet and grid only (`existing_capacities: freeze_first_horizon`),
  planned grid projects switched off.
- A CO2 price of 74 EUR/t instead of an annual cap.
- Load shedding at 4000 EUR/MWh so that every hour solves.
- Installed capacities scaled to statistics of 2025, see below.
- Availability of nuclear plants in 2025 copied from 2024
  (`data/nuclear_p_max_pu.csv`); the table had no 2025 column.

Everything else is the default, for example: fuel prices from the cost
database for 2025 (gas 42.9, hard coal 7.8, lignite 7.9 EUR/MWh thermal),
lines usable up to 70 % of their rating, wind and solar at a marginal cost
near zero, thermal plants always available and without start-up costs or
must-run, no batteries, storage levels cyclic over the nine solved days.

### The fleet

PyPSA-Eur builds the existing fleet from a plant database and, for wind and
solar, from statistics up to 2024. Against the mean of the installed capacity
at the end of 2024 and 2025 (Energy-Charts,
`data/backcast/fleet_2025_reference.csv`), Germany came out like this, in GW:

| | Solar | Onshore wind | Offshore wind | Lignite | Hard coal | Gas | Oil | Biomass | Hydro | Pumped storage |
|---|---|---|---|---|---|---|---|---|---|---|
| Model as built | 89.7 | 63.6 | 9.2 | 19.5 | 20.4 | 36.9 | 5.7 | 8.0 | 4.4 | 7.4 |
| Reference 2025 | 109.5 | 65.9 | 9.5 | 15.0 | 15.3 | 35.5 | 3.6 | 9.0 | 5.4 | 9.9 |
| Baseline | 109.5 | 65.9 | 9.5 | 15.0 | 15.3 | 35.5 | 3.6 | 9.0 | 4.4 | 7.4 |

The baseline scales every unit of a group in a country by the same factor, so
the model's spatial distribution is kept. Hydro and pumped storage are left as
built: their energy is calibrated to statistics separately, and the reference
also counts plants abroad that feed into the German grid. Solar is
module capacity in both rows.

For the neighbours only large gaps were closed (more than 15 % and 1 GW):
solar, gas and oil in France, solar and gas in the Netherlands, hard coal and
lignite in Poland, gas and nuclear in Belgium, lignite in Czechia. The full
table is `results/de-backcast-2025/backcast/fleet_comparison.csv`.

## Baseline scores

| Week | Price, model mean | Price, observed mean | `price_mae` | Curtailment, model | Curtailment, observed | `curtailment_daily_mae_gwh` |
|---|---|---|---|---|---|---|
| 6 to 12 Jan | 93.6 | 90.6 | 22.2 | 237 GWh | 322 GWh | 20.4 |
| 23 to 29 Jun | 59.3 | 63.6 | 18.7 | 736 GWh | 230 GWh | 72.5 |

What the plots in `workshop/backcast-baseline/` show:

- The model price is too flat. Observed evening peaks of 120 to 250 EUR/MWh
  are missed, and the model never goes below zero while the June week had 32
  hours with negative prices.
- In January the model price is far too high during the windy first day.
- In June the model curtails three times too much, in tall midday peaks of up
  to 23 GW that follow the sun. The observed curtailment is flatter and
  follows the wind.

Curtailment totals can move by about 0.1 % between identical runs: when the
price is zero, the solver is free in which plant it curtails.

## Known limits of the set-up

- The model ends at the nine neighbours. There is no exchange with Norway,
  Sweden, Great Britain, Italy, Spain or others. In the January week western
  Denmark sheds 0.6 GWh of load for this reason.
- Capacities are annual means. German solar grew by 17 GW during 2025.
- One week is solved on its own, so water reservoirs cannot shift energy
  between seasons.
- Hourly steps. The day-ahead market moved to 15-minute products on
  1 October 2025; the observed price is averaged to hours.

## Setting up outside a workspace

Check out this branch, unpack the two archives you got from the organisers in
the repository root, install the environment, and tell Snakemake once that
the unpacked files up to the composed network are current (a fresh checkout
otherwise looks newer than they are, and the first run would rebuild
everything):

```bash
tar --zstd -xf europe-de-backcast-2025-prebuilt-2026-12-09.tar.zst
tar --zstd -xf europe-de-backcast-2025-raw-data-2026-12-10.tar.zst
pixi install
pixi run snakemake backcast_all --touch --omit-from compose_network -c1 \
  --configfile config/config.backcast.yaml
```

The first round then composes the year and solves both training weeks with
the code you checked out (about 2.5 minutes).

The solver COPT needs the licence file `client.ini` from the organisers in
`~/copt`.

## Rebuilding the inputs

Not needed for the task: a change early in the workflow rebuilds what it
affects by itself (see "Where to make your changes"). A full build from the
raw data takes about 15 minutes; it ran here inside a 12 GB memory limit,
below the 15 GB of a workspace.

The free solver HiGHS works too (`solving: solver: {name: highs, options:
highs-backcast}`), at about 3 minutes per solve.
