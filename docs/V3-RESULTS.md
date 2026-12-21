# Atlas V3 release checks · 21 December 2026

**Software checks passed. Live acquisition acceptance remains open.** No operator database or production results were uploaded. Read [the walkthrough](V3-AUDIT.md) before publishing.

## Test record

Linux, Python 3.12.16, SQLite, local Qt WebEngine 5.15.2 (Chromium 83). The registry and manifests were the repository copies. No tests sent traffic to employer sites. No native Windows run was available.

| Check | Result |
|---|---|
| Offline tests | 52 passed on the final fast run, 2 opt-in population tests skipped. Earlier scale-enabled run passed all 51 then present including both population tests in 383.254 seconds. Three additional fast cases cover the graph file cache, local Wikidata dump and combined V3 run. These are separate runs. |
| Registry | Four parts of 62,525 rows each. Retained 250,100, of which 236,340 active. Registry grouping and import 67.79 s in the scale run. |
| Queue stress | Explicitly disabled name lookup, simulated HTTP denial. 236,340 unique terminal attempts in 144.46 s. Expected 236,331 unresolved plus 9 failed. Integrity, foreign keys and export row count checked. This test exercises the underlying dispatcher, not the default guarded production command. |
| V2 migration rehearsal | Disposable database with the production V2 columns and real snapshot. Seeded synthetic statuses matching the reported distribution, 5,673 attempts, 230,667 queued. The verified backup and migrated company, task, runs, attempt, fact, evidence and archive rows matched exactly. The last three tables were empty in this rehearsal. The small backup fixture also tested a nonempty fact and running lease. |
| Population-wide staging | 236,340 synthetic LEI proposals joined to the registry in isolation. Sample generation, staging, reconciliation and validation took 54.72 s together. One fixture host for every entity deliberately fails acceptance. No throughput inference for live sites. |
| Sampling | Clean eligibility pool 236,316 active rows without websites or boards, 145 represented state/form groups. Sample digest 8950350621bdc1394d2fe07e3bd6bce74c61ed1b9d7d16e27e507c4779dc3e0d. The operator's existing leads will change the pool. |
| Browser | Desktop 1390 px and mobile 390 px passed the local DOM probe, including 16 states, 20 city markers, 10,952 München rows, navigation, filters, profile, V3 actions and precision display. No live actions were triggered. The standalone Chromium launcher lacked its executable. Qt WebEngine ran the same browser probe. |
| Fault isolation | Mocked 429, partial-source rollback, conflict hold, interrupted download cleanup, ROR transport checksum failure, targeted limit, negative review veto, no pilot publication, matched task promotion, and repeated execution tested. |
| Live Python adapter trial | The isolated v3-full trial recorded DNS failures for all five hosts. All five errors were reported, the prior extract remained available, zero sites were checked and zero rows promoted. Source formats, live yields, end-to-end remote checks and Windows behavior remain unqualified. |

## Source research distinct from software tests

A limited [Datenanfragen CC0 snapshot](https://github.com/datenanfragen/data/tree/1d63d1edabb2be436464e05a2df648d6a04559f2) was accessible through GitHub. From the first 40 search results for `Deutschland address web name`, 39 company files were read. Only name, corporate web field, slug and final location lines entered the extract. 37 proposals passed the German locality and site filters, 10 distinct active legal entities joined by name and place. **None of those ten intersected the fixed 1,000-row sample.** This search-selected fragment says nothing reliable about national recall. The raw extract was excluded from Git.

Three official-source spot checks illustrate why proposal counts matter separately. The [Sky notice](https://www.sky.de/impressum) lists HRA 80699 and the [OKF notice](https://okfn.de/impressum/) lists VR 30468 B. The [METRO AG notice](https://www.metroag.de/de/impressum) names HRB 79055, whereas the METRO Deutschland GmbH registry row has HRB 13665. A related group domain alone is insufficient.

An independent search of the first ten clean-sample names found matching legal name, postcode and register number for six rows in indexed official notices. These were [1](https://www.eav.group/imprint), [3](https://www.private-wings.de/impressum/), [7](https://www.horn-group.com/de/impressum), [8](https://voicepoint.io/de/impressum), [9](https://www.stockmeier.com/de/staub-co-silbermann/impressum/) and [10](https://unizell.de/impressum/). [Row 5](https://haartrend-arnstadt.de/impressum/) had a shortened name and was held out. The remaining three had insufficient evidence in that pass. This was manual source research on a small subset, with no automated credit, production writes or sample labels. It does not establish 60% discovery.

## Reproduction

Run from the root with a local Python 3.10+ installation. The rehearsal is standalone and builds disposable databases. The browser probe initializes the installed registry and opens a local read-only test server.

```powershell
python -m unittest discover -s tests -v
$env:ATLAS_SCALE = "1"
python -m unittest discover -s tests -v
Remove-Item Env:ATLAS_SCALE
python -m tests.rehearsal
python browser_test.py
```

For live qualification use the on-device workflow in README.md. Keep the report, sample digest and review file local. Check error rows, conflicts, overlap, verified share and reviewed precision before considering verify. The 60% candidate and 95% precision thresholds remain unproven.
