# V4 and V4.1 · operator runbook and audit

These commands evaluate the original 21 December 2026 pilot. V4 measures identity checks on a fixed cohort. V4.1 investigates additional leads. Neither writes to the production registry or invokes verify. Use Python 3.10+ in the Atlas root. Source-only contributors can run the offline suite without operator files.

## Protect the baseline

Stop the server and all writers. Keep the original three exports together. Check that the private backup destination has room for state, the graph and exports. The following PowerShell commands create a separate backup with a fresh name and verify its database. Stop on any error.

```powershell
$ErrorActionPreference = 'Stop'
$backup = Join-Path (Split-Path (Get-Location).Path -Parent) ("Atlas_Backup_" + (Get-Date -Format yyyyMMdd_HHmmss))
New-Item -ItemType Directory -Path $backup | Out-Null
Copy-Item state,output,warehouse,imports,settings.json -Destination $backup -Recurse
python -c "import sqlite3,sys,pathlib; db=sqlite3.connect(pathlib.Path(sys.argv[1]).as_uri()+'?mode=ro',uri=True); print(db.execute('pragma integrity_check').fetchall())" "$backup/state/atlas.db"
```

Proceed only with a single ok result. In the same terminal, use the copied database and original pilot export. If the three files were archived elsewhere, set $pilot to their folder. The original checks.csv should contain exactly 144 pilot checks. An export after additional pilots may fail validation. Do not edit the digest or filter the data to get past the guard. If later operator reviews exist, reconcile any vetoes before probing.

```powershell
$pilot = "$backup/output/benchmark"
$db = "$backup/state/atlas.db"
python v4.py $pilot --db $db --out output/v4-offline
python discovery.py $pilot --db $db --out output/v41-baseline
```

Read offline.json and offline.jsonl. Null V4 metrics mean no new measurements. Inspect summary.json and ranked.jsonl for V4.1. Use a fresh output directory for each rerun. A partial JSONL after interruption cannot establish completion.

## Controlled evaluation

Run the following separately on an authorized installation with external access and an appropriate public contact in settings.json. This sends public requests to the candidate sites. The V4 command checks identity on the homepage and first eligible linked legal notice. The original V3 inspector also performed broader research. Differences can reflect changed sites, probe scope and time as well as network recovery.

```powershell
python v4.py $pilot --db $db --live --out output/v4-comparison
```

Compare live.json with the 144 live.jsonl records. Check every transition away from verified and every new verification against its proof URL. A canonical recovery means that an alternate host responded. Identity requires separate evidence. Review 403, 429 and explicit robots denials separately. Never bypass these responses or turn off certificate checks. Retain reports locally.

For V4.1, point to the existing V3 graph. An optional permitted CSV can supplement it. Omit either flag to isolate a source.

```powershell
$graph = "$backup/state/cc-main-2026-sep-oct-nov-domain-vertices.txt.gz"
python discovery.py $pilot --db $db --graph $graph --out output/v41-graph
python discovery.py $pilot --db $db --graph $graph --evidence warehouse/imprints.csv --out output/v41-combined
```

The UTF-8 evidence header is `url,name,reg_no,court,street,postcode,city,brand,parent,careers_url`. Supply the observed HTTPS notice URL and legal name. Leave unknown fields blank. Use only permitted corporate evidence. A reverse lookup joins local observations against sample entities. It requires a licensed or otherwise permitted collection of notices with source URLs. Its yield at scale is unknown. The graph reader handles observed second-level names under de, com, net, org, eu, io, ai, at, ch, info and tech. It does not generate domains.

Scores prioritize review. They are heuristic and uncalibrated. A name match adds a basis for inspection, registration together with court and a complete address strengthen it. Conflicting fields, parent-only evidence and vetoes block a lead. The graph can expose collisions within the sample only. An employer link still requires human confirmation of the hiring entity and any vacancies. Keep the existing 13 conflicts unresolved until the competing evidence is available.

## Evidence and decision · 21 December 2026

Offline replay reproduced all 144 V3 pairs against the 1,000-row ordered digest. There were 32 verified and 17 unproven. The 95 errors break down as follows.

| Recorded cause | Count |
|---|---:|
| Robots unavailable or denied, indistinguishable in V3 | 50 |
| Explicit robots denial / HTML returned as policy | 3 / 2 |
| TLS handshake / hostname / SNI / self-signed / version | 15 / 6 / 3 / 1 / 1 |
| DNS / timeout / refused | 5 / 3 / 2 |
| HTTP forbidden / server error / invalid HTTPS URL | 2 / 1 / 1 |

The direct company network and operator graph were unavailable here. No live improvement, reviewed precision or new discovery yield is established. Keep operational acceptance open.

### Software qualification

- `python -m unittest discover -s tests -v` ran 65 tests. 63 passed, including 11 V4 tests. Two opt-in scale tests were skipped.
- `python -m tests.rehearsal` passed separately. The disposable backup and seven tables matched, including 230,667 queued tasks. A synthetic join staged 236,340 records and passed integrity and foreign-key checks.
- The four manifest digests matched. A fresh local registry initialized successfully. A simulated HTTP 403 at every policy endpoint produced 144 errors, zero page requests and an unchanged database checksum. This tested denial handling only.
- V4.1 without additional sources retained 843 missing, 144 for review and 13 conflicts. Synthetic graph and imprint inputs exercised the ranking path. The new_leads count includes previously missing entities with at least one positive score. unique_uncontested_new further requires a single option. Neither metric measures precision.
- Windows commands have not been tested on Windows. The original operator database remains on the operator's machine. No operator data or generated output belongs in the PR.

## Rollback

Stop the experimental commands and retain reports separately. Return to the previous reviewed source revision in a clean checkout. The experiments require no schema rollback. If unrelated production changes occurred, test the intact backup in an isolated installation first. Never combine database and WAL files from different copies. Restore only with the operator's approval.
