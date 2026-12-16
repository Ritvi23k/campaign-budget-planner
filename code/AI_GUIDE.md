# Running the model-enabled planner

Use Python 3.9+ from the repository root. The original deterministic run remains available with
`python3 code/main.py`. Model runs use a separate command and separate output directory.

## Setup

1. Use the existing private `.env` next to the root README. On a clean checkout, copy
   `code/.env.example` to `.env` first. Set `GEMINI_API_KEY` locally with a key from
   [Google AI Studio](https://aistudio.google.com/api-keys). Environment variables override the file.
   Never put your key in the example, a prompt, the source, the ZIP or a shell command.
2. Install Codex CLI and run `codex login` with ChatGPT. Confirm with `codex login status`.
   The macOS ChatGPT app's bundled CLI is also detected. The tested CLI was 0.177.3.
   To select a supported model, set CODEX_MODEL in the private file. Otherwise the CLI chooses its
   default. Some CLI versions report usage without identifying the resolved model.
3. Hybrid mode sends media and the review package to Gemini. Codex sees the supplied request,
   brief, dated records, media observations and recommendations. Check your provider quotas,
   pricing and permissions before running. The app does not enable billing. A key linked to a
   paid project may incur charges. Subscription sign-in consumes Codex usage limits.

## Try one decision

```sh
python3 code/ai_run.py --case case_236
python3 code/ai_run.py --case case_236 --offline
```

The first command uses hybrid mode. The second requires matching cached responses. To ask a
different question on the same evidence, replace the question while retaining all structured
fields, including the budget, objective, cutoff and quality guardrail.

```sh
python3 code/ai_run.py --case case_236 --question 'Which Seattle placement should we renew for fulfilled first app orders? Respect the latest signed creative clearance. Finance allows a combined outlay of no more than $73 across all Seattle ads. Explain the unused balance. No new creative or future experiment is requested.'
```

The original and custom pilot outputs were $105 and $73, respectively. Both passed review.
These two checks demonstrate one changed restriction on one campaign. They cannot establish
performance across all clients. For changes to structured fields, pass `--request path.json`
with one JSON object using the CSV column names and existing case and campaign IDs.
A new campaign requires supplying its underlying brief, scopes, ads and dated evidence too.

## Modes and limits

- `--mode hybrid` uses Codex for interpretation, creative approval, terms and strategy.
  Gemini 3.1 Flash-Lite inspects original media and performs a separate semantic review.
- `--mode gemini` uses Gemini for every stage. `--mode codex` uses the ChatGPT-authenticated CLI
  for every stage. Codex video sampling requires macOS Swift with AVFoundation or ffmpeg.
  It sees sampled stills without audio. With no intervals it samples the opening only.
- Repeat `--case` to run several requests. `--all` selects all scored cases. The default limit
  is 12 fresh logical calls per invocation, including review revisions. Adjust with `--max-calls N`.
  This is not a dollar limit. Transient Gemini server errors may trigger retries. A quota error,
  model refusal, validation failure or call limit stops the batch. Repeat to reuse cached stages.
  Review failures require a changed prompt, evidence or model to obtain different cached results.
- Outputs are in `.planner/runs/MODE/{preview,custom,all}/`. Offline replay uses a separate
  directory ending in `-replay`. Completed runs replace the last successful output in their
  directory. Partial files and last_attempt_usage.md describe the latest attempt.
  Token counts are provider-reported for successful calls. Billing estimates and model names
  that the provider did not disclose cannot be inferred from a login. The full submission
  usage report currently covers only the original deterministic run.
- Local cache keys include requested model, prompt, schema, evidence and content hashes.
  `.planner/` contains private evidence and responses. Keep it out of version control and ZIPs.
  When the CLI default model changes, specify CODEX_MODEL explicitly or move the cache aside.

## Understanding the implementation

1. `archive.py` retrieves dated records. `intelligence.interpret` extracts restrictions with
   source IDs and quotes. The structured objective and quality threshold remain authoritative.
2. `vision.py` describes media independently of the request. Only timestamps within an actual
   delivery interval survive when intervals exist. The model evaluates required restrictions
   against the copy, CTA and indexed observations. Missing mandatory proof blocks spend.
   This path bypasses the original CUES, EDITS and PEER_EDITS dictionaries.
3. `metrics.py` computes counts and performance. A descriptive Wilson interval accompanies
   observed secondary rates. It assumes independent binary observations. It never overturns
   the client's explicit historical test or fills in pending counts.
4. `optimizer.py` solves small linear allocations by enumerating intersections of binding
   constraints, including overlapping caps. It compares mutually exclusive full quotes whole.
   It rejects unsupported mixed inventory, fractional cents and oversized problems. Existing
   signed bundles and special partial audits still use dedicated logic in rollout.py and metrics.py.
5. `intelligence.finish` generates recommendations and submits them for review. One revision is
   allowed. Python checks structured citations, dates, counts and feasibility. Review can still
   misinterpret the evidence, and the evaluator shares some code with the planner.
6. Inspect traces.jsonl for each specification, observation, rejection, draft, review and usage.
   No provider or cache is required for the automated unit tests.

```sh
python3 code/test_ai.py
python3 code/test_planner.py
```

## Comparing the planners

Run the eight-case diagnostic from the repository root. Start with the offline version to see
which stages are already cached. The online command sends missing stages to the configured
providers and can incur charges.

```sh
python3 code/benchmark.py --offline
python3 code/benchmark.py --max-calls 12
```

Use repeated `--case` flags for a subset of the eight. For a different question or case use
`ai_run.py`. Each benchmark attempt writes a separate directory under `.planner/benchmark/`.
Read `report.md` for decisions and `usage.md` for successful responses and token counts.
Open the case JSON for the request, baseline, call metadata and either the hybrid trace or a
failure reason. A cache miss in offline mode needs a previously generated response for the
same inputs. Do not share the cache or include it in the submission.

Agreement compares ad, scope, amount and leftover funds. A difference requires inspecting
the underlying evidence. A blocked case has no verified recommendation. The suite was
selected to exercise distinct constraints and used during development. Agreement on these
cases cannot estimate hidden-test accuracy.

When a still image leaves a mandatory detail unknown, the hybrid planner asks Codex to
transcribe the artwork and repeats clearance with both readings. Missing proof still blocks
spend. A full hold is reviewed for the accuracy of the answer separately from whether the
ad can run. The reviewer can reject a hold if the planner missed an eligible option.

### December 13 benchmark findings

All eight decisions passed the local evaluator and replayed offline. Six matched the baseline.
The two differences involve interpretation of mandatory conditions.

| Campaign | Hybrid decision | Key evidence |
|---|---|---|
| Starbucks | $105, hold $25 | Seattle video shows order ahead and pickup time. |
| Target | $125 Apple Watch | 280 × $22 exceeds 224 × $25 at identical historical spend. |
| GitHub | $130 on ad_139 | 50/60 passed. A newer pending audit superseded the alternative's pass. |
| Ramp | Hold $130 | ad-limit_638 requires a visible ownership breakdown. The artwork mentions ownership but itemizes spend by model. The baseline accepted the wording. |
| IKEA | $47 New York, $68 Chicago | $51 remains. The proposed $50 test can report January 31, separate from the January 30 booking decision. |
| AT&T | $131 complete block | 15 projected completions versus 9 for the smaller block. |
| Cursor | $72 plus $38 | The latest shared cap is $110. |
| PUMA | Hold $130 | Treatment audit arrives October 22 after the October 21 deadline. The baseline funds the control. The hybrid treats unverified drop expiry as blocking both. |

PUMA's control met the observed quality limit. Whether the structured decision date already
accounts for expiry is unclear. Verify that assumption before treating the hold as an improvement.

## Forecasting a pending audit

Run from the repository root with Python 3.9 or newer.

```sh
python3 code/backtest.py
python3 code/ai_run.py --case case_85 --offline
python3 -m unittest discover -s code -p 'test_*.py'
```

The backtest needs only the dataset. The second command requires cached hybrid responses.
After the hybrid decision passes review, main.plan adds audit_forecasts to the trace.
The console shows expected and pooled rates, a prediction interval and the estimated chance
of meeting the limit. The trace includes the matching dimensions and report IDs. Estimates
stay outside the scored CSV, model prompts and spending rules. No additional API calls are needed.

In risk.py each delivery has its own underlying event probability. For comparable deliveries
these probabilities follow a shared Beta distribution. The observed numerator is modelled
as a binomial count given that probability and the known denominator. The model estimates
the Beta parameters from the mean and variance of historical delivery rates, correcting for
binomial sampling noise. It caps precision at one median-sized cohort. The beta-binomial
distribution gives probabilities for every possible final count, including exact ties at
the client's limit. Intervals predict reported rates conditional on the fitted parameters.
They omit uncertainty in those parameters and assume comparable deliveries are independent.

History excludes the entire current case and requires the same campaign, country, metric
and measurement window. Only eligible campaign deliveries with a latest settled report
available by the cutoff and at least two trials qualify. Prefer matching channel and audience,
then channel, then the country-wide history. Five deliveries is a heuristic minimum.
Inspect matched_on before relying on a broader match. Partial audits retain their known
bounds. Sparse data triggers abstention. The estimator cannot determine missing permissions,
expiry dates, primary outcomes or creative eligibility.

Read .planner/backtest/report.md for results and predictions.jsonl beside it for provenance.
The backtest has access to later outcomes solely for grading. Keep these files separate
from live planning evidence. The masked benchmark conditions on the eventual denominator
and request limit. It tests rate prediction on previously completed audits, which may differ
from truly delayed audits. Repeated campaigns and overlapping histories make errors dependent.
The pooled comparator weights larger deliveries more heavily. It had lower mean absolute
error on the larger masked sample, so keep these forecasts advisory.

## Creative prediction experiment

Run from the checkout root with Python 3.9+. The default visual extractor needs macOS and Swift. Use `--copy-only` for a portable version with copy, CTA and format indicators.

```sh
python3 code/creative_backtest.py --copy-only
python3 code/creative_backtest.py
python3 code/creative_backtest.py --pilot both
python3 code/creative_preview.py .planner/creative/example.json
```

The dual pilot replays the local provider cache. On another machine, adding `--live` sends copy, CTA, audience and previews to Gemini and ChatGPT-authenticated Codex. Each provider gets two groups of eight ads. This can incur charges. No labels, delivery statistics or request questions enter the prompt. The example file for a draft can be created with this content.

```json
{"scope_id":"scope_906","launch_date":"2026-12-10","copy":"Have your dresser model number? Check whether a free kit fits.","cta":"Check availability"}
```

Use an eligible scope from a scored request. Optional `"media":["media/draft.jpg"]` points to a local JPG or MP4 under a media folder beside the JSON. Keep drafts outside dataset. The local preview excludes matching creative content and requires history for the success event. Estimates are conditional on impressions, with no estimate of cost, secondary limits or eligibility for a draft.

### Method and findings

Each monthly fold fits ridge regression on log(1 + qualifying outcomes per 1,000 impressions), with fixed penalty 10 and at least 30 historical deliveries. Predictions invert the transformation and floor at zero. This is a separate target from the pending secondary audit model. Context uses success event, country, channel, age band, language, device and audience. Local features add copy length, English question, offer, urgency and CTA cues, word overlap with audience, format, grayscale edge contrast, duration and differences between six sampled frames. Frame differences are a rough pace proxy. Audio is omitted.

Scoring uses eligible client deliveries on the first recorded day of each normalized copy, CTA and ordered media hash combination across the archive. New media requires all assets to be unseen before that day. Training uses earlier eligible deliveries with qualifying reports published before the month, capped at each source request's as_of. Both sample and scored request metadata are used. Worked answers are excluded. Results use the latest qualifying report by the target request cutoff. This measures recorded launches, which may follow real-world release. Cases with pending outcomes are unscored. Each creative receives equal weight after averaging its first-day delivery errors.

Find reports, per-delivery predictions and monthly coefficients with source report IDs in `.planner/creative/{copy,local,dual}/`. The December pilot found 3.37% lower MAE overall with local features (126 creatives), but 6.49% higher MAE for wholly new assets (38 creatives). Copy and format alone gave 3.62% lower and 5.94% higher error respectively. Favor the context reference on unfamiliar media until more evidence is available.

The pilot sampled 16 single-asset launches at evenly spaced positions in date order, with six videos and ten stills. Two providers independently rated hook, message clarity, product visibility, CTA, promotion, pacing, audience relevance and complexity. Available ratings are averaged and centered at 1, with missing ratings contributing zero. Only the sampled delivery receives ratings. Fourteen scored launches showed 4.38% lower error versus local features. Provider batches span dates and scoring is subjective. This is exploratory, with very little rated training data. It cannot establish a reliable gain or separate the providers' effects. Leaving one campaign out of scoring checks sensitivity without refitting and gives no confidence interval.

The four live calls used 19,098 input and 1,382 output tokens for Gemini 3.1 Flash-Lite and 36,918 input and 752 output tokens for Codex (account model ID unreported). Billing was not verified. These research calls are separate from the submitted run. Neither forecasts nor ratings enter allocation decisions.
