# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT

# 2025 backcast for the calibration workshop. Included through the config key
# `custom_rules` (see config/config.backcast.yaml). Takes the composed 2025
# network, corrects the fleet, solves single weeks in two variants and scores
# them against observed day-ahead prices and TSO-ordered curtailment.
#
#   composed_2025.nc --adjust_fleet--> backcast_2025.nc
#     --solve_week--> weeks/{week}/solved_{grid,market}.nc
#     --backcast_metrics--> weeks/{week}/{predictions,metrics}.csv, comparison.png
#   test week --backcast_test--> workshop/submission/{test_week}.csv (handed in)
#
# What it is for and how to use it: workshop/BACKCAST.md

BACKCAST = config["backcast"]
BACKCAST_HORIZON = str(BACKCAST["horizon"])
BACKCAST_DIR = RESULTS + "backcast/"


wildcard_constraints:
    week=r"\d{4}-\d{2}-\d{2}",
    variant="grid|market",


def backcast_observed(w):
    """Observed series of a week, if there is one (the test week has none for participants)."""
    fn = f"{config_provider('backcast', 'observed_dir')(w)}/{w.week}.csv"
    return fn if os.path.exists(fn) else []


rule adjust_fleet:
    input:
        network=resources(f"networks/composed_{BACKCAST_HORIZON}.nc"),
        reference=config_provider("backcast", "fleet_reference"),
    output:
        network=resources(f"networks/backcast_{BACKCAST_HORIZON}.nc"),
        table=BACKCAST_DIR + "fleet_comparison.csv",
    log:
        RESULTS + "logs/backcast/adjust_fleet.log",
    benchmark:
        RESULTS + "benchmarks/backcast/adjust_fleet"
    threads: 1
    resources:
        mem_mb=4000,
    params:
        capacity_targets=config_provider("backcast", "capacity_targets"),
    message:
        "Scaling the fleet to the 2025 capacity targets"
    script:
        scripts("backcast/adjust_fleet.py")


rule solve_week:
    input:
        network=resources(f"networks/backcast_{BACKCAST_HORIZON}.nc"),
        calibration=config_provider("backcast", "calibration", default=[]),
        custom_extra_functionality=input_custom_extra_functionality,
    output:
        network=BACKCAST_DIR + "weeks/{week}/solved_{variant}.nc",
    log:
        solver=normpath(BACKCAST_DIR + "weeks/{week}/logs/solver_{variant}.log"),
        python=BACKCAST_DIR + "weeks/{week}/logs/python_{variant}.log",
    benchmark:
        RESULTS + "benchmarks/backcast/solve_week_{week}_{variant}"
    threads: solver_threads
    resources:
        mem_mb=config_provider("solving", "mem_mb"),
    params:
        lead_in_days=config_provider("backcast", "lead_in_days"),
        timezone=config_provider("backcast", "timezone"),
        price_zone=config_provider("backcast", "price_zone"),
        load_shedding_cost=config_provider("backcast", "load_shedding_cost"),
        solving=config_provider("solving"),
    message:
        "Solving the week of {wildcards.week} ({wildcards.variant})"
    script:
        scripts("backcast/solve_week.py")


rule backcast_metrics:
    input:
        grid=BACKCAST_DIR + "weeks/{week}/solved_grid.nc",
        market=BACKCAST_DIR + "weeks/{week}/solved_market.nc",
        observed=backcast_observed,
    output:
        predictions=BACKCAST_DIR + "weeks/{week}/predictions.csv",
        metrics=BACKCAST_DIR + "weeks/{week}/metrics.csv",
        plot=BACKCAST_DIR + "weeks/{week}/comparison.png",
    log:
        BACKCAST_DIR + "weeks/{week}/logs/metrics.log",
    benchmark:
        RESULTS + "benchmarks/backcast/metrics_{week}"
    threads: 1
    resources:
        mem_mb=4000,
    params:
        lead_in_days=config_provider("backcast", "lead_in_days"),
        timezone=config_provider("backcast", "timezone"),
        price_zone=config_provider("backcast", "price_zone"),
        score_country=config_provider("backcast", "score_country"),
        curtailment_carriers=config_provider("backcast", "curtailment_carriers"),
    message:
        "Scoring the week of {wildcards.week}"
    script:
        scripts("backcast/compute_metrics.py")


rule backcast_all:
    input:
        expand(BACKCAST_DIR + "weeks/{week}/metrics.csv", week=BACKCAST["weeks"]),
    output:
        summary=BACKCAST_DIR + "metrics_summary.csv",
    run:
        import pandas as pd

        pd.concat([pd.read_csv(fn) for fn in input]).to_csv(output.summary, index=False)


rule backcast_test:
    input:
        BACKCAST_DIR + f"weeks/{BACKCAST['test_week']}/predictions.csv",
    output:
        f"workshop/submission/{BACKCAST['test_week']}.csv",
    message:
        "Writing the predictions of the test week for handing in"
    run:
        import pandas as pd

        df = pd.read_csv(input[0], index_col="time_utc")
        df = df[["price_model", "curtailment_model"]].rename(
            columns={"price_model": "price_eur_mwh", "curtailment_model": "curtailment_mw"}
        )
        if len(df) != 168 or df.isna().any().any():
            raise ValueError(f"Expected 168 complete hours, got {len(df)} rows.")
        df.to_csv(output[0])
