# Campaign Budget Planner

**Where should the next dollar go when the cheapest ad still has a quality review pending?**

This Python planner turns dated campaign records into a spending decision. Each plan names the placements to fund, the amount to hold back, the evidence behind the decision and, where useful, a follow-up experiment. I built it for HackerRank Orchestrate, December 2026.

In one Seattle example, the planner committed **$105 of $130**. In a separate live-agent experiment, I added a $73 finance cap to the same request. The recommendation fell to $73. Changing one sentence was a practical test of whether the system could interpret a new restriction.

## Results at a glance

| Check | Result | What it tells us |
|---|---:|---|
| Scored requests across 30 campaigns | 500/500 passed locally | Output, evidence and decision checks implemented by this project |
| Worked allocation examples | 37/37 matched | Regression coverage for placements, amounts and balances |
| Automated tests | 30 passed | Includes deliberately corrupted plans and cutoff checks |
| Creative forecast error on 126 launches | 3.83% lower | Mean absolute error relative to a context-only model |
| Same comparison on 38 launches with unseen media | 7.57% higher | Predictions were less reliable on new assets |

The worked examples informed development. There is no official score reported here. The local evaluator shares logic with the planner and misses some explanation gaps. See the [engineering retrospective](RETROSPECTIVE.md) and [case-by-case failure ledger](FAILURES.md).

## Run offline

Use Python 3.9+ with SQLite. No package installation or provider credentials are needed for the main pipeline. Obtain the original [challenge inputs](https://github.com/interviewstreet/hackerrank-orchestrate-december26/tree/44cc3a7d4938176de59dc28420d9ce95839f380a/dataset) separately. Place the complete, unmodified `dataset/` beside `code/`, with `dataset/marketing_requests.csv` directly inside it.

```sh
python3 -m unittest discover -s code
python3 code/main.py
python3 code/evaluation/main.py
```

The run writes `output.csv` at the root. Look in `code/evaluation/` for the per-request evidence in `traces.jsonl`, verdicts in `evaluation.md` and model accounting in `usage_report.md`. Rerunning replaces these generated files. The public repository excludes raw data, traces, credentials and submission archives.

## How a decision moves through the system

1. [Retrieve](code/archive.py) the brief, eligible scopes, deliveries, ads and dated reports from eight SQLite databases and the campaign files.
2. [Measure](code/metrics.py) qualifying outcomes and the client's secondary limit from compatible records available by the request cutoff.
3. [Check the creative](code/creative.py) against reviewed visual cues, copy and placement requirements.
4. [Allocate](code/rollout.py) divisible budgets by yield, or compare feasible combinations of whole packages. Leave unsupported spend unallocated.
5. [Design tests](code/experiments.py) using completed comparisons, remaining money and reporting deadlines. [Forecasts](code/catalog_model.py) help select hypotheses.
6. [Audit](code/evaluation/main.py) the generated plan and trace against the evidence.

## Explore the experiments

- [Implementation and assumptions](code/README.md) covers the planner API and frozen feature catalog.
- [Live-agent guide](code/AI_GUIDE.md) covers the optional Codex and Gemini workflows. Live runs send data to providers and may incur charges.
- [Three-way comparison](code/COMPARISON.md) explains how to compare rule-based allocation, model-selected amounts and a Python optimizer.
- [Original model plan](code/MODEL_PLAN.md) records the proposed experiments. See the retrospective for what actually ran.

The main pipeline reuses reviewed annotations and frozen numeric ratings. New creative assets or unfamiliar contract language require fresh validation.
