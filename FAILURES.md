# Failure ledger

These are the failures and disagreements recoverable from the development log, saved benchmarks and December 16 comparison. Transient events without saved records cannot be reconstructed. Raw requests and provider responses stay local. See the [retrospective](RETROSPECTIVE.md) for the model backtests and decisions.

## Development incidents

| What went wrong | Response and remaining exposure |
|---|---|
| Initial video thumbnails were blank in the sandbox. | Decoded frames with macOS permissions. A later AVFoundation extraction also required a permitted retry. Sampling can still miss brief cues. |
| Decimal sample budgets were parsed incorrectly. | Corrected budget handling and reran worked cases. |
| The Boston bundle was misread. | Fixed the bundle parser and checked whole-package choices. |
| Abbreviated contribution terms were missed. | Expanded recognition. New wording still needs coverage. |
| Visual clearance matching was incorrect. | Revised creative checks. Ambiguous artwork remains a risk. |
| Routing needed a separate review. | Separated the check and restricted worst-case bounds to authorized cohorts. |
| A stray X in the SQLite URI in archive.py stopped imports. | Reproduced the syntax error, removed the character and reran the suite and planner. |
| Sandbox restrictions interrupted provider probes and the paired benchmark. | Retried with network access and resumed completed work from cache. |
| The reviewer counted past spend against a new booking. | Clarified the prompt and verified the Seattle cap change. Similar objections recurred in the larger comparison. |
| Review conflated a correct recommendation to hold with permission to run an ad. | Separated the two judgments and clarified rate comparisons. |
| A still could lack a readable mandatory detail. | Added a second transcription when needed. Unresolved proof still blocks approval. |
| The cutoff test accidentally mutated an active pending record. | Corrected the fixture to mutate future evidence only and verified unchanged forecasts and decisions. |
| Bytecode checks attempted a denied library write. | Redirected cache writes to the workspace. |
| Peer suggestions overwrote forecast explanations in 15 plans. | Fixed the writer, regenerated through the API and reran the audit. |
| The comparison scorer mishandled numeric balances. | Normalized numeric comparison and added a regression check. |
| The report attributed some failures to the wrong stage. | Corrected attribution and separated transport errors from review outcomes. |
| The working implementation needed recovery during the comparison. | Compared saved copies, restored from the archive and verified byte-for-byte replay. The cause was not recorded. |
| An earlier transcript archive predated later work. | Treat it as a historical snapshot. It is excluded from this repository. |

## Final comparison by case

A is the offline planner. B lets Codex propose amounts. C uses Python optimization. B and C receive Gemini review. Only the 37 worked examples have reference answers. Each row below includes all observed misses or disagreements for that case. A dash means no flagged item in these diagnostics.

- **Amount** means the proposed ad, scope or dollar combination differed. **Balance** means the proposal matched but its released balance differed.
- **Review** means two unsuccessful review rounds. The short reason describes the reviewer's objection, which may itself be wrong. **Exact** means the blocked proposal matched the worked allocation.
- **Structure**, **creative** and **numbers** flag a comparison-field mismatch, absent recommendation or missing requested numeric text on a released plan. Blocked plans also failed the applicable release checks, listed separately below. Equivalent wording can evade a text check.
- **Differs** means a stress-case allocation disagreed with A. Correctness is unknown.

| Case | A | B | C |
|---|---|---|---|
| case_01 | Structure | — | Review (Seattle cap) · Exact |
| case_02 | — | Review (prior spend and capacity) · Exact | Review (prior spend and capacity) · Exact |
| case_03 | — | — | — |
| case_04 | — | Amount | Amount |
| case_05 | Numbers | — | Review (full hold) · Exact |
| case_06 | — | Review (historical spend and cap) · Exact | Review (historical spend and cap) · Exact |
| case_07 | — | Review (scope ceilings) · Exact | Review (scope ceilings) · Exact |
| case_08 | — | Amount, Review (Mumbai exclusions) | Amount |
| case_09 | — | Review (balance and ceiling) · Exact | — |
| case_10 | — | — | — |
| case_11 | — | — | — |
| case_12 | — | — | — |
| case_13 | — | Review (availability by deadline) · Exact | Review (availability by deadline) · Exact |
| case_14 | — | Review (past spend and ceiling) · Exact | Review (past spend and ceiling) · Exact |
| case_15 | — | Review (capacity) · Exact | — |
| case_16 | — | Review (balance reconciliation) · Exact | — |
| case_17 | — | Amount | Amount |
| case_18 | — | — | — |
| case_19 | — | — | Review (past spend) · Exact |
| case_20 | — | — | — |
| case_21 | Numbers | Review (California cap) · Exact | Review (percentage-point change) · Exact |
| case_22 | — | Review (regional ceilings) · Exact | Review (ranking) · Exact |
| case_23 | — | Review (support for booking) · Exact | — |
| case_24 | — | — | Review (spend efficiency) · Exact |
| case_25 | Numbers | Review (remaining capacity) · Exact | Review (remaining capacity) · Exact |
| case_26 | — | Review (budget and cap) · Exact | Review (budget and cap) · Exact |
| case_27 | — | — | — |
| case_28 | Numbers | Amount | Amount |
| case_29 | — | Review (local capacity) · Exact | — |
| case_30 | Structure, Creative | Amount | Amount |
| case_31 | — | Review (remaining capacity) · Exact | Review (remaining capacity) · Exact |
| case_32 | — | — | — |
| case_33 | — | Invalid delivery restrictions | Invalid delivery restrictions |
| case_34 | Structure, Creative, Numbers | — | — |
| case_35 | — | — | — |
| case_636 | Structure, Creative | — | — |
| case_637 | Structure, Creative | Constraint absent from evidence | Constraint absent from evidence |
| case_236 | — | — | — |
| case_36 | — | — | — |
| case_189 | — | — | — |
| case_75 | — | Differs | Differs |
| case_50 | — | Review (test versus booking date) | — |
| case_63 | — | — | — |
| case_82 | — | — | — |
| case_85 | — | Differs | Differs |
| case_533 | — | — | — |
| case_89 | — | Review (pending return audit) | Review (pending return audit) |

### All missed release checks, including blocked answers

- A test structure — case_01, case_30, case_34, case_636, case_637
- A creative present — case_30, case_34, case_636, case_637
- A numeric text — case_05, case_21, case_25, case_28, case_34
- B test structure — case_33, case_637
- B creative present — case_33, case_637
- B numeric text — case_06, case_08, case_21, case_25
- C test structure — case_01, case_33, case_637
- C creative present — case_01, case_33, case_637
- C numeric text — case_05, case_06, case_21, case_25

## Earlier attempts

Each entry identifies a saved attempt with an error. Repeated failures on the same case are retained. Shared errors can appear in more than one path. These are recorded error fields, not unique API calls. No transport errors remained in the final comparison.

| Case | Saved attempt | Stage and outcome |
|---|---|---|
| case_01 | 1 | C — Codex inference failed |
| case_02 | 1 | B — Codex inference failed |
| case_02 | 1 | C — Codex inference failed |
| case_03 | 1 | B — Codex inference failed |
| case_04 | 1 | C — Codex inference failed |
| case_05 | 1 | B — Codex inference failed |
| case_05 | 1 | C — Review rejected twice |
| case_05 | 2 | B — Gemini rate limit (429) |
| case_05 | 2 | C — Review rejected twice |
| case_07 | 1 | B — Gemini rate limit (429) |
| case_07 | 1 | C — Gemini rate limit (429) |
| case_07 | 2 | B — Gemini rate limit (429) |
| case_07 | 2 | C — Gemini rate limit (429) |
| case_08 | 1 | B — Gemini rate limit (429) |
| case_09 | 1 | B — Gemini rate limit (429) |
| case_09 | 1 | C — Gemini rate limit (429) |
| case_18 | 1 | C — Gemini rate limit (429) |
| case_189 | 1 | B — Codex inference failed |
| case_21 | 1 | B — Gemini rate limit (429) |
| case_21 | 1 | C — Review rejected twice |
| case_21 | 2 | B — Gemini rate limit (429) |
| case_21 | 2 | C — Review rejected twice |
| case_236 | 1 | B — Codex inference failed |
| case_236 | 1 | C — Codex inference failed |
| case_25 | 1 | B — Gemini rate limit (429) |
| case_25 | 1 | C — Review rejected twice |
| case_25 | 2 | B — Gemini rate limit (429) |
| case_25 | 2 | C — Review rejected twice |
| case_26 | 1 | B — Review rejected twice |
| case_26 | 1 | C — Gemini rate limit (429) |
| case_28 | 1 | C — Gemini rate limit (429) |
| case_29 | 1 | B — Gemini rate limit (429) |
| case_29 | 1 | C — Codex inference failed |
| case_30 | 1 | C — Codex inference failed |
| case_31 | 1 | B — Codex inference failed |
| case_31 | 1 | C — Codex inference failed |
| case_32 | 1 | B — Codex inference failed |
| case_32 | 1 | C — Codex inference failed |
| case_33 | 1 | shared — Codex inference failed |
| case_34 | 1 | shared — Codex inference failed |
| case_35 | 1 | B — Codex inference failed |
| case_35 | 1 | C — Codex inference failed |
| case_36 | 1 | B — Codex inference failed |
| case_50 | 1 | B — Codex inference failed |
| case_50 | 1 | C — Codex inference failed |
| case_533 | 1 | B — Codex inference failed |
| case_533 | 1 | C — Codex inference failed |
| case_63 | 1 | B — Codex inference failed |
| case_636 | 1 | B — Codex inference failed |
| case_636 | 1 | C — Codex inference failed |
| case_75 | 1 | B — Codex inference failed |
| case_82 | 1 | B — Codex inference failed |
| case_82 | 1 | C — Codex inference failed |
| case_85 | 1 | B — Codex inference failed |
| case_85 | 1 | C — Codex inference failed |
| case_89 | 1 | B — Codex inference failed |
| case_89 | 1 | C — Codex inference failed |
