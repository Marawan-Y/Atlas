# Atlas V5.0 | Existing data and employer intelligence readiness

WO-012 · 26 December 2026 · base 6924a79 · draft PR 3

## Decision

Keep identity and provenance rules deterministic. Use the existing sector methods as benchmarks. No production classifier has earned selection. The immediate constraint is independently labelled evidence about what the legal entity actually does. Preserve the discovery review gates in [V4.3](V43_AUDIT.md). Expansion of the registry remains deferred.

This assessment separates three questions. Can a source be attributed to this entity? Does the entity have usable business text? Is there evidence about its recruiting channels? A sector prediction answers none of these. One legal entity can have several activities. For comparable scoring this trial asks only for the primary activity under the existing 18 browsing categories. Employer type, technology, role families, languages and current openings need separate targets and evidence.

## Reproduce locally

Pause writers for a comparable snapshot. Run from the initialized Atlas root on Python 3.10+.

```powershell
$run = "output/v50-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
python assess50.py --out $run
if ($LASTEXITCODE -ne 0) { throw 'Assessment incomplete. Preserve the folder.' }
Start-Process (Join-Path $run 'report.html')
```

A fresh folder is mandatory. Only summary.json marks success. The console prints the same aggregate data. The local report has no scripts or external resources. Keep cases.jsonl, review.jsonl, labels, predictions, reports and state private. A case contains a selected link, industry, flags, facts or source evidence. Companies without these signals still contribute to active totals and the name trial. Case rows show hold reasons and, where supported, the dated text used in the trial. A case is never a promotion.

The command opens state/atlas.db in SQLite read-only mode with query_only and a single read transaction. It runs quick_check and foreign_key_check. It verifies the semantic manifest, status totals and a pinned SHA-256 over all 17 V4.4 immutable fields. Recompute the reference from the V4.4 identity table in binary LEI order using audit44.FIELDS and one compact UTF-8 JSON array per LF-terminated line. The four input archives were validated by V4.4. Use audit44.py again to check their raw bytes. V5.0 needs no previous output directory.

The second digest covers consumed company fields and per-LEI observations in local row order. Compare only like inputs, review and prediction hashes and assessment times. Dates can cross a refresh deadline between runs. The V4.2 experiment stays isolated. Its cohort and decisions do not count as production evidence.

## Reading the results

| Group | Denominator and interpretation |
|---|---|
| counts, all_status_websites, all_status_boards | All registry rows by status. Other company counts use active LEIs. Empty strings, whitespace and Unknown are absent. |
| link_overlap, readiness, outcomes, stored_sectors, check_age | Five independent partitions of active LEIs. Missing facts leave an entity eligible for later discovery. |
| websites and website_results | Populated fields, HTTPS syntax, saved verification flags, matching bulk source, historical and aligned identity proof and outcomes on entities with sites. A failure may concern another step. A stored result or URL syntax cannot establish current accessibility. |
| sharing | Exact HTTPS hosts after IDNA and removal of www. Separate subdomains stay separate. Board keys use provider and tenant, or HTML host, path and query. Different URLs can still represent the same board. Shared counts include active-only exposure and exposure to any status. |
| boards, providers, saved_providers | Populated fields, historical readable flags, adapter inferred from URL, stored adapter, mismatches, feed and same-host role evidence. HTML includes unrecognized ATSs. A readable feed can be empty. |
| evidence, historical_facts and aligned_facts | Distinct active entities per kind, including prior evidence, versus records sharing the last eligible check timestamp. Several facts of one kind count once per entity. Fact rows, source rows, age histograms for both, and attempt outcomes count observations. |
| industry | Stored industry can itself be inferred. A source row must match the value and carry source and basis. Stored sector without industry is a hint. It cannot serve as truth for training. |
| check_age, due_or_undated | UTC elapsed time since processing, with missing, invalid and future dates separate. The stored due timestamp must be strictly later than assessment time. These dates measure processing, not publication or a new download. |
| classification | Population calls and coverage per method. Disagreements require a prediction from both the first rule and TF-IDF. Scores use only resolved labels within the frame. Missing denominators produce null. |

## Eligibility rules

1. A selected site needs HTTPS syntax, a recorded basis, a verification flag, a partial or complete terminal attempt at the recorded check time, no later attempt, an unexpired schedule and identity proof for the matching legal name and host at that time. The operator-approved path requires matching approved source evidence. Shared hosts, competing or malformed source URLs and V3 negative reviews block use. Historical facts can survive a failed check. The audit never recovers eligibility from them.
2. Company text uses only same-host observed Overview, About or Product excerpts of at least 20 characters at that check. The trial deduplicates normalized excerpts, orders by kind and URL and caps input at 12,000 characters. Short excerpts can still be boilerplate. Companies with prior sector disagreements form a separate queue and remain in the comparison to avoid selecting only easy examples.
3. Board review additionally requires a distinct board key, saved readable flag, matching provider and attributable link. Accepted paths are a same-host snapshot link, explicit approval or a contemporaneous official navigation fact. ATS evidence must match the exact board and expected provider feed. HTML needs a same-host role observation. Embedded links without the full attribution chain remain held. Shared links prove no hiring relationship. Counts never imply open jobs.
4. Unknowns stay unknown. Board-only records and companies missing usable text need evidence, not forced labels. Source and check timestamps have second precision. Equal timestamps alone cannot establish provenance. Keep review queues separate from publishing decisions.

## Compare models without leaking labels

review.jsonl contains up to 300 blind examples per frame. Selection uses the smallest SHA-256 values of atlas50/frame/LEI, independent of method outputs. The two samples can overlap. Do not pool them. This is a pilot with no guaranteed class minimum. Rare sectors need a separate stratified evaluation. An absent sector code, unavailable source or ambiguous activity should stay unresolved.

Use a copy for independent review. Preserve the supplied input fields and key. Fill sector with an exact taxonomy.SECTORS name, source with an independent business reference and reviewer with a local reviewer code. Leave sector blank when unresolved. Have a second reviewer adjudicate disagreements. The software checks formatting, membership for scored rows, duplicate keys and inconsistent sectors for one LEI. It cannot certify independence or judge the reference. Never use a website identity label as a sector label.

For a separate model, predict from the text field only and emit one JSON object per sampled key with key and prediction. Use an exact label or JSON null for abstention. Include both frames, even if abstaining on one. Missing, duplicate or unexpected keys fail. Keep the model revision, runtime, parameters, input digest, training split, resource costs and predictions together privately. Run once per candidate on the same frozen inputs. The CLI accepts predictions only and executes no third-party code.

```powershell
python assess50.py --out output/v50-scored --reviews output/reviewed.jsonl --predictions output/predictions.jsonl
```

Both switches are optional. A different eligible sample requires a new prediction file. Compare the nested evaluation fields on identical resolved examples. Precision is correct divided by calls, recall is correct divided by rated examples, and coverage is calls divided by rated examples. Macro F1 averages the classes represented in the truth set, counting abstentions as missed labels. A zero-call method has undefined precision. Population coverage is unavailable for sample-only external predictions. Watch unresolved and abstention rates alongside scores. A self-selected set of reviewed examples cannot establish population accuracy.

## Model choice for the next stage

| Option | Suitable use | Main limitation |
|---|---|---|
| Ordered rules | Cheap, explainable browsing baseline | Order silently resolves multiple matches |
| Single matching rule | More conservative keyword baseline | A single keyword can still be misleading |
| Existing TF-IDF and agreement | Reproducible bilingual description matching with abstention | Handwritten descriptions and sparse names limit coverage |
| Character and word TF-IDF with a linear classifier | First supervised comparison on German compounds and English business text | Needs labelled examples, held-out calibration and error analysis |
| Frozen multilingual encoder and linear head | Test paraphrase and language variation on business excerpts | Requires a local model, chunking, labels, CPU and memory measurements |
| Fine-tuning or generative model | Reconsider only after persistent, measured errors justify the extra work | Higher validation and maintenance cost, no independent identity proof |

Group related entities, shared hosts, boards and duplicated text before splitting development and untouched evaluation sets. Fit vocabulary and thresholds only on development data. Compare paired decisions at a predeclared precision requirement and examine coverage, macro F1, per-sector errors, German and English slices, uncertainty, time and memory. Require repeatable improvement over the best simpler approach at comparable coverage. Keep the simpler approach when the evidence is inconclusive. The website threshold of 95% belongs to the discovery benchmark and cannot stand in for sector evaluation.

Reference implementations for later trials include [sparse text classification](https://scikit-learn.org/stable/auto_examples/text/plot_document_classification_20newsgroups.html), [grouped validation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GroupKFold.html) and the [multilingual MiniLM model card](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2). No model weights, paid services or additional runtime packages are required here.

## Qualification and rollback

On the development installation the V4.4 projection matched all 250,100 records. Of 236,340 active entities, six had websites and 20 had board links. No active record had a completed attempt and no company text qualified. There were 94,267 stored sector labels and only two populated industry fields. No live access, operator acceptance or classifier accuracy was measured.

| Legal-name trial | Predictions | Coverage |
|---|---:|---:|
| First matching regex | 94,265 | 39.89% |
| Single matching regex | 75,748 | 32.05% |
| Bilingual TF-IDF | 1,449 | 0.61% |
| Single rule and TF-IDF agree | 1,029 | 0.44% |

Multiple rules matched 18,517 names. The first rule and TF-IDF disagreed on 202 names when both predicted. Agreement does not demonstrate correctness. The relative performance of a trained linear model and a multilingual encoder is unmeasured.

Two full runs at fixed assessment time reproduced every summary field except duration and identical case, review and HTML files. A separate disposable population test using simulated sites and ATS feeds recovered all injected review candidates. The simulation tests aggregation only. The operator's Windows database was unavailable for this run.

The standard suite ran 166 tests with 163 passes and three skips. Both population tests passed separately. The optional native osmium fixture was unavailable. The disposable dashboard probe passed. The local report loaded offline in Chromium at 390 and 1,250 pixels with all details expanded and no external requests. SHA-256 checks of the registry database, manifest, input parts, V4.2 checkpoint and V4.4 files matched before and after the assessment.

Reproduce with `python -m unittest discover -s tests -v` and set ATLAS_SCALE=1 for the population suite. Roll back by retaining private reports separately and using the V4.4 checkout at 6924a79. No schema or API changes, data restore or migration are needed.
