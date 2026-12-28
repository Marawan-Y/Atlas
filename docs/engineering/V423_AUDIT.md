# WO-006 · Operator guide

Keep the Windows console closed and use the existing test worktree. Preserve all pilot inputs, reviews and local history. Stop on any error or unexpected count.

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
$s.redirect_screen | Format-List
if (!(Test-Path output/v42/before-423.sqlite)) { throw 'Backup missing' }
```

The V4.2.2 nine-recheck export should produce 4.2.3, 254 distinct pairs, 268 attempts, 75 selections, zero promotions and zero completed P3 pilot pairs. Six of 25 pending redirects qualify for independent checks. No live request or human decision is required for validation.

## Controls

Run `python benchmark42.py` to open the idle console. Preview a batch to inspect company, domain, rank, signals, origin and hold reason where available. Select individual rows or use **Select top eligible**. The limit defaults to five pairs and accepts 1–50. The limit counts domain pairs. One pair can require several HTTPS requests. **Run selected live** contacts only the selected candidates under the existing network rules. **Recheck live** separately checks one saved pair. Neither runs on startup.

Pause finishes the current pair. Reopen the preview to select pending rows again. The queue of unsaved choices is intentionally temporary. P3 ranks all original pairs by descending pre-request priority with original order breaking ties. Only the first 50 are eligible. Completing one does not admit number 51. Aliases remain gated behind the entire P3 cohort. The remainder requires a separate decision and a future change.

Only matching normalized domain labels on simple two-label destinations can pass redirect screening. Hosting, parking, unsupported subdomains, possible parent or brand links, very short names, unexplained destinations and companies already selected are held. These conservative heuristics may hold real migrations. They cannot establish ownership or validate a parent relationship. A destination still requires its own access policy and independent legal evidence.

Address reviews show the registry address, discrepancy, proof URL and evidence basis. Compare the source before recording a decision. Confirming a discrepancy records the mismatch only. Rejecting the match blocks rechecks of that attempt until the reviewer changes the decision. Deferring reopens review. All actions append to the local audit log. A new attempt requires a fresh review. No action selects a domain, changes the registry or promotes evidence.

A bare Frankfurt court label next to a register entry can be ambiguous. A same-page name and number match with that ambiguity alone goes to court review. An explicit different court or registration remains a conflict. Liquidation language is flagged for review in the ambiguous case. No prior results are silently reclassified.

## Evidence and rollback

Use the prior [test commands](V422_AUDIT.md) and run the current replay with the latest private export.

```powershell
python -m tests.replay422 "$HOME\Downloads\Atlas-V422-diagnostics.json"
python -m unittest tests.test_423 -v
```

The offline reconstruction compared every original selection, check and attempt. The standard tests, both opt-in scale suites, migration rehearsal, original P0 replay and 2,457 simulated policy denials passed. The denial rehearsal directly exercises the worker with mocked transport. Separate tests exercise server limits, forged tokens, stale requests, review persistence and the fixed pilot after restart. A simulated DOM exercised the console against a loopback mock server. Real browser rendering remains unverified. No new live yield measurement is available.

The first populated upgrade creates an integrity-checked backup before adding the review log. For rollback, close the server, privately archive the complete output/v42 directory and use a separate test copy at 22c3ae4 with a copy of before-423.sqlite named progress.sqlite. Preserve the newer log for audit. Never replace the production database.
