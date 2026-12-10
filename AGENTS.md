<!--
SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>

SPDX-License-Identifier: CC-BY-4.0
-->

# Instructions for AI agents

This checkout is the `workshop-2-backcast` branch of PyPSA-Eur, set up for the
second PyPSA x AI workshop. The person you work for is one of two people in a
group. Their task: calibrate a model of the German power system of 2025 so
that it reproduces two observed quantities, the day-ahead price and the wind
and solar curtailment ordered by transmission system operators.

Before you run or change the model, read `workshop/BACKCAST.md`: what is
prebuilt, how to run and score a week, what the scores mean, and the memory
limit of the workspace.

How the task is judged:

- Groups tune on two training weeks. A third week is held back and scored at
  the end with the group's code. A change should therefore have a reason that
  holds for any week of 2025, not only for the two weeks at hand.
- The observed series in `data/backcast/observed/` are for scoring. They must
  not become an input of the model.
- The two scored quantities stay defined as in
  `scripts/backcast/compute_metrics.py`.

Every figure you make uses the workshop plot style: before you write plotting
code, read `.claude/skills/plot-style/SKILL.md` (code in `workshop/plotstyle/`).

The files of last week's workshop (`workshop/README.md`, `workshop/BASELINE.md`,
`workshop/roles/`, `config/config.workshop.yaml`) describe another task and do
not apply here.

## Git

The group shares one repository, `origin`, set up with push access. Everyone
works on `main`. Before every push, run `git pull --rebase` and resolve
conflicts. Commit small and often, with messages that say what changed and
why. Never force-push, and never rewrite history that is already pushed. Run
one agent at a time in this workspace. If the person you work for gives you
their name and email, set them with `git config --global user.name` and
`git config --global user.email`.
