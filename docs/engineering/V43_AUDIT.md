# Atlas V4.3 | Offline source comparison

WO-008 | 22 December 2026 | draft PR 3 | base 3779475

## Run the comparison

Use the original test worktree with its frozen registry, V3 benchmark, V4 live report, V4.1 graph and completed V4.2.4 checkpoint. Close the verification console before comparing results. Keep inputs in a private folder separate from the V3 warehouse so legacy commands cannot import the trial by accident.

The private trial bundle contains two input CSVs. Extract it under output/v43-input. From the Atlas root run the following in PowerShell.

```powershell
$trial = Join-Path 'output' ('v43-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
python benchmark43.py --notice output/v43-input/notices.csv --directory output/v43-input/directory.csv --out $trial
if ($LASTEXITCODE -ne 0) { throw 'Comparison failed' }
Get-Content -Raw (Join-Path $trial 'summary.json') | ConvertFrom-Json | Select-Object -ExpandProperty combined
```

The default reader takes a read-only SQLite snapshot and performs any legacy initialization in a temporary directory. Alternatively use `--diagnostics PATH` with the full post-P3 export from 4.2.3 or 4.2.4. The summary printed by --offline lacks the detailed histories needed here. Both paths check the ordered cohort, fingerprint, selections, confidence, historical attempts and exact set of 310 checks. Never edit a report to get around a mismatch. Preserve newer checkpoints separately.

Outputs use a fresh directory. Review candidates.jsonl locally for individual URLs, matched fields, conflicts and prior selections. summary.json contains aggregate counts and is written last. Inputs, generated reports and all operator state stay private. No company request, automatic source download, registry mutation, promotion, alias expansion or P3 retry occurs.

## Local adapters

Use at least one of the following options. CSV inputs accept UTF-8 with optional BOM, comma, tab or semicolon delimiters and optional gzip compression. Use plain data, no formulas, credentials or sensitive query parameters.

| Option | Format |
|---|---|
| --notice | Legal notice CSV with url,name,reg_no,court,street,postcode,city. Each row describes the operator on one observed HTTPS notice. Omit unknown values. |
| --directory | CSV with name,city,postcode,website,source. Optional lei and country. The source must be a traceable HTTPS evidence page. Use one directory batch per run for individual publisher comparisons. |
| --osm | German .osm.csv or .osm.csv.gz with @type,@id,official_name,name,addr:city,addr:postcode,addr:country,website,contact:website. Alternatively supply a local .osm.pbf with optional Python osmium 4.x installed. |
| --reviews | Optional CSV with lei,domain,correct, one independent judgement per observed pair. Use 1 for correct, 0 for wrong and blank for undecided. A positive label cannot promote a domain. |
| --effort | Optional CSV with source,requests,policy_failures,seconds,cost_eur for independently recorded acquisition effort. Use osm, notice or directory as the source. Unknown acquisition costs remain null. |

For a permitted Geofabrik extract see [Germany](https://download.geofabrik.de/europe/germany/) and [Pyosmium](https://docs.osmcode.org/pyosmium/latest/reference/File-Processing/). © OpenStreetMap contributors. Preserve [ODbL attribution and licensing](https://www.openstreetmap.org/copyright). Start with a regional extract if storage is constrained. A regional comparison needs its own geographic denominator. Do not extrapolate its hit rate nationwide.

```powershell
python benchmark43.py --osm output/v43-input/region.osm.pbf --out output/v43-region
```

## Interpretation

An exact normalized legal name joins against the whole registry. Location, supplied LEI, address, court and registration discrepancies constrain the join. The notice rule requires the full address or registration plus court on one row. Known domains, competing or shared domains, existing selections, negative labels, prior legal conflicts and ambiguous identities are held. These conservative rules may hold legitimate aliases and suppress matches involving changed addresses.

The source rows count observations, including separate website tags. Deduplication preserves distinct evidence URLs. Each source reports its standalone candidates and the subset surviving all sources together. Overlap counts both entities and exact LEI/domain pairs. Previously missing includes held observations. Reviewed precision is correct divided by reviewed pairs, conditional on the supplied labels. It remains null without reviews. Historical V3 source metrics and V4.2 check verdicts are separate from new measurements. Processing time excludes common baseline loading and source acquisition.

## Qualification and decision

The operator confirmed the 4.2.4 checkpoint, 310 pairs, 325 attempts, 77 selections, 50 completed pilot checks, zero promotions and backup existence. Offline reconstruction passed with both the exported diagnostic and disposable SQLite paths. File hashes for the local registry and original checkpoint were unchanged. The standard suite ran 117 tests with 115 passing and two optional scale tests skipped. The separate migration rehearsal passed on seven tables with a synthetic 236,340-row join. The simulated console test passed. Native PBF ingestion and real OSM yield remain untested.

A limited public-index feasibility check used the first ten missing entities in frozen order. Five attributable notices plus two targeted directory cross-checks yielded six unique pairs covering five missing entities. One pair survived the combined screen. Five were held. The directory observations were selected follow-ups, so their rates cannot be directly compared with notice search rates. No live verification or reviewed precision measurement occurred.

Before expanding discovery, compare independent permitted sources on the same cohort. Retain the existing project gates of 60% candidate discovery, three qualifying sources, all candidates checked, at least 100 verified, every verification independently reviewed and at least 95% reviewed precision. The feasibility trial cannot satisfy these gates. Keep V4.4 and production integration pending. The Common Crawl URL Index remains experimental.

For rollback use the V4.2.4 checkout at 3779475 and preserve V4.3 results separately. No database restoration or migration is required.
