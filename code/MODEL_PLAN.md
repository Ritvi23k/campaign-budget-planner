# Model integration plan

This is the design roadmap. See [AI_GUIDE.md](AI_GUIDE.md) for implemented features, commands and current limitations. The scored CSV still uses the baseline.

## What changes for a new client

The planner should accept an unfamiliar brief, a new ad and a paraphrased booking restriction without a new Python branch. Models extract facts and propose hypotheses. Python checks the facts against available records, runs the arithmetic and enforces the client's instructions. If a required condition cannot be checked, explain the specific missing evidence and hold only the affected option.

## Stage 1 — Establish a measurable baseline

1. Save the baseline run in a separate experiment directory. Add a single-request preview command that prints constraints, observations, exclusions, proposed edits and their citations without overwriting the scored CSV.
2. Create a small reviewed development set spanning videos, stills, text, pending revisions, mixed A/B arms and priced tests. The 37 worked examples have already informed the baseline. Treat them as regression tests. Reserve whole campaigns for blind evaluation of the new prompts.
3. Record each failure by category. Measure funded placement and amount agreement, unsupported approvals, missed restrictions, invalid citations, wrong timestamps, interpretation coverage, test relevance, time and cost. Compare both versions on the same requests.

## Stage 2 — Provide a common model interface

Add code/models with a provider interface, JSON schemas, versioned prompt files, timeout and retry handling, usage accounting and response cache. Start with Codex CLI in a read-only isolated working directory using schema-constrained output and JSON events. Supply only selected evidence as data. Disable unnecessary tools and exclude unrelated files and worked answers. Reject any output that introduces unsupported IDs or follows instructions embedded in ad copy.

Use the ChatGPT-authenticated Codex model available to the account. Verify and log the resolved model and usage before a large run. Test Gemini 3.1 Flash-Lite through the Gemini API for video, audio and image interpretation when configured. No automatic paid fallback. Check the provider's data terms before sending assets. Set request and token budgets, stop on quota errors, and support resumable batches.

Cache media observations by content hash, time range, sampling settings, prompt, schema and resolved model. Cache request interpretations by the full dated input and evidence hash. Keep raw provider results separate from validated facts. Record calls, tokens, cache hits, preprocessing and estimated cost. Separate subscription usage from API charges and label any unavailable usage. Allow offline replay of saved validated observations.

## Stage 3 — Replace manual interpretation in two places

**archive.py and main.plan** — Retrieve only the visible evidence first. Parse the request, relevant brief passages and effective notes into a typed decision specification. Extract the success event, direction, unit, thresholds, scope, minimum count, timing, shared and individual caps, whole packages, fees, creative requirements and requested deliverables. Each rule needs a record ID and a supporting excerpt. Compare against the structured columns. Flag conflicts explicitly. Never expose future reports to the interpreter.

**creative.py** — Replace the CUES lookup in model mode with media observations. Inspect the asset separately from the client's restrictions so the model is less likely to describe what it expects to see. Use timestamped frames for Codex and the actual video for Gemini. Include gallery card order and OCR text. Verify each claimed timestamp falls inside a real delivered interval, including gaps. Check exact copy and CTA against the catalog. Distinguish confirmed match, conflict, insufficient evidence and no applicable restriction. A mandatory unknown blocks funding. Silent footage cannot establish an audio claim.

Example of a reusable rule and observation

```json
{
  "rule": {"source_id":"ad-limit_626","required":"visible pickup-time choice","preserve":["caption","destination"]},
  "observation": {"source_id":"ad_13","time_ms":5500,"visible":"Pickup time selector with ASAP and schedule choices"}
}
```

These IDs illustrate the output schema. Do not place them in production prompts. The decision must also verify that a dated segment record covers the observation.

## Stage 4 — Make allocation and recommendations general

**metrics.py and rollout.py** — Consume the validated specification. Keep a small set of reusable operations for sums, ratios, unit margins, floor projections, bounds and comparisons. Represent restrictions as inequalities over allocation variables and fixed bookings as binary choices. Use enumeration for small package sets. Keep greedy allocation only for the linear divisible case with compatible caps. For arbitrary overlapping constraints, use a validated solver or report the unsupported condition. Never evaluate model-generated Python. Preserve pending and unavailable states. Label any forecasts and disclose their assumptions.

**experiments.py and main.rationale** — Move assignment and pooling review ahead of allocation. Extract differences in media, language, audience, destination, offer and CTA. Compare arms using verified counts. Generate one intervention tied to a specific problem, with matching arms, a single varied element, protected features and a measurable switch rule. Validate costs, pace, capacity and deadlines in Python. Give the writer verified numbers and allowed record IDs. Reject unsupported claims. Retire EDITS and PEER_EDITS in model mode once the pilot passes.

## Stage 5 — Independent checks and release

Run the new interpretation in shadow mode first. Include paraphrases, shuffled IDs, swapped media, out-of-window cues, future revisions, missing assets, duplicate cohorts and changed prices. Add a separate reviewer for disputed semantic claims with access to the original dated evidence. Do not give it the generator's internal conclusions as ground truth. Validate arithmetic independently from the planner. Log disagreements and abstentions. A model review is supporting evidence, not an official score.

Release only after checking all known authorization and cutoff failures, reproducing the worked allocations, reviewing changed decisions and confirming improved held-out interpretation quality. Rerun through the API, regenerate traces and usage, rebuild the ZIP and verify clean replay. Keep the original baseline available for comparison.
