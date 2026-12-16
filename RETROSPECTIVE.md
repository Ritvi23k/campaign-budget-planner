# Building a campaign planner that can explain a hold

The hardest decision was often how much money to leave unspent. A placement can look efficient, have a favorable old audit and still lack approval today. I built the planner around the evidence available when the client asked the question.

## 1. Reconstruct what the client knew

I started with 37 worked examples and traced each request through the archive. The campaign ID locates the brief. The case ID identifies scopes, each describing a market, audience and placement. Scope IDs lead to deliveries. Delivery IDs connect spend to qualifying outcomes, secondary reports, test arms and playback windows. Ad IDs link to copy, assets and limits.

The distinction between a delivery date and a publication date matters. A sale from Monday might first appear in Friday's report. A Wednesday decision cannot count it. The archive filters by `as_of` and checks when limits take effect. A peer or reference record can inform an idea without becoming eligible for funding.

I grouped compatible measurements, selected the latest matching snapshots and divided summed counts. For example, 1 failure in 10 and 1 in 90 produce 2% across 100 observations. Averaging the two rates would give about 5.56%. I compare unrounded values to the client's operator. Zero qualifying outcomes leave cost per outcome undefined. A pending revision can displace a prior pass.

## 2. Decide which placements can receive money

The main planner combines campaign restrictions with reviewed copy, stills, gallery cards and video frames. For example, a Seattle video's pickup selector is visible at 5.50 seconds. If playback bounds are supplied, a cue outside those bounds cannot justify that placement. Manual annotations make repeat runs stable and create a maintenance obligation when assets change.

For each eligible option I compute qualifying outcomes or net contribution per dollar. With constant yield and simple ceilings, the next dollar goes to the highest remaining yield until a cap binds. This assumes returns hold at the new spend level. An indivisible quote requires a different calculation. I compare whole feasible packages, floor projected counts where required and account for overlapping limits. The separate experimental optimizer enumerates intersections for small overlapping linear constraints and rejects unsupported problems.

In the eight-case live diagnostic, the IKEA decision illustrates the bookkeeping. The plan committed $47 in New York and $68 in Chicago from $166. That leaves $51. A future $50 comparison fits, but the balance shown today remains $51. The January 30 booking decision and January 31 test readout answer different questions.

## 3. Explain what the evidence supports

I reconstructed both arms of completed tests, including spend, outcomes and secondary counts. If an ad changes the offer and the opening together, the data support a comparison of complete ads. A follow-up can isolate the opening by holding the audience, offer and placement fixed. Proposed tests account for both arms, fees, delivery pace and reporting delay where specified. Engagement helps choose an edit. Qualifying outcomes and the secondary limit determine funding.

Each call to `main.plan` returns a record and a trace. The batch writer serializes five JSON arrays alongside the case ID, unallocated amount and rationale. The evaluator reads the files back, checks citations and arithmetic, reviews feasibility and writes one verdict per case. Tests deliberately corrupt records to exercise rejection paths. Shared code can leave the same mistake invisible to both planner and auditor.

## 4. Try a more flexible agent

The original parser depends on familiar language. I tested an alternative where Codex extracts dated restrictions with supporting quotes, Gemini reads media, Python computes rates and a reviewer checks the recommendation. A second reading can clarify unclear artwork. The writer gets one revision. I cached responses to resume interrupted work and replay the same decisions.

All eight selected pilot cases passed local review. Six agreed with the original planner. Two exposed unresolved policy questions.

- **Ramp** — The artwork described ownership but broke costs down by model. The original rules accepted the wording. The live path held $130 because it could not verify the required ownership breakdown.
- **PUMA** — The control passed its observed quality limit. The treatment audit arrived October 22, after the October 21 deadline. The live path held $130 over an uncertain expiry condition while the original funded the control. The evidence did not establish which interpretation was intended.

## 5. Predict pending quality checks

I fitted a beta-binomial model to comparable settled deliveries. It estimates how much rates vary between deliveries while allowing for sampling noise. With a known denominator it gives a distribution over final counts, including the probability of meeting the limit. Sparse history leads to abstention. Two partial cohorts retained their explicit bounds and one case lacked history.

| Evaluation | Scored | Model mean absolute error | Pooled rate error |
|---|---:|---:|---:|
| Real pending audits | 9 of 12 | 0.859 percentage points | 0.894 |
| Completed audits masked before publication | 869 of 1,105 | 1.126 percentage points | 1.058 |

The pooled rate did better on the larger benchmark. Masking assumes the eventual denominator is known and repeated campaigns share history. A probability remains advisory. It cannot clear a pending placement. Run `python3 code/backtest.py` to repeat the comparison.

## 6. Test whether creative features help

I started with copy and format, then added visual statistics such as contrast, duration and frame differences. A 16-asset provider pilot had only 14 scorable launches. Its 4.38% lower error versus local features justified testing the full catalog. Codex and Gemini then rated 200 creatives in 25 batches each without outcome labels. The catalog stores numeric features keyed by hashes. Video sampling used six frames and omitted audio.

I used ridge regression because correlated indicators and a small launch sample make unconstrained coefficients unstable. The target was log one plus qualifying outcomes per thousand impressions. Each month trained on earlier deliveries with reports published before the month and available by each source cutoff. I measured absolute error on the original scale, giving each launch equal weight.

| Model versus context only | 126 launches | 38 with entirely new media |
|---|---:|---:|
| Copy and format | 3.62% lower error | 5.94% higher |
| Local creative features | 3.37% lower | 6.49% higher |
| Local features plus provider ratings | 3.83% lower | 7.57% higher |

For 833 later deliveries the combined model also lost slightly, with error of 0.8660 against 0.8633. The overall launch gain came from reused media or text. I limited visual forecasts to familiar assets with sufficient history. For open market selection, the largest positive forecast shortfall must also agree with the weakest observed rate. Client instructions take precedence.

The update changed 113 creative recommendations, including seven test-market choices. Allocations and balances stayed unchanged. Run `python3 code/catalog_model.py` to repeat the comparison. The 50 original annotation calls used 747,751 tokens. Estimated Gemini cost was $0.08601. Codex subscription cost was unavailable. Offline replay adds zero provider calls.

## 7. Compare three pipelines on the same requests

| Measure | A · offline planner | B · Codex amounts | C · Python optimizer |
|---|---:|---:|---:|
| Worked proposals matching before review | 37/37 | 30/37 | 30/37 |
| Passed and matched including balance | 37/37 | 15/37 | 16/37 |
| Worked test structures matching | 2/7 | 5/7 | 4/7 |
| Creative recommendation present on that subset | 3/7 | 5/7 | 4/7 |
| Requested numeric details in released text | 3/8 | 4/8 | 4/8 |
| Selected stress cases passing checks | 10/10 | 8/10 | 9/10 |

B and C shared interpretation and media observations. C also received advisory forecasts, so the comparison cannot isolate the effect of optimization. Both drafted all eight numeric details, then lost coverage during review. Across 47 requests B had 18 review rejections and two earlier blocks. C had 15 and two. A skipped live review and had been developed on the worked examples. A review objection can be mistaken even when the reviewer sounds confident.

I kept A for the full run because it reproduced the worked allocations reliably and ran offline. Its weakest result was explanation coverage. The [failure ledger](FAILURES.md) identifies the missing checks, disputed decisions and recovered interruptions. None of these experiments measures realized campaign lift or hidden-test accuracy.

## What I would change next

First, require each requested calculation and comparison in a structured checklist before rendering prose. Then give the reviewer separate fields for historical spend, new commitments and residual caps. Finally, reserve entire campaigns for independent testing and have a human adjudicate ambiguous visual restrictions. Those experiments would test whether better explanations survive review on unfamiliar requests.
