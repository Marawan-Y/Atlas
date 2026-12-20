> **V2** — [Arabic upgrade walkthrough, decision log and acceptance limits](docs/V2-AUDIT.md) · [Test evidence](docs/V2-RESULTS.txt). Use the existing installation. Run `python atlas.py init` with the server stopped before resuming. New command `python atlas.py gaps` reviews missing fields after any open run. The original HTML walkthrough describes V1.

# Atlas | Company Intelligence · System 01

Explore a fixed 8 December 2026 German legal-entity snapshot and enrich active entities without candidate data. The registry is bundled. Four compressed files are the authoritative input. Each installation builds its own SQLite database. No keys, pip packages, CV, external map services or cloud accounts are required.

**Start here** — Open Atlas-Demo.html for an offline preview, then Atlas-Walkthrough.html for the Arabic design and business review. The dashboard itself is in English. Complete data access requires the app.

## Run locally

1. Extract the whole folder to a private, writable local drive. Keep input/, manifest.json and boards.csv together. Use Python 3.10+ and a recent browser. Reserve at least 2 GB for startup and testing, more for full research, histories and exports.
2. On Windows double-click START.cmd. Alternatively run `python atlas.py serve` in this folder. On macOS/Linux use `sh start.sh`. First launch imports and verifies all parts. Keep the terminal open. The default local address is http://127.0.0.1:8787 and you can override it with `python atlas.py serve --port 8890`.
3. Explore is offline. Select München, page through all records and open an entity. Check identity, signals, URLs, source history and last attempt. More filters includes evidence, legal form, operations, parent HQ, research outcome and ATS. Unset filters with Reset. Counts reflect the selected filters. A city narrows the directory while the map and headline metrics retain the wider filter context.
4. To enrich, open Enrichment → Start / resume full research. This starts external GET requests and can send legal names to Wikidata. Use only permitted sources and review settings.json before running at volume. Set contact to a public contact URL, never a secret. Atlas has no submit, outreach or login feature.
5. Pause drains current tasks after any bulk transaction. Leave the console open until the activity panel acknowledges the pause. Reopen START.cmd and Start / resume to recover even after power loss. Start only one writer at a time. Export after pausing or finishing. Open output/ locally. CSV files overwrite the previous export per file. Save a separate copy for historical comparisons.
6. On subsequent maintenance runs choose Update due. Retry gaps is a wider, explicit rescan. Initial only targets previously unprocessed active entities. An unfinished run takes precedence over all new research modes. Closing only the browser does not stop the Python process.

## Terminal equivalents

| Command | Effect |
|---|---|
| python atlas.py init | Verify input and build the local registry, no network |
| python atlas.py offline | Process new permitted local files under imports/ without requesting public pages |
| python atlas.py initial | Full first research queue or resume. BUILD.cmd on Windows |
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

Read docs/ENGINEERING.md for architecture and rationale, docs/CONTRACT.md for integrations, docs/AUDIT.md for tests and operating risks, imports/README.md for batch import. Original input license is indicated per row. Keep this bundle private and check source rights before sharing external facts.
