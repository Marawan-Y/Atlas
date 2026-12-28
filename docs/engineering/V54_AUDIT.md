# Atlas V5.4 | Technical capabilities intelligence

WO-017 · 28 December 2026 · base 715f4cf · draft PR 3

## Run from the repository root

Keep the V5.1 profiles, V5.2 predictions, V5.2.1 traces and completed V5.3 export together under output. Use the original four registry archives. The CLI runs offline with the Python 3.10+ standard library. The database, credentials, downloaded model weights and live job services are unnecessary.

```powershell
$lock = Read-Host 'Original V5.2.1 cache_lock'
$run = 'output/v54-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
python -S capabilities54.py --cache-lock $lock --out $run
if ($LASTEXITCODE -ne 0) { throw 'V5.4 did not finish' }
Start-Process (Join-Path $run 'report.html')
```

Add --expect N to enforce the development count. Use --source, --frozen, --cache and --baseline for explicit V5.1, V5.2, V5.2.1 and V5.3 folders respectively. Default discovery picks the lexicographically last matching V5.3 manifest under output/v53*. An invalid matching export stops the run. Select an intact folder explicitly. Keep the saved cache lock unchanged.

Verification uses the V5.2.1 lock, frozen predictions, V5.1 checksums and group boundaries. It checks V5.3 file hashes, cohort keys and totals, then reconstructs each development profile from the upstream artifacts and compares the entire object. Only development entities enter the technical extractor, report and audit. Original exports contain protected rows whose membership and integrity are checked. Neither evaluation nor hold data supplies technical decisions. The new directory appears after generation and rechecking the consumed input pins. An interrupted run may leave disposable temporary files.

## What counts as evidence

The extractor reads original V5.1 observations before attaching the previous industry and organization suggestions. Use the same key, LEI, group and snapshot in downstream experiments. Twelve German and English domain vocabularies normalize technical expressions. Local subject, predicate and context rules determine the strength of the relationship. Industry embedding scores describe a different target and never vote on technical capability.

| Level | Evidence policy |
|---|---|
| mention | Technology tags, news, project text and mentions with insufficient local attribution. |
| product | Explicit offer, supply or manufacture of a product or service. This does not imply internal engineering. |
| operational | An explicit statement of use or operation. |
| internal | A named team or local statement of development, design or research. |
| role_link | A dated career link with a technical term. It may be navigation. |
| historical_role | A dated, observed listing title from a supported board. It provides historical recruiting evidence only. |

Use the original aligned check time as the observation date. Website excerpts require the same host and a matching observation basis. Role observations inherit the V5.1 site and board restrictions, require a supported review decision and must match the board source and host. For recognized provider boards the tenant must also match. Off-host job pages omitted by V5.1 remain unavailable. A missing signal may reflect a held board or a clipped source. The upstream capture can truncate each fact at 420 characters.

Known negative or third-party contexts and browser messages are filtered. Plans, navigation and mixed contexts can weaken claims. Duplicate observations retain reference IDs. Isolated tags for a recognized term already examined on the same page cannot reinstate it. The rules can miss paraphrases or misread pronouns, menu text, acronyms and agency work. Source confidence is inherited. No independent precision, calibrated probability or verified current hiring status is available.

## Outputs and denominators

- profiles.jsonl has one entity per development key. Each evidence span includes its term, exact normalized match, excerpt, interpretation, reason and reference IDs. The references object preserves source, date, origin, basis and confidence. The by_level indices start at zero. Inspect individual levels before interpreting capabilities, which is the union of product, operational and internal domains. Past listings stay in historical_domains. Active recruitment remains null and production eligibility stays false.
- report.html runs privately in the browser. Domain and level filters must match the same evidence item. Click a domain and expand an entity to see local sources. The profile status describes the whole entity. Source strings are inert. No external content is fetched.
- summary.json includes overlapping unique-entity counts by level and domain. Exclusive status bins give priority to attribution, then historical role, weak evidence and finally no signal. Suppression counts cover filtered spans, repeated tags or invalid records. They are not entity counts.
- taxonomy.json captures the local domain expressions and evidence vocabulary. manifest.json pins the inputs, output files, review selection and core code.
- bias.json compares the development organization mix against the fixed active population using the same V5.3 form mapping. It records finance proposals among classified entities and among all development entities, support terms, M02 overlap and a common bank or insurance name proxy. Name cues can overcount unrelated compounds and miss generic legal names. This check cannot separate discovery bias, sample selection and classifier error. The registry is a comparison frame, not a census of hiring employers.
- audit.jsonl contains up to ten disjoint groups each for finance, insufficient industry evidence with or without a signal, and other classified activities. Selection uses fixed hash ordering and excludes groups already sampled. Inspect finance cue excerpts and retained text before diagnosing an error. When a V5.3 clause is unavailable the diagnostic falls back to early V5.1 text segments. These are targeted development examples, unsuitable for estimating accuracy.

All outputs are private. Do not commit them. No employer ranking, workplace, live opening or application decision follows from this export.

## Qualification and rollback

Work used an isolated local review index with the V5.3 inputs and handoff files compared to the development head. Standard discovery ran 226 tests with 223 passes and three skips. Both population checks passed separately with ATLAS_SCALE=1. The optional native osmium fixture was unavailable. The loopback browser probe passed with a temporary headless Chromium binary. Offline Chromium exercised both private views at 390 and 1,250 pixels, including search, pagination, level and domain intersections, audit filtering and evidence display.

Run `python -S -m unittest tests.test_54 -v` for focused checks. Run `python -S -m tests.rehearsal54` for the full-size disposable synthetic rehearsal with controlled encoder traces, the fixed registry comparison, disabled network sockets and exclusion markers. Hashes of the four registry archives and manifest stayed unchanged. The available real development pilot covered flattened excerpts only, so its signals were limited to mentions. It informed rule checks. Unseen data, original full operator evidence and independent capability precision remain to be measured.

Retain earlier exports. To roll back the development change use 715f4cf. No database restoration or migration is necessary.
