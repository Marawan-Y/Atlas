# Atlas V4.4 | Company universe audit and deduplication

WO-011 · 23 December 2026 · base 6be0644 · draft PR 3

## Decision

Keep all 236,340 active LEIs. No evidence justified collapsing distinct LEIs. The review queue contains 386 unique unordered pairs. Both records are active in 27 pairs. Of these, 11 lack a usable registration key on at least one side and 16 have different registration keys. The first 11 deserve priority for further identity research. No new companies, production updates or live requests were part of the audit.

## Reproduce

Use the initialized Atlas test checkout. Pause other processing for reproducible local signals. Reserve space for the private 170 MiB SQLite output and temporary sorting. From the Atlas root in PowerShell run the following.

```powershell
$run = "output/v44-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
python audit44.py --out $run
if ($LASTEXITCODE -ne 0) { throw 'Audit incomplete. Preserve the folder for inspection.' }
Start-Process (Join-Path $run 'report.html')
```

Every run needs a fresh folder. Only a completed run has summary.json. Preserve partial output after an interruption. No network, credentials, web server, extra Python packages or operator checkpoint are required by the audit.

| Private file | Contents |
|---|---|
| report.html | Expandable comparison of the active pairs, with incomplete keys before distinct keys. No scripts or external requests. |
| review.jsonl | One record per pair with evidence, source part and one-based data record numbers. |
| universe.sqlite | Independent local audit projection, searchable identity groups, relationships and signals. |
| summary.json | Reconciliation counts, exclusions, registration coverage, collisions, review breakdown, time and database size. |

These files contain local data. Do not commit them. The canonical view is an audit output. The production dashboard continues to read the original database.

## Method

The CLI pins the semantic manifest and ordered 59-column header. It checks each part's SHA-256, byte length, row count and shape, requires unique LEIs and UUIDs, checks UUID syntax and records LEI check-digit exceptions. Invalid check digits stay visible for investigation. The active view requires valid check digits and a recognized active registration state. It preserves LAPSED entities with the status exposed for freshness review.

The audit opens the operator database with mode=ro and writes only to a new SQLite file. It reproduces registry.py city and state handling and compares all 17 immutable projection fields by LEI, including UUID, name, locality, source reference and status. A mismatch stops the audit. The signals table keeps observed brands, parent labels, URLs, verification flags and board provenance apart from legal identity. A shared board or domain conveys no legal identity, employment or ownership link.

The identity table preserves every record. The canonical, history and quarantine views partition the projection. Succession preserves explicit one-hop source references even if the successor is missing. It never transfers evidence. Group identifiers in membership are the smallest member LEI for reproducibility only. They are never survivor selections.

The comparison uses authority code + register type + number, court + type + number, and nonempty EUID. Empty fields, zero register numbers and the fallback RA999999 authority are excluded from the corresponding keys. Normalized names retain legal forms. City aliases follow the application. Postal blocks require five digits. Street normalization expands the abbreviation str before a house number. A name plus matching city or postcode, or a strong identifier collision, creates a review pair. Shared addresses or names alone count only as groups. Overlapping signals collapse to one unordered pair. No transitive merges or approximate name matching occur.

## Measurements on the 8 December snapshot

| Check | Result |
|---|---:|
| Reconciled rows / distinct LEIs / distinct UUIDs | 250,100 each |
| Active / ceased / unknown | 236,340 / 13,227 / 533 |
| Distinct registered city labels | 11,641 |
| Usable registration keys, all / active | 213,958 / 201,119 |
| No register number / zero number | 36,141 / 1 |
| Repeated authority keys / repeated court keys | 0 / 0 |
| Nonempty EUIDs / direct parent LEIs / ultimate parent LEIs | 0 / 0 / 0 |
| Normalized name groups / involved records | 2,331 / 5,406 |
| Name + normalized street + postcode groups / records | 292 / 587 |
| Active pairs matching name and street + postcode / other locality | 16 / 11 |
| Pairs with at least one ceased or unknown identity | 359 |
| Distinct LEIs merged / records deleted | 0 / 0 |

The two active breakdowns use different dimensions. Of 16 pairs matching name and postal address, 11 have distinct registration keys and five have incomplete keys. Of the 11 remaining locality pairs, five have distinct keys and six have incomplete keys. Groups overlap across rules. These counts do not estimate the number of duplicate employers.

Source status text identifies 363 DUPLICATE and 170 ANNULLED records. They account for all 533 unknown records. All 117 check-digit exceptions are in the ANNULLED set. No source ID was repaired. The 2,903 successor references resolve to 2,573 active, 259 ceased, one unknown and 70 outside this snapshot. No parent IDs were supplied. Keep succession, parentage and recruiting relationships separate.

## Review and next-source policy

Inspect the two source references, register court, type, number and status history before resolving a pair. With incomplete keys, keep the identities separate until independent evidence establishes a link. Different keys can reflect distinct entities or changes over time. Do not delete, redirect or automatically promote records. No separate commercial directory or expansion source was evaluated here.

Stage future registry updates separately. A source must provide attributable identifiers, permitted reuse, an as-of date and a way to distinguish updates from new entities. Compare by stable ID, retain previous values, isolate conflicts, reconcile counts and review the delta before considering an import. The existing command deliberately refuses a replacement manifest. Website quality requirements in V43_AUDIT.md remain independent.

## Qualification and rollback

Two complete runs matched across all summary fields except duration, with byte-identical review and HTML files. The final run took 28.241 seconds and produced a 178,245,632-byte SQLite file. City, state, status and city-by-status totals matched. Database integrity and foreign-key checks passed. Original inputs, manifest, registry and V4.2 checkpoint hashes stayed unchanged.

The standard suite ran 150 tests, 147 passing and three optional skips. Both population tests passed separately with ATLAS_SCALE=1. The optional native PBF fixture was unavailable. The migration rehearsal preserved seven tables and completed the synthetic 236,340-record join. The dashboard probe passed on a disposable installation. The local report passed offline Chromium checks at 390 and 1,250 pixels. Windows execution remains untested for V4.4.

To roll back, retain private reports separately and use the V4.3.2 checkout at 6be0644. No production migration or database restoration is needed.
