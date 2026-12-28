# WO-004 · V4.2.1 corrections and selective rechecks

22 December 2026 · base cedc39c · draft PR 3. P1 remains on hold pending operator review. No production publication.

## Update the existing test copy

Close the old console. Keep the existing pilot exports, state and output/v42 in the same folder. From PowerShell run the following.

```powershell
Set-Location "$HOME\Desktop\Atlas-V4-Test"
if (!(Test-Path output/v42/progress.sqlite)) { throw "Original P0 checkpoint missing" }
git fetch origin atlas-v4-recovery-discovery
if ($LASTEXITCODE -ne 0) { throw "Fetch failed" }
git merge --ff-only FETCH_HEAD
if ($LASTEXITCODE -ne 0) { throw "Update failed" }
python benchmark42.py
```

Open http://127.0.0.1:8792/ if needed. The console opens idle. Before any new check, expect 36 saved pairs and 62 selected entities, including 60 retained. Stop on any mismatch. An input fingerprint mismatch is a reason to compare the original inputs and vetoes before proceeding. Keep the originals intact.

Use **Review and recheck** to search one domain at a time. Click **Recheck live** beside the desired result. Wait for the attempt count to increase before starting another. Do not select P1 or the separate 60-company Recheck batch. Export Atlas-V421-diagnostics.json after the targeted run.

| Domain | Review question |
|---|---|
| be1eye.de | Do the legal name, registration and Hamburg court agree without a contradictory court flag? |
| unmuessig-timber.com | Does the site still supply the full address, Freiburg court and labelled number together? |
| kaleidoscube.com | Does the trace include the legal note, and does it corroborate the prior selection? |
| merkel-czeschner.de | Does the different corporate form prevent selection? |
| kimmig.ch | Is the unrelated surname still insufficient? |

If all five complete once, expect 41 attempts across 36 pairs and zero P1 checks. Live content and network responses can change. Review evidence rather than enforcing a target success count.

## Decisions and limits

- A court label can include AG or Amtsgericht. A standalone AG next to the register must be distinguished from an AG corporate suffix. A labelled number without a register type needs a matching legal name, court and full address on the same page. Other registration numbers, contradictory courts and differing legal forms hold the match.
- Street abbreviations expand before house numbers. City shortening is limited to the tested Freiburg locality and postcode 79098. A shared postcode or surname alone cannot verify identity. The parser still depends on static visible text and checks one same-host legal notice.
- Failed checks count latest failed pairs. Companies affected counts their distinct LEIs. Unresolved checked companies lack a selected domain. A primary error is an entity-level status, so a failed pair with a separate redirect lead can appear under lead. The original P0 had 18 failures, 18 affected companies, 34 unresolved checked companies and 16 primary errors. Seventeen failures ended at robots, one hit the homepage response cap. The cap, certificate verification and access controls remain in effect.
- Recheck requests identify a saved pair by revision token. No client-supplied URL is accepted. Vetoes and access restrictions remain enforced. The previous token expires after a successful save. A transport failure cannot erase prior evidence. A subsequent conflicting identity prevents selection. The dashboard shows latest outcomes, and the diagnostic export includes prior attempts under ranked options in history.
- On upgrade, the console backs up a populated legacy checkpoint once to output/v42/before-421.sqlite, checks its integrity and leaves the original checks table intact. New writes append to attempts421, replayed in order. Never run old and new consoles against the same checkpoint. To roll back, stop the console, archive the entire output/v42 privately and use a separate checkout at cedc39c with a copy of the pre-upgrade backup as output/v42/progress.sqlite. Changes made after the backup remain in the archive only.

## Verification record

- Python offline suite ran 88 tests. 86 passed and the two opt-in scale tests were skipped. The separate migration rehearsal matched seven tables and staged 236,340 synthetic links.
- The full denial rehearsal produced 2,457 policy denials with zero page requests and zero promotions. The old and new interfaces passed desktop and mobile Qt WebEngine checks. The new console exercised pause, resume, filtering, one-pair retry and export with simulated transport.
- A temporary V4.2 checkpoint reconstructed from the P0 export reproduced the original counts and survived five mocked rechecks plus restart. All 36 original records were preserved. Neither the actual Windows checkpoint nor a new live site check was available here.

```powershell
python -m unittest discover -s tests -v
python -m tests.rehearsal
python -m tests.replay42
python -m tests.replay421 "$HOME\Downloads\Atlas-V42-diagnostics.json"
python browser_test.py
python -m tests.browser42 "C:\Program Files\Google\Chrome\Application\chrome.exe"
```

Replay scripts require the original pilot inputs. The last replay expects the original P0-only export. Keep these files private.
