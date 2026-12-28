# Atlas V4.3.1 | Regional OSM and legal evidence

WO-009 · 22 December 2026 · base 0d5b97c · draft PR 3

## Decision

Keep the original 1,000 entities and 77 selections. Regional OSM produced no candidates eligible for further checks. A single operator observation had conflicting locality. The directory inputs were targeted follow-ups to the initial notice trial. These samples cannot establish nationwide coverage or independent precision. The [V4.3 gates](V43_AUDIT.md) remain open. No live company batch or production change is authorized by this work order.

## Reproduce

Close the V4.2 console. Use the existing test checkout with the completed checkpoint. Keep the inputs and results private. Start with the original offline comparison in PowerShell.

```powershell
$run = Get-Date -Format 'yyyyMMdd-HHmmss'
python benchmark431.py --notice output/v43-input/notices.csv --directory output/v43-input/directory.csv --out "output/v431-trial-$run"
if ($LASTEXITCODE -ne 0) { throw 'Comparison failed' }
```

The following separate command requests one public OSM region if no completed cache exists. It sends a fixed administrative area query with no employer names or identifiers. It makes no company requests.

```powershell
python benchmark431.py --fetch --region berlin --out "output/v431-berlin-$run"
if ($LASTEXITCODE -ne 0) { throw 'Inspect the regional acquisition before retrying' }
```

Supported regions are berlin, bremen and hamburg. The [Overpass API](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) query selects website and contact:website tags. The client uses public HTTPS, an API host allowlist, a 60-second server query timeout and a 50 MB response limit. The downloader rejects error pages, partial results, duplicate objects, unexpected area IDs and missing or inconsistent final counts. It records the upstream timestamp, SHA-256, elapsed seconds, response size, request count and direct service cost. An older upstream snapshot may predate the registry. Inspect the receipt before interpreting freshness.

Completed extracts are cached under output/v431/osm/REGION. Reuse verifies the URL and local checksum. Inspect a failed acquisition locally and archive its entire regional folder before a deliberate retry. Preserve prior snapshots when refreshing. No automatic provider fallback occurs. Respect [OSM attribution and ODbL](https://www.openstreetmap.org/copyright). © OpenStreetMap contributors. Treat all downloaded values as untrusted data.

For offline replay use a fresh output directory and replace --fetch with --osm output/v431/osm/berlin/berlin.osm.csv.gz. When using a local source, --region is the operator's declaration of the extract boundary. The original [V4.3 file formats](V43_AUDIT.md) remain available, including optional local PBF. Only V4.3.1 checks distinct operator names as additional held evidence. A regional denominator uses the registered state. Companies registered elsewhere appear separately.

## Interpreting results

- summary.json is written last. Per-source rows count website and name observations. One object can produce several rows. Compare standalone counts with counts after reconciliation. The output separates requests in this invocation from historical legal checks attributed to matching pairs. Never sum overlapping source checks. Local input size and processing seconds exclude the remote download. Unknown manual acquisition effort stays null unless supplied through --effort on a local replay.
- candidates.jsonl records proof, vetoes and reasons. Conflicting addresses with a matching name, registration and court remain held for review. Multiple proposed domains stay held. No inferred move, alias or group relationship is treated as proof.
- Use a copy of reviews.csv for independent adjudication. Enter 1 for correct, 0 for wrong or leave blank. Supply the complete relevant file via --reviews on subsequent comparisons. A negative label blocks that pair in the run. Verified precision uses only reviewed verified pairs, including incorrect ones. No denominator yields null. No label promotes a domain.
- checks.jsonl contains only this run's new checks. A separate live order would require the current SQLite checkpoint, identical local sources and review inputs, a reviewed preview.queue, --confirm with its exact digest and --live-limit within the queue. Neither --fetch nor --diagnostics is accepted during live checks. Only previously missing, unheld pairs are eligible. The first five domain reservations across runs exhaust the local budget. Preserve output/v431/legal, including interrupted claims. Never delete claims to retry or bypass a denial.
- The verifier follows permitted homepage, contact and legal notice links under the existing public-address, HTTPS, robots, pacing, redirect and timeout rules. It does not discover arbitrary sites through a search engine. A check can substantiate an observed domain. It contributes no independent discovery count.

## Measurements

Public API responses were retrieved through the workspace HTTPS transport and processed locally. The development client's direct DNS path was unavailable here. A recorded Berlin response also passed through the downloader with simulated transport. No end-to-end Windows download was tested.

| Extract | OSM snapshot UTC | Objects | Response bytes | CSV.gz bytes | Download s | Screen s | Regional matches / cohort | Previously missing in region |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Berlin, overpass-api.de | 2026-12-22 18:23 | 50,622 | 28,418,384 | 1,376,830 | 89.66 | 1.0684 | 0 / 57 | 25 |
| Bremen, Private.coffee | 2026-05-31 22:37 | 8,606 | 4,424,026 | 224,772 | 13.38 | 0.1465 | 0 / 8 | 2 |

The two successful public extracts incurred €0 direct service fees. Times exclude unsuccessful requests. The [Private.coffee instance](https://overpass.private.coffee/) returned server errors for Berlin and Hamburg. Hamburg also returned HTTP 502 on the primary API and remains unmeasured. The Bremen operator observation was outside the region, held and excluded from the regional matches.

Separate local runs yielded two candidates and three holds from five notices, and two candidates from two directory observations. Combined with Bremen, seven distinct pairs yielded one candidate and six holds. Reasons comprised two competing domains, one possible address change, one operator observation and two other holds. No company requests, independent labels or promotions occurred.

## Qualification and rollback

With optional osmium 4.4.0 installed, 127 tests passed and two opt-in scale tests were skipped. Native PBF ingestion used a generated fixture. The migration rehearsal preserved seven tables and completed the 236,340-row synthetic join. Post-P3 diagnostics and a disposable SQLite replay preserved 310 checks, 325 attempts, 77 selections, 50 completed pilot checks and zero promotions. Reuse of the recorded Berlin response, cache replay and a simulated HTTP 403 passed together. Original database and checkpoint hashes were unchanged.

For rollback use the V4.3 development checkout at 0d5b97c. Preserve private outputs and reservations. No schema or registry restoration is needed.
