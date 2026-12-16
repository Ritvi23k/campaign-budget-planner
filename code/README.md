# Campaign planner

For the new Codex + Gemini workflow see [AI_GUIDE.md](AI_GUIDE.md).
Run a single case with `python3 code/ai_run.py --case case_236`.
The scored workflow below uses a dated regression model with frozen Gemini and Codex ratings.

## Reproduce the scored solution

Python 3.9+ with the standard library and SQLite is sufficient. Tested with Python 3.9.6.
Keep this directory named `code/` beside the unmodified `dataset/`. Extract the code ZIP into
that directory. No keys, model downloads, configuration, network calls or prompts are required.

From the repository root, reproduce the CSV, traces, evaluator verdicts and usage report with

```sh
python3 code/main.py && python3 code/evaluation/main.py
```

Run the regression suite separately with `python3 -m unittest discover -s code`. It checks placement
and amount agreement across the 37 examples, pending revisions, overlapping fixed packages,
and evaluator rejection of five corrupted in-memory records. Historical training uses dated reports for eligible sample and scored scopes. Worked
answers are used only for regression checks.

## Implementation plan and decisions

1. **Retrieve evidence.** `archive.py` opens eight SQLite files read-only and indexes the
   briefs by campaign ID. The API `main.plan(archive, request, predictor=predictor)` returns a plan and trace.
   Retrieval follows case → scope → delivery → reports and ad. A named reference extract
   can be retrieved outside the case. Its presence does not grant eligibility. Reports
   and limits must be visible by the cutoff. Limits must also be effective.
2. **Reconcile measurements.** `metrics.py` selects the latest matching outcome and
   secondary snapshots per delivery. It excludes operational dashboard counts from signed
   household reconciliation. A pending revision can revoke an older pass. Divide totals
   after grouping and test the unrounded rate against the inclusive operator. A zero count
   is retained even when its cost per outcome is undefined. Use the explicit worst-case
   routing bound only for fixed partial cohorts that authorize that rule.
3. **Check the creative.** `creative.py` stores manual annotations from reviewing supplied
   stills, gallery cards and sampled frames. These are indexed by catalog ad ID. Match the
   request or effective production note against the cue and verify timestamps against the
   reported window when available. Copy and CTA come from the ad catalog. The run reuses
   these annotations and does not decode media again. Changed assets require a new review.
4. **Allocate.** `rollout.py` groups compatible deliveries, excludes unsupported placements,
   and orders divisible spend by qualifying outcomes or net contribution per dollar.
   With linear yields, scope ceilings, individual caps and a common budget, each dollar
   can go to the highest-yield option with room. Moving a dollar to a lower-yield option
   cannot improve that objective. This assumes historical yield persists up to the cap.
   For indivisible quotes, compare whole projected counts rounded down, or net dollars
   after incentives and media. Enumerate the allowed combinations of overlapping offers
   and check aggregate and local limits separately.
5. **Explain and compare.** `experiments.py` reconstructs arm IDs, spend, outcomes,
   secondary counts and creative differences. Overlap or audience expansion blocks pooling.
   Changes to multiple elements support only a package claim. Test costs use the balance
   after rollout. Where quoted, check recipients per arm, delivery pace, reporting lag and
   result date separately. A proposed test does not consume rollout budget.
6. **Audit the run.** `main.py` writes compact UTF-8 JSON fields, LF records and one
   trace per request in `evaluation/traces.jsonl`. The trace includes the request,
   brief, retrieved rows, candidate scores and exclusions, any fixed forecasts and output.
   `evaluation/main.py` reads the CSV and traces back, checks evidence against the archive,
   recalculates metric arithmetic, checks limits and feasible improvements, and verifies
   comparison coverage and proposal consistency. A failed verdict returns a nonzero exit code.

## Creative model

Run `python3 code/catalog_model.py` to repeat the temporal comparisons. Reports and
predictions are written under `.planner/creative/catalog_test/`. The model fits log-one-plus
qualifying outcomes per thousand impressions with ridge penalty 10. Each month starts a
new fold. Delivery dates and report publication dates must both precede the first day
of the target month. Each label also respects its request cutoff. Matching uses the
qualifying event and the same snapshot rules as the planner. Context features describe
the event and audience or placement. Copy, CTA, audience word overlap, media format,
grayscale edge contrast, duration, frame differences and seven provider ratings add
creative information. Each provider scores copy and media without outcomes. Unknown
ratings are omitted before averaging. Audience overlap is calculated locally for each
scope so the catalog can reuse ratings across audiences.

The planner compares the funded control's observed rate with a pre-delivery estimate
only for proposed tests with enough training data, the same event in history and,
for visual ads, familiar media. When a draft question leaves the choice of market open
and both funded markets have estimates, the largest positive gap between expected
and observed rate identifies a market to investigate only if it also has the lowest observed rate. A client-specified control or
location takes precedence. A shortfall could reflect noise or placement effects.
Only the proposed randomized test can evaluate the edit. No forecast changes a
settled metric, relaxes a limit or authorizes spending.

`catalog_features.json` stores numeric annotations keyed by asset and creative hashes,
plus the associated usage totals. No API calls are required for replay. To generate
new ratings on macOS with Swift and configured accounts, use `python3 code/catalog.py --live`
followed by `python3 code/catalog_model.py --freeze`. This sends campaign copy, CTAs
and ordered media previews to both providers and may incur charges. Video uses six
sampled frames without audio. Content-only batches contain eight creatives, ordered by
first delivery. A model may be influenced by other ads in a batch. Ratings may change
across generations. Freeze only after all batches succeed. Usage is in
`evaluation/usage_report.md`. The earlier pilot is documented separately in AI_GUIDE.md.

## Scope and limitations

The allocation rules are tailored to the supplied request language.
It uses phrase matching for restrictions and a campaign-specific library of test ideas.
A new pricing convention, creative or request structure may require new rules. Stable input
order breaks equal scores. The evaluator shares retrieval, snapshot selection and some
constraints with the planner. It checks internal consistency and feasibility, not every
interpretation of an image, proposed edit, statistical inference or business rule.
A local pass is not a HackerRank score. The scored run reuses frozen ratings and manually reviewed clearance notes.
