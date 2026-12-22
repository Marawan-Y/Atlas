# WO-007 · Verification review and pilot closure

## Evidence and decision · 22 December 2026

The two V4.2.3 diagnostics have identical frozen sample digests and plan fingerprints. The six independently checked redirects added two selections. The first 50 ranked P3 pairs then completed across 45 entities, adding no verified matches.

| P3 verdict | Pairs |
|---|---:|
| Verified | 0 |
| Error | 31 |
| Conflict | 9 |
| Unproven | 10 |

30 of the 31 errors occurred during robots policy retrieval; one occurred at the imprint. Network errors do not establish that the domain is wrong, and conflicts are not independently reviewed false matches. The top-50 cohort is a deterministic pilot, not a random sample. It cannot establish the true precision of all 2,046 candidates. Across P2 and P3, zero of 90 acronym pairs verified. The observed low yield does not justify spending more requests on acronym-only candidates. Hold the remaining 1,996 P3 pairs and the 84 secondary aliases.

The latest checkpoint is 310 checked pairs, 325 attempts, 77 selected companies (60 retained, 17 newly verified), four review pairs across three companies and zero promotions. The operator export contains structured evidence signals, not complete page content, so it cannot establish a parser defect for every conflict or inaccessible site. No parser thresholds, traffic rules, candidate scores or historical verdicts change here.

## Correction

The court-ambiguity review could not be annotated in V4.2.3; its review token was address-only. V4.2.4 admits both review categories with distinct allowed actions. For an address case, show the registry address and discrepancy page(s) separately from the identity proof URL. For a court case, show registry court and number. Confirmed ambiguity, confirmed discrepancy, defer and reject-match annotations remain non-publishing; the first two are category-specific. A rejected review blocks a recheck just as before. No human annotation selects a domain.

The P3 ETA is now calculated only against the admitted 50-pair cohort, not the held backlog. The additive pilot summary reports cohort size, completion, held count and current verdicts. The original total and completed pair counters remain unchanged. No token is issued for rank 51 or beyond. Aliases remain locked.

## Operator upgrade · no live requests

Close the existing verification console. Preserve the private worktree and checkpoint. Run in PowerShell:

```powershell
$ErrorActionPreference = 'Stop'
Set-Location "$HOME\Desktop\Atlas-V4-Test"
if (!(Test-Path output/v42/progress.sqlite)) { throw 'Checkpoint missing' }
git fetch origin atlas-v4-recovery-discovery
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
git merge --ff-only FETCH_HEAD
if ($LASTEXITCODE -ne 0) { throw 'Update failed' }
$raw = python benchmark42.py --offline
if ($LASTEXITCODE -ne 0) { throw 'Validation failed' }
$s = ($raw -join "`n") | ConvertFrom-Json
$s | Select-Object version,checked,attempts,verified,promoted,pilot_done
$s.pilot | ConvertTo-Json -Depth 4
if (!(Test-Path output/v42/before-424.sqlite)) { throw 'Backup missing' }
```

Expected: version 4.2.4, 310 pairs, 325 attempts, 77 selections, zero promotions, complete 50/50 pilot, 1,996 held and ETA zero if no other work was performed after the supplied export. The four cases should appear under Identity reviews. Opening the console is idle; do not start a batch.

## Tests and rollback

```
python -m unittest discover -s tests -v
python -m tests.replay423 "<private diagnostics export>"
node tests/console424.js
```

The V4.2.3 export replay reconstructs the recorded attempts in a temporary directory, compares selected domains, evidence histories, aggregate verdicts, reviews, and fingerprint, and tests the backup integrity. It is an offline preservation test, not a new verification measurement. The 107-test standard run passed 105 tests with two opt-in scale tests skipped; the P2 and P3 export replays passed. The simulated DOM test passed the completed pilot, held aliases and category-specific review interaction. JavaScript syntax checked. The loopback real-browser smoke test could not run because the Chromium binary is absent in this environment. Windows operator validation remains outstanding.

For rollback, close the server, archive the complete output/v42 directory privately and use a separate test checkout at 36d1ec7 with an isolated copy of before-424.sqlite named progress.sqlite. Keep the newer log for audit. No production restore is needed.

## Next stage · V4.3

Compare independent, permitted discovery sources on the same 1,000 entities: source provenance, incremental unique coverage, overlap, legal identity quality, reviewed precision, policy failures, cost and elapsed effort. Retain the graph as a baseline, not a universal discovery mechanism. Do not acquire sources at population scale or couple this work to employer ranking or job-board monitoring. The next work order must specify source availability and acceptance thresholds before live evaluation.
