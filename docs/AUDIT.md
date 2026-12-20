# Release evidence · 20 December 2026

## Scope and verdict

The extracted Atlas application passed the local release suite on Linux with Python 3.12.16 and an embedded Qt WebEngine browser. The release includes the input data and application. It contains no production scrape, no pre-populated online outcomes and no cloud credentials. The online dependency and Windows acceptance gates remain open.

| Requirement | Evidence | Result |
|---|---|---|
| Accept all supplied entities | SHA-256, byte length, four sets of 62,525 records, nonempty unique LEIs and UUIDs, 59 named columns | 250,100 retained |
| Account for inactive records | Snapshot status reconciliation | 13,227 ceased and 533 unknown retained outside research |
| Exhaust active queue without a pilot cap | Isolated real population, no lookup, simulated HTTP refusal for candidate sites, 16 workers | 236,340 distinct final attempts, 0 remaining |
| Recover leased work | Seven claims before requeue in scale suite, separate database close/reopen unit test | Passed |
| Database safety | SQLite integrity_check, foreign_key_check, duplicate run and lock tests | Passed |
| Export | CSV row count after isolated run | 250,100 company rows |
| Geographic browsing | 16 region shapes, selected anchors, 11,641 distinct normalized city strings, sum checks for geography and sector | Passed |
| Desktop and mobile layout | Local Chromium 83 via Qt WebEngine, widths 1390 and 390 CSS pixels. DOM dimensions, selection, paging, details, coverage, filters, keyword search and reset | Passed in both browser sizes |
| Enrichment behavior | Simulated website, identity conflict, robots denial, blocked hosts, registry conflict, retries, public feed formats and CSV imports | 25 fast tests passed |
| Offline demo | Local file in browser, Munich records = 10,952, 12 displayed, fixture buttons exercised | complete, review, partial, failed |
| Remote production services | Network probes in this environment failed DNS resolution | Not accepted live |
| Windows desktop | Launchers included, no Windows VM | Not tested |
| Domain and sector accuracy | No human-labelled representative benchmark | Unknown |

## Reading the numbers

The clean run took 79.881 s including import, grouping, simulated queue, database checks and export. Import plus grouping took 25.91 s and the simulated dispatch pass took 42.91 s. The harness explicitly disabled external name discovery and injected a refusal for public page requests. The resulting 236,331 unresolved plus 9 failed are expected test outcomes. They describe only the offline test setup. Do not extrapolate online throughput from those timings.

The file set contains only two industry values. Rules generated possible browsing categories for many others. 149,294 records still have an unknown sector. There were 35,033 blank states, of which 24,302 were assigned only when the same normalized city and postal code had a single known state. The remaining 10,731 stay Unknown. State and city aggregations can differ. The office labels may include spelling variants and different towns with identical names. Only the two postal-code-prefixed labels changed under this snapshot's city normalization. The Munich count of 10,952 is the count of München labels, not metro-area offices or distinct brands.

## Reproduction and follow-up

- Use TEST.cmd or set ATLAS_SCALE=1 and run python -m unittest discover -s tests -v. This writes to a temporary directory, never your live queue. See unit-test.txt and scale-test.txt.
- Run python browser_test.py after importing the bundled snapshot. The probe opens a loopback-only read-only dashboard. It reports assertions to the terminal, then the temporary server exits. See desktop.txt and mobile.txt. This verified DOM behavior and dimensions, not a pixel-by-pixel visual inspection. A screenshot from the offscreen renderer was blank.
- Check source-probes.txt for network diagnostics. For live qualification on an authorized network, keep the deployment private, start an initial run and watch the activity log. Pause after a mixed sample. Inspect legal notices and source timestamps across known brands, ambiguous names, small enterprises, and unknown sectors. Measure wrong-domain rate separately from discovery coverage. Check overlaps for brands and subsidiaries. Do not publish or rely on inferred ownership. Resume the same queue after corrections.
- Settings are read on run start. HTTP caches do not bypass site policies or authorize access. No guarantee of full source freshness or stable third-party formats. Website fragments can include navigation and boilerplate, and unsupported JS or consent-based pages remain incomplete. CORDIS imports project IDs where provided. News and project excerpts are discovery leads. No automatically inferred fact is a validated financial, hiring or legal determination.

## Risks before scaling beyond one machine

SQLite is a single-writer choice. Do not put an active WAL database on a shared drive. No cross-host leases or automated schema migrations are provided. Raw data and cached material are local and unencrypted by this app. A new national snapshot, public deployment or a multi-tenant offering needs a separate data-rights, retention, access-control and migration review. The browser test uses a stub-free local database and synthetic UI clicks. It never authorizes or initiates a web crawl.
