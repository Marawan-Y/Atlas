# Atlas V4.3.2 | Reverse legal search and directory comparison

WO-010 · 23 December 2026 · draft PR 3 · base cf4422c

## Result and limits

The Windows V4.3.1 replay reproduced the original notice and directory inputs with one candidate and five holds. This new experiment excluded those first ten missing companies. It selected positions 11 through 20 in frozen missing order. Eight had both a register number and court. The other two received only locality and directory queries. No entity was substituted.

| Query strategy | Queries | Indexed hits screened | Distinct pairs | Standalone candidates | Candidates after reconciliation |
|---|---:|---:|---:|---:|---:|
| Legal name + registration number + court + Impressum | 8 | 27 | 3 | 2 | 2 |
| Legal name + city + Impressum | 10 | 40 | 2 | 0 | 0 |
| Legal name + city + directory terms | 10 | 35 | 2 | 1 | 1 |

All 28 planned responses parsed. The collector measured 50.091 seconds across the calls. The private raw JSONL occupied 288,574 bytes and the projected trial occupied 9,795 bytes. Two preliminary format queries and three secondary corroboration searches are excluded from these measurements. No paid integration or API key was introduced.

All three strategies use one search provider and can surface the same underlying page. Four unique pairs across three entities survived extraction. One indexed legal notice and one published identity page passed screening. Both directory-only alternatives concerned the same entity and stayed held. Three external spot checks supplied supporting information for the two screened domains and left the contested entity unresolved. These follow-ups were performed after selection and supplied no review labels.

Two of ten previously missing companies gained a candidate. The sample is small, sequential and exploratory. The parser and directory list were tuned while examining results. Neither the 20% yield nor the relative query ranking is a population estimate. There were zero direct company checks and zero promotions. Verified coverage and independent precision were not measured by this run. The existing 77 selections remain unchanged. Preserve the original quality gates in [V4.3](V43_AUDIT.md).

## Reproduce the private trial on Windows

Close the verification console. Use the existing frozen installation. Keep the private trial file separate from the source checkout. In PowerShell, from the Atlas root, run the following.

```powershell
$run = "output/v432-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
python benchmark432.py --replay "$HOME/Downloads/Atlas-V4.3.2-Trial.json" --out $run
if ($LASTEXITCODE -ne 0) { throw 'Replay failed' }
Get-Content -Raw "$run/summary.json" | ConvertFrom-Json | Select-Object -ExpandProperty combined
```

The trial file SHA-256 is `aeaf5d5d62c201bb371c144dd3772245d3755664ce991fab1fa0f5be2c220142`. The built-in digest detects accidental changes. It does not authenticate third-party submissions. Use trusted local files. The CLI checks the ordered cohort, fingerprint, post-P3 evidence, identifiers and query plan. The optional --diagnostics argument accepts a full frozen V4.2.3 or V4.2.4 export. The normal route reads SQLite through a disposable copy.

The private replay contains result identifiers, timings, skip counts, redacted source URLs, observed domains and matched or conflicting fields. It omits raw snippets. Replay reruns reconciliation and scoring. Re-extraction requires the original private responses. Source pages and rankings can change.

## Collection boundary

```powershell
python benchmark432.py --plan --out output/v432-plan
```

This creates plan.json without sending queries. The optional collect432.js adapter needs a host supplying the connected public-search function and a private JSONL writer. A standalone Node or Python installation has no built-in access to that connector. The function takes an inspected Atlas plan, a search callback, an append callback, and optionally the IDs already durably written. For a host providing the named callback the integration is as follows.

```js
const collect432 = require('./collect432.js')
await collect432(plan, request => tools.mcp__codex_apps__chat_search_web_run(request),
                 row => appendPrivateLine(JSON.stringify(row)), completedIds)
```

Send only public company queries. Review the generated plan before use. One serial call per job, up to 30 jobs and the first five indexed results per job. Resume only missing IDs after interruption. Never repeat denied jobs automatically. No arbitrary URL fetch, paid fallback, live verification or outbound query from the Python CLI. The collector depends on the connected tool's text format. Unknown result boundaries count as failures. Incomplete and duplicate response lists are rejected. An error or unparsed response marks the trial incomplete and suppresses its yield fraction.

```powershell
python benchmark432.py --responses output/private/responses.jsonl --out output/v432-capture
```

Each JSONL line carries id, status, ms and blocks. Keep these records private. The result folder contains summary.json, candidates.jsonl, reviews.csv and replay.json. Use a fresh output directory each time. The requests field counts requests made by the offline Python run. The search_queries field describes the recorded search plan.

## Evidence and independent review

Each result must support the exact normalized legal name in its own text. The search query, title and other hits cannot supply missing proof. Legal notice paths require a matching full address, LEI or registration and court. A grounding page requires registration and court. Only listed directories can supply external website fields or standalone website lines. A directory host, email suffix or guessed URL cannot identify an employer. Directory-only observations lacking register or LEI support stay held. Address contradictions with otherwise strong identity receive a review flag. Competing domains, shared domains, ambiguous names, historical evidence and operator vetoes remain conservative. The comparison uses the frozen V4.2 baseline. Separate experimental outputs never become a new production baseline.

Review each pair independently using other evidence. Enter 1, 0 or blank in a copy of reviews.csv. Pass that copy via --reviews with the same replay and a fresh output folder. Report screened_review.reviewed alongside screened_review.precision. Its denominator includes reviewed pairs that originally passed screening, including subsequent negatives. The combined reviewed precision includes reviewed holds. Positive labels cannot release holds. No labels means null precision.

## Qualification and rollback

Run python -m unittest discover -s tests -v and node tests/collect432.js. The Python suite passed 135 tests with two opt-in scale tests and one optional native PBF fixture skipped. The collector passed the interruption, resume, error and budget checks. The migration rehearsal preserved seven tables with a synthetic 236,340-row join. Reconstructing the disposable V4.2.4 SQLite checkpoint from the frozen export reproduced the query plan, preprocessed results and identical candidate files on replay. The original registry and checkpoint hashes remained unchanged.

No API, database or production integration changed. Keep private evidence and return to cf4422c to roll back. Stop at this trial until independent review. V4.4 is the next roadmap stage and requires a separate decision.
