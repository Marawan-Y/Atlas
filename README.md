# Atlas | Company Intelligence · System 01

Explore a fixed 8 December 2026 German legal-entity snapshot and enrich active entities without candidate data. The registry is bundled. Four compressed files are the authoritative input. Each installation builds its own SQLite database. No keys, pip packages, CV, external map services or cloud accounts are required.

**Start here** — Open Atlas-Demo.html for an offline preview, then Atlas-Walkthrough.html for the Arabic design and business review. The dashboard itself is in English. Complete data access requires the app.

## V5.4 technical capabilities

Run `python -S capabilities54.py --cache-lock <saved V5.2.1 cache_lock> --out output/v54` from the project root. Open report.html in the new folder. [Operating guide and evidence limits](docs/engineering/V54_AUDIT.md) explain the frozen V5.3 replay, the six evidence levels and the registry comparison. Works offline with Python 3.10+ and the original exports. A technical signal does not establish a vacancy.

## V5.3 organization and activity profiles

Run `python classify53.py --cache-lock <saved V5.2.1 cache_lock> --out output/v53` from the project root. [Private operating guide](docs/engineering/V53_AUDIT.md) covers provisional comparisons, the blind development extension and qualified use of local scores. This stage uses cached traces only, excludes evaluation and held entities, and never promotes classifications.

## V5.2.1 development diagnostics

Run `python benchmark521.py --lock <freeze_sha256> --out output/v521` using the saved V5.2 comparison with MiniLM and E5. Read the [diagnostic guide](docs/engineering/V521_AUDIT.md) before sharing the blind development packet. The original freeze stays intact. No evaluation labels are used.

## V5.2 private industry benchmark

Run `python benchmark52.py --source output/v51 --out output/v52` with the original profile directory. Open report.html. [Benchmark guide](docs/engineering/V52_AUDIT.md) covers the optional local encoders, grouped learning, independent review and frozen evaluation. The base experiment uses the standard library. No model selection or registry writes.

## V5.1 company profiles and features

Run `python profile51.py --baseline output/v50 --out output/v51` with the actual directory of the original unscored assessment. Open report.html in the new folder. The [profile guide](docs/engineering/V51_AUDIT.md) covers traceable evidence, German and English text, blind review and group separation. The command operates offline and never trains a model or updates the registry.

## V5.0 existing data and employer intelligence readiness

Run `python assess50.py --out output/v50` against your initialized local installation. Open the private report.html to inspect site identity, career evidence, processing history and sector coverage. The [assessment guide](docs/engineering/V50_AUDIT.md) describes the review sample and how to compare a local model. No packages, network access, production changes or V4 checkpoint files are required.

## V4.4 company universe audit

Run `python audit44.py --out output/v44` on an initialized installation. Open the private report.html to compare active pairs. The [registry audit guide](docs/engineering/V44_AUDIT.md) covers identity checks, exclusions, review priorities and rollback. This offline command leaves the production database, verification history and website review gates intact.

## V4.3.2 reverse legal search

[Plan or replay the controlled discovery trial](docs/engineering/V432_AUDIT.md). The Python CLI works offline. A separate connected search adapter collected indexed evidence on ten previously missing companies. Two domains passed screening. Two conflicting alternatives remain held. No selections or registry rows changed.

## V4.3.1 regional discovery

[Run the regional benchmark](docs/engineering/V431_AUDIT.md) to compare a permitted Overpass extract against the frozen cohort. The default run is offline. Regional acquisition and company checks are separate operations. The two regional trials yielded no eligible OSM pairs. Company checks require a separate live work order.

## V4.3 source comparison

Use [the offline V4.3 guide](docs/engineering/V43_AUDIT.md) to compare local OpenStreetMap, legal notice and directory observations on the frozen 1,000 entities. The CLI keeps the 77 selections and the original checkpoint intact. Independent review remains open.

## V4.2.4 verification console

With the original test worktree and pilot files, run `python benchmark42.py`. Review the [batch order, evidence rules, tests and rollback](docs/engineering/V42_AUDIT.md). The console opens idle. For the completed P3 pilot, follow the [offline upgrade and review guide](docs/engineering/V424_AUDIT.md). Keep live batches paused. It uses a separate checkpoint and never publishes to the registry.

## Engineering handoff and V4 review

[Engineer brief](docs/engineering/MASTER_PROMPT.md) · [Project knowledge](docs/engineering/PROJECT_KNOWLEDGE.md) · [Work orders](docs/engineering/WORK_ORDERS.md) · [V4 runbook and audit](docs/engineering/V4_AUDIT.md)

V4 and V4.1 are separate evaluation commands. The original dashboard continues to use V3. Keep the original benchmark export before running any refresh.

## V3 · start with a benchmark

[Arabic workflow and audit](docs/V3-AUDIT.md) · [Test record](docs/V3-RESULTS.md) · [Optional files](warehouse/README.md) · [Previous V2 audit](docs/V2-AUDIT.md)

Stop the Windows server in your existing Atlas directory. Keep state/ in place. Allow space for a full database backup, downloads and exports. A fresh copy cannot resume a different installation. The first V3 startup of an existing database takes an integrity-checked SQLite backup under state/before-v3-*.sqlite.

```powershell
git pull --ff-only origin main
if ($LASTEXITCODE -ne 0) { throw "Git update failed" }
python atlas.py init
if ($LASTEXITCODE -ne 0) { throw "Atlas initialization failed" }
python atlas.py serve
```

Open Enrichment → Run full benchmark. The CLI equivalent with the server stopped is `python atlas.py v3-full`. This includes the approximately 1 GB compressed Common Crawl graph plus four other public sources and sample-site checks. Use `python atlas.py v3` to skip downloading the graph. Use `python atlas.py benchmark` for a completely offline run. Read output/benchmark/summary.json, sample.csv and the source errors. A successful command can report unmet targets. External service availability, live coverage and precision are unconfirmed.

| Command after python atlas.py | Scope |
|---|---|
| benchmark | Freeze a repeatable sample once, stage local sources, reconcile conflicts and export. |
| acquire | Also refresh Wikidata, CORDIS, Datenanfragen and ROR, even during a paused V2 run. |
| graph | Also fetch and scan the pinned graph. Keep only matching observed .de domains as leads. |
| pilot | Check current sample proposals on public sites. No publication. |
| targeted | Optional explicit Wikidata search by name, at most 25 missing sample entities per invocation. |
| score | Validate warehouse/reviews.csv and recompute reviewed precision. |
| verify | Explicit registry-wide verification of eligible missing sites. Publishes individually proven results even if aggregate targets are unmet. Review first. |

The full benchmark combines local staging, acquire, graph and pilot. It never calls targeted or verify. A paused queue of unknown domains is expected. V3 leaves those tasks intact instead of sending every name to a shared public search service. Re-run after adding evidence. Read the audit before using legacy maintenance commands.

## Run locally

1. Extract the whole folder to a private, writable local drive. Keep input/, manifest.json and boards.csv together. Use Python 3.10+ and a recent browser. Reserve at least 2 GB for startup and testing, more for full research, histories and exports.
2. On Windows double-click START.cmd. Alternatively run `python atlas.py serve` in this folder. On macOS/Linux use `sh start.sh`. First launch imports and verifies all parts. Keep the terminal open. The default local address is http://127.0.0.1:8787 and you can override it with `python atlas.py serve --port 8890`.
3. Explore is offline. Select München, page through all records and open an entity. Check identity, signals, URLs, source history and last attempt. More filters includes evidence, legal form, operations, parent HQ, research outcome and ATS. Unset filters with Reset. Counts reflect the selected filters. A city narrows the directory while the map and headline metrics retain the wider filter context.
4. Enrichment → Resume known sites drains eligible known URLs using the existing V2 production workflow. Only the explicit Limited name search sends names to Wikidata. Use only permitted sources and review settings.json before running at volume. Set contact to a public contact URL, never a secret. Atlas has no submit, outreach or login feature.
5. Pause drains current tasks after any bulk transaction. Leave the console open until the activity panel acknowledges the pause. Reopen START.cmd and Resume known sites to recover even after power loss. Start only one writer at a time. Export after pausing or finishing. Open output/ locally. CSV files overwrite the previous export per file. Save a separate copy for historical comparisons.
6. On subsequent maintenance runs choose Update due. Retry gaps is a wider, explicit rescan. Initial only targets previously unprocessed active entities. An unfinished production run takes precedence over new legacy maintenance runs. The benchmark and verify run independently. Closing only the browser does not stop the Python process.

## Terminal equivalents

| Command | Effect |
|---|---|
| python atlas.py init | Verify input and build the local registry, no network |
| python atlas.py offline | Process new permitted local files under imports/ without requesting public pages |
| python atlas.py initial | Enqueue the full population and process known sites or resume. BUILD.cmd on Windows |
| python atlas.py due | Refresh bulk sources when due and process due active records |
| python atlas.py retry | Review, unresolved, partial and failed outcomes |
| python atlas.py all | Revisit all active entities after any pending run. Cache and source windows still apply |
| python atlas.py export | Generate companies, facts, evidence, attempts, exceptions CSVs and summary.json |
| python demo.py | Rebuild the portable preview from your current local database |
| python browser_test.py | Exercise the local interface against the installed dataset in a browser |
| python -m unittest discover -s tests -v | Quick offline suite. Use TEST.cmd or set ATLAS_SCALE=1 for the full import, queue and export test |

Run from the root. Use python3 or py -3 where appropriate. Exit 2 indicates pause or source issues on CLI research runs. The dashboard shows recent events, last-run progress and current entity outcomes. Running CLI research separately is visible through persisted counts, but control buttons manage only the dashboard's own worker.

## Limits that matter

This is a local single-user application. No public hosting, access management, distributed scheduling, browser automation, email access, applications or candidate matching. External access and job board availability vary. A full input scan cannot guarantee a complete web profile or universal coverage of German employers. An unknown value is an expected result. The sample cache is empty on installation. This ZIP does not contain a completed internet crawl.

Read docs/V3-AUDIT.md for current behavior, docs/ENGINEERING.md for original architecture and rationale, docs/CONTRACT.md for integrations, docs/AUDIT.md for tests and operating risks, imports/README.md for batch import. Original input license is indicated per row. Keep this bundle private and check source rights before sharing external facts.
