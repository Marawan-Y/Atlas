# WO-005 · Review the existing checkpoint offline

Use the original test worktree with the console closed. Keep all private inputs and exports local. Stop if the checkpoint is missing, the branch has diverged or the fingerprint differs.

```powershell
Set-Location "$HOME\Desktop\Atlas-V4-Test"
if (!(Test-Path output/v42/progress.sqlite)) { throw "Missing checkpoint" }
git fetch origin atlas-v4-recovery-discovery
if ($LASTEXITCODE -ne 0) { throw "Fetch failed" }
git merge --ff-only FETCH_HEAD
if ($LASTEXITCODE -ne 0) { throw "Update failed" }
$raw = python benchmark42.py --offline
if ($LASTEXITCODE -ne 0) { throw "Offline check failed" }
$status = $raw | ConvertFrom-Json
$status | Select-Object version,checked,attempts,verified,promoted,issues
```

Expect 4.2.2, 254 distinct pairs, 259 attempts, 74 selections and zero promotions for the unchanged P2 export. Keep the console idle. The first upgrade of a populated checkpoint creates an integrity-checked before-422.sqlite beside progress.sqlite. The frozen batch membership, fingerprint and ordered attempts421 log stay compatible. To roll back, stop the console, archive output/v42 privately and use the prior reviewed code with a separate copy of the pre-upgrade backup as progress.sqlite. Never overwrite the current log.

## Decision rules

- Only evidence on one page establishes identity. Explicit court variants include Berlin-Charlottenburg and Frankfurt am Main. A differing register, court, legal form, LEI or parent still blocks selection. Strong identity with an address discrepancy goes to review. A linked contact or about page may lead to one legal notice on the allowed hosts. Every request retains the existing HTTPS, robots, pacing and time limits.
- A reset or disconnect allows one additional paced attempt per check. Denials and rate restrictions remain ineligible. Transient errors can be filtered for individual rechecks. Off-host redirects remain independent candidates.
- The legacy conflict count includes discovery ambiguity. The issues field separates ambiguous candidates, legal conflicts, multiple proven domains and address reviews. Multiple proven domains remain unselected. The source yield denominator counts distinct checked pairs including failures, with the latest result per pair.
- Acronym priority affects pending order and review order only. Short, numeric or shared labels receive penalties. German suffix and matching company, city or industry tokens may increase priority. Most pilot acronyms carry little contextual information. Observed page signals adjust review order only after a check. Possible parking or another operator lowers priority. No heuristic can establish a legal match.

## Reproduction

Run these commands from the test checkout. The replays use private pilot inputs and temporary databases. Transport is mocked. The P2 replay reconstructs the exported history and compares each selection, candidate and attempt. It cannot certify the operator's physical SQLite file.

```powershell
python -m unittest discover -s tests -v
$env:ATLAS_SCALE = "1"
python -m unittest tests.test_scale tests.test_v3.Scale -v
python -m tests.rehearsal
python -m tests.replay42
python -m tests.replay421 "$HOME\Downloads\Atlas-V42-diagnostics.json"
python -m tests.replay422 "$HOME\Downloads\Atlas-V421-diagnostics (3).json"
python -m tests.browser42 "C:\Program Files\Google\Chrome\Application\chrome.exe"
```

Offline replay preserved all 74 selections. The 397 previously grouped conflicts split into 383 ambiguous cases and 14 companies with conflicting evidence. JavaScript controls passed a simulated DOM check against the mock server. Real browser layout remains unverified in this environment. No live recovery, precision increase or production publication is claimed.
