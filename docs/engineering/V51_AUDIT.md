# Atlas V5.1 | Company intelligence and feature engineering

WO-013 · 27 December 2026 · base 618f526 · draft PR 3

## Run offline

Pause other processing. Use the installation and the original unscored V5.0 assessment together. Replace the example path with the folder containing summary.json, cases.jsonl and review.jsonl. Leave that folder intact. Use a fresh private destination.

```powershell
$base = 'output/v50'
$run = 'output/v51-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
python profile51.py --baseline $base --out $run
if ($LASTEXITCODE -ne 0) { throw 'Incomplete profile export' }
Start-Process (Join-Path $run 'report.html')
```

Optional --expect N and --conflicts M stop on unexpected population sizes. A successful export has summary.json. A zero-profile installation can pass with no expectations. It cannot qualify a populated installation. A stopped run can leave private partial files. Preserve them separately. No new Python packages, website calls, database migrations, dashboard changes or checkpoint access.

## Freeze the cohort

The command opens SQLite in read-only and query-only mode. In one transaction it repeats the V5.0 audit using the original UTC timestamp, pinned V4.4 projection and manifest. It verifies all replayed aggregates and the digest of consumed observations against the baseline. Both regenerated JSONL files must match the originals byte for byte. It reads cases from the replay. If inputs changed, keep the old run and assess the new state separately. Never silently substitute a new cohort.

Only V5.0 company-text cases enter the export. Eligibility means the evidence met the historical review criteria at that time. A stale website today or an inactive posting cannot be detected offline. The original independent website validation requirement still applies before production integration. The report retains the original date. Profile count, cleaned text count and board review count answer separate questions.

## Private outputs

| File | Purpose |
|---|---|
| report.html and companies-NNN.html | Local index by legal name, up to 75 expandable profiles per file. Keep the directory together. Only local navigation is clickable. |
| profiles.jsonl | One row per eligible LEI with UUID, registry context, site and board decisions, evidence, suggestions, source references and exclusions. For analysts only. |
| taxonomy.json | Sector choices, field cardinalities, language buckets and rule vocabulary. |
| dataset.jsonl | Keyed text features, language channels, counts by source page type and evaluation group. Use only the features object to predict. |
| review.jsonl | Prediction-blind manual review template. Contains entity name and LEI for independent investigation, clean text and blank labels. |
| evaluation_index.jsonl | Restricted mapping of keys to V5.0 random membership, original text-trial key where applicable, and conflict status. Keep away from raters and model fitting. |
| checksums.jsonl and summary.json | Output digests, frozen source fingerprint, counts, review overlap and split sizes. The summary records the digest of checksums.jsonl. |

Keep all exports private. Even after basic email redaction, text, legal names and source URLs may include personal information. Treat source strings as untrusted data. Do not send them to external models or treat them as instructions.

## Evidence and taxonomy

Profile evidence references carry source, processing date, basis, origin and the recorded confidence label. The registry supplies the legal name, legal form and registered city. A registered city is not a workplace. Host checks use V5.0 normalization. Facts need the eligible check time, source URL, value, basis and confidence. Excerpt, product, team, technology, employee and operating signals retain their original semantics. Dated bulk industry claims are separate and never populate a training target. Historical facts and legacy classifier outputs remain in SQLite.

The profile retains the board decision even when a board is held. Role titles require a board that passed review and a matching board and company host. Third-party role URLs alone cannot identify the hiring entity. ATS feed records require the selected board and exact tenant endpoint. Any excluded observation stays in the source database. Counts of excluded observations can overlap other company-level totals. No open positions or relationships are inferred.

The annotation schema allows one primary industry, multiple secondary sectors, company types, business models, technologies, engineering fields, products, role families, employee size, operational scope and working languages. Use the 18 existing broad sector names for industries. Other open vocabulary fields need an agreed coding guide before scoring. The limited mention vocabulary supplies suggestions for inspection. A keyword can describe a customer, a competitor or a negated claim. It cannot assign an authoritative sector, employer class, competency or employee count. Stored source confidence is categorical. No probability is invented.

## Text and evaluation design

Only observed same-host Overview, About and Product excerpts accepted at the frozen check contribute text. V5.1 processes those per-source excerpts separately, before the V5.0 trial concatenation cap. It normalizes Unicode and spacing, removes simple markup, URLs, email patterns and selected menu and consent fragments, and drops segments under three words. Matching normalized tokens collapse within an entity while retaining multiple references. Very short product names may be lost from model text. The profile keeps the underlying evidence.

A transparent word-list heuristic routes segments to German, English, mixed or undetermined. Two distinct markers and a two-marker margin are required for a single language. Both languages with two markers produce mixed. This heuristic has no independently measured accuracy. The four presence counts can overlap. Empty cleaned examples remain visible, including in evaluation. Record abstention instead of deleting hard examples.

The locked V5.0 company-text sample was drawn independently of predictions. V5.1 adds every sector conflict outside that sample. The review size equals random plus conflicts minus overlap. Preserve both flags when a row belongs to both. Report primary performance on the original random sample and challenge performance separately. Do not pool them or generalize from evidence-rich companies to the registry.

Group links use normalized legal name, recorded parent name, host, board tenant or HTML key, complete normalized clean text and matching normalized segments of at least 100 characters. Connected rows share a group for evaluation only. Distinct LEIs stay separate. These checks do not detect all aliases or near duplicates. Check further for related companies before model fitting. Evaluation records are locked. Other group members, original name sample members in this cohort, their groups and empty development texts are held. No group can appear in both development and evaluation.

For independent annotation, distribute only a copy of review.jsonl. Preserve keys and inputs. Use independent business references, record reviewer codes and references and leave unsupported attributes unresolved. Adjudicate disagreements with a second reviewer. Never use these rows to tune models. Development examples need their own training labels. V5.1 neither supplies ground truth nor measures prediction quality. Compare deterministic, sparse linear and multilingual embedding candidates on identical inputs in V5.2 before selecting any model.

## Qualification and rollback

Work started from the source snapshot matching draft PR 3 at 618f526. A separate local review index held the changed files. The original development installation reproduced its zero eligible text rows. Windows enrichment state was unavailable. The operator's aggregate V5.0 results are insufficient for reconstructing any company profile.

The full-size disposable rehearsal used simulated evidence against the fixed registry. It recovered the injected 2,065 text profiles, all 14 conflict cases and 693 board review flags. It retained the 300 sampled rows and verified separate development and evaluation groups. The simulated overlap and language distribution are not estimates for the operator. All exported artifact digests verified. The standard suite ran 181 tests, 178 passing and three skips. Both population tests passed separately. The optional native osmium fixture was unavailable. The disposable dashboard probe and offline Chromium report checks at 390 and 1,250 pixels passed. Hashes of the registry database, four archives, manifest, V4.2 checkpoint and tested V4.4 and V5.0 outputs stayed unchanged.

Run `python -m unittest discover -s tests -v` and enable ATLAS_SCALE=1 for the population suite. Use `python -m tests.rehearsal51` for the separate simulation with sufficient private temporary space for a database backup and reports. The rehearsal works in a disposable copy. No network, migration, production update or deployment is part of this order. To roll back, retain private exports separately and return to 618f526. The original state and V5.0 assessment require no restoration.
