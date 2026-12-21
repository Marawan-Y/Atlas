# WO-003 · V4.2 verification console

## Start with the existing Windows test worktree

Stop other Atlas writers and keep the original V3 installation and the pilot ZIP intact. Use the existing Atlas-V4-Test worktree with its original state/atlas.db, settings.json, output/benchmark/{sample.csv,checks.csv,summary.json}, output/v4-live/live.jsonl and output/v41-graph/ranked.jsonl. Copy any later operator vetoes into warehouse/reviews.csv using the V3 columns before launch. The console reads the snapshot and negative labels at startup. Restart after any change. Never mix independent pilot runs.

```powershell
Set-Location "$HOME\Desktop\Atlas-V4-Test"
git fetch origin atlas-v4-recovery-discovery
if ($LASTEXITCODE -ne 0) { throw "Fetch failed" }
git merge --ff-only FETCH_HEAD
if ($LASTEXITCODE -ne 0) { throw "Update failed" }
python benchmark42.py
```

Open http://127.0.0.1:8792/ if the browser does not open. Startup reads four registry files, validates the exact December pilot and restores the local checkpoint. It does not download the graph. Use `python benchmark42.py --offline` to validate and print the dashboard totals only. A different pilot requires an independently reviewed input fingerprint and baseline. Do not edit the digest to bypass validation.

## What to run

The console opens idle. Start live sends public HTTPS requests for the chosen batch. Set an appropriate public contact in settings.json. Keep the terminal open. Run P0 first, export diagnostics and inspect matches before expanding. Recheck and Redirects are independent. Each start processes one batch only.

| Batch | Companies | Initial pairs | Evidence |
|---|---:|---:|---|
| P0 | 36 | 36 | Single name match |
| P1 | 59 | 178 | Highest scoring names among multiple options |
| P2 | 40 | 40 | Single acronym |
| P3 | 280 | 2,046 | Competing acronyms |
| Aliases | Included above | 84 | Optional weaker acronyms from P1, after P3 |
| Recheck | 60 | 60 | Prior V4 selections under stricter rules |
| Redirects | 13 | 13 | 11 usable robots destinations and two page redirects |

The first four cohorts cover 415 distinct entities. Aliases complete the 2,384 positive pairs. Two additional robots redirects had no usable HTTPS destination. Retain the errors. Newly observed off-host destinations enter a separate queue. Each destination is evaluated from its HTTPS root with its own policy. A second external hop from that queue is evidence only. Denied pages are never requested as a workaround. A redirect never grants identity.

Pause drains the current pair. Resume the batch from the console after pausing or reopening. Saved checks are committed individually to output/v42/progress.sqlite. An interrupted, uncommitted pair may repeat. Run one console per folder. ETA is the mean completed duration in the active batch times pairs remaining. No ETA is available before its first result. Export diagnostics downloads a private JSON snapshot with status, queue counts, source results, ranked alternatives, old proofs, redirect destinations, new traces and evidence. Keep it out of Git.

## Reading the results

V3 had 32 verified and V4 had 60 of 144. V4.1 gave 148 single options, 431 conflicts and 421 missing. Its 579 entities with options or conflicts cannot be counted as verified. V4.2 ranks retained proof ahead of weak alternatives. Retained means only V4 proof exists or the new run failed to establish a stronger result. Selected combines retained and newly verified unique selections. Only V4.2 verified counts current strong selections. A company with any failed check can also have another successful domain. Source totals count domain checks, including more than one per company.

The verifier reads static HTML and at most one eligible linked legal notice. Exact legal name plus LEI, registration and court, or full address must appear together. A linked notice takes precedence. Detected competing identifiers, parent evidence, differing courts and certain address or form mismatches hold the pair. Operator vetoes exclude pairs. Two strongly supported domains remain unresolved. These conservative heuristics may miss variant spellings, court abbreviations, complex group pages or JavaScript content. Review both new and lost selections manually. No production promotion, employer inference or measured human precision follows from this console.

## Qualification

- Fast suite passed 76 tests with two opt-in tests skipped. Both population tests passed separately with ATLAS_SCALE=1. The disposable migration rehearsal matched seven production tables, preserved 230,667 queued tasks and staged 236,340 synthetic links.
- The private replay restored the V4 domain to first place in all 15 prior ranking regressions and retained 25 alternative sets among 60 prior selections. A forced HTTP 403 at robots policy lookup produced 2,457 errors, no page requests and no publications. This is a fault test. No new live verification rate was measured.
- Qt WebEngine 5.15.2 ran the old dashboard smoke test and V4.2 controls at 1390 and 390 px. The latter used a simulated worker for pause, resume, priority gating and diagnostic export. Native Windows and real website behavior remain open.

```powershell
python -m unittest discover -s tests -v
$env:ATLAS_SCALE = "1"
python -m unittest tests.test_scale tests.test_v3.Scale
Remove-Item Env:ATLAS_SCALE
python -m tests.rehearsal
python browser_test.py
python -m tests.browser42 "C:\Program Files\Google\Chrome\Application\chrome.exe"
python -m tests.replay42
```

The last command needs the original operator exports and unchanged veto set. The fixture and browser tests do not need them. To roll back, pause, stop the console, archive output/v42 privately and use the previous reviewed checkout. No production schema migration is required. A changed input or veto set requires a fresh checkpoint directory.
