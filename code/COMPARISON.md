# Three-agent evaluation

The experiment runs the same 37 worked requests and 10 selected scored requests through three pipelines. The cases are fixed in `compare_agents.requests`. Scored cases cover signed margins, pricing, market caps, approval checks, unfinished reviews, experiments and forecasts. They were selected for coverage. They do not represent a random sample of the challenge.

| Pipeline | Constraints and media | Budget | Explanation |
|---|---|---|---|
| A | Existing rules and reviewed catalog | Existing planner | Templates, measurements and frozen creative model |
| B | Codex interprets dated records and checks Gemini observations | Codex chooses amounts from calculated options | Codex drafts, Gemini reviews |
| C | Same interpretation as B | Python optimizer | Codex receives available Bayesian risk and creative forecasts before drafting, Gemini reviews |

B and C share the same raw request, constraints, decline rules, evidence, observed rates, Wilson bounds and case-specific media. Both use up to two writer/reviewer rounds. B's first call combines the booking and draft. A correction can rewrite the explanation but cannot change committed amounts. The local auditor checks B's proposal against the optimizer after generation and does not replace its amounts. C can advise on a pending result but never spend against a probabilistic pass. A does not face Gemini review. Interpret the audit pass rate as operational reliability. Compare proposals before review to isolate allocation accuracy.

## Run

Use the account setup in AI_GUIDE.md. The live commands send request records, selected media and recommendations to the providers and may incur costs. A requires `catalog_features.json`. The preparation step is optional and warms the shared cache. No generation step reads the worked output. Traces include the source packets and should remain local.

```sh
python3 code/compare_agents.py --stage prepare --live
python3 code/compare_agents.py --live
python3 code/compare_agents.py --live --retry
python3 code/compare_report.py
```

Use `--retry` to resume transport errors without discarding completed provider responses. Previous attempts are preserved. Each case has an 18 uncached logical call cap in the comparison runner. Media selection, rereads and revisions affect volume. Worker count defaults to one to limit rate pressure. Live calls can vary across runs and require the configured providers. A cached replay is available without credentials.

```sh
python3 code/compare_agents.py
python3 -m unittest discover -s code
```

The live report and per-case records are under `.planner/three_way/run/`. Replays go under `.planner/three_way/offline_run/` so they cannot overwrite the measured run. These commands never write `output.csv`. Use `main.py` separately for the existing release pipeline. Only the report script scores against worked answers. Exact agreement requires ad, scope, dollars and remaining balance. A was built using the worked examples, so the results measure regression performance. A stress-case pass means the pipeline produced a plan that survived its own checks. Neither agreement nor approval establishes correctness on a scored case.
