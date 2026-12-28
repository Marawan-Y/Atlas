# Atlas V5.2 | Classification intelligence and model benchmarking

WO-014 · 27 December 2026 · base a81755e · draft PR 3

## Scope and first run

The Windows V5.1 summary has 2,065 profiles in 2,048 groups. Expect 1,741 development rows, 314 evaluation rows and 10 held rows. The comparison covers 2,055 companies. Only the original 300 randomly sampled companies estimate performance for this text cohort. The 14 additional disagreements test difficult cases. Neither slice estimates quality for all German employers. No independent ratings arrived with the summary.

Run from the repository root with Python 3.10+ and use fresh output directories. Replace the example source with the original profile directory. To auto-find a dated output/v51-* directory, omit --source and supply --expect with the original checksums_sha256. Save that value independently of the files.

```powershell
$src = 'output/v51'
$run = 'output/v52-first'
python benchmark52.py --source $src --out $run
if ($LASTEXITCODE -ne 0) { throw 'Benchmark failed' }
Start-Process (Join-Path $run 'report.html')
```

The standard library run executes three reference methods. A skipped method has no result. Quality measures include length, empty rows, overlapping language presence, exclusively undetermined text and possible consent or boilerplate fragments. These flags support inspection. They do not prove language, text relevance or truth. Short text means fewer than 20 whitespace-delimited words. Review a spread of lengths, languages and page types using the V5.1 evidence traces before fitting. Check remaining cross-group aliases and near duplicates. Stop and fix the source split if leakage is found.

The loader verifies the consumed files against the V5.1 checksum list, rebuilds features and keys, checks evaluation membership, flags, counts and group separation, and excludes holds. A pinned digest checks file integrity. It cannot certify original sources or reviewer independence. The benchmark reads no registry database, sends no requests and produces no production decisions. Keep files private. Interrupted runs can leave a temporary directory. Only consume completed outputs with summary.json.

## Optional model setup

For CPU inference, use a separate virtual environment. The following explicit setup contacts package servers and downloads about 967 MB of public model files from Hugging Face. It sends no employer content. Skip setup when provisioned locally. Follow the relevant model licences. Keep weights outside tracked files. The helper verifies four pinned SHA-256 digests and rejects changed upstream files. The benchmark checks them again before inference.

```powershell
python -m venv output/v52-env
$py = 'output/v52-env/Scripts/python.exe'
& $py -m pip install numpy scikit-learn onnxruntime 'tokenizers==0.22.2'
if ($LASTEXITCODE -ne 0) { throw 'Package setup failed' }
& $py weights52.py --download-to output/v52-models
if ($LASTEXITCODE -ne 0) { throw 'Model setup failed' }
$enc = @('--minilm','output/v52-models/minilm','--e5','output/v52-models/e5')
& $py benchmark52.py --source $src --out output/v52-encoders @enc
```

| ID | Input and decision |
| --- | --- |
| M01 | First ordered sector regex from taxonomy.py. Abstain on no match. |
| M02 | Two points per distinct regex hit and one per distinct bilingual description term. Retain all sectors scoring at least two. Abstain on a top tie or no eligible sector. Weights indicate evidence, never probabilities. |
| B00 | Existing bilingual TF-IDF description cosine with language.py gates. |
| M03, M04 | Class-balanced logistic regression and linear SVM with word unigrams and bigrams plus character word-boundary 3–5 grams. Abstain on zero features. |
| M05, M06 | [MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) and [multilingual E5 small](https://huggingface.co/intfloat/multilingual-e5-small). CPU ONNX, first 128 or 512 tokens, masked mean, unit normalization. E5 uses the query prefix on both sides. Compare to the same 18 bilingual descriptions. Require top cosine margin of 0.03. |
| M07 | Keep M02 only when it agrees with E5, falling back to MiniLM when E5 is absent. Timing covers combination only. |
| M08 | Optional --llm file.jsonl with key, snapshot and primary sector or null on every non-held row. Frozen external predictions only. No generator is invoked. Excluded from nomination because training provenance cannot be checked here. |

All methods target the primary industry of the legal entity. Do not infer the roles it employs, hiring status, employee language or operating geography from that decision. Rules, description terms, truncation and the experimental margin can miss evidence. Avoid treating any method as ground truth.

## Review and fitting

1. Give the development reviewer only development.html. Work in the supplied hashed order. Export frequently and resume from the JSONL file. A browser refresh loses unsaved edits. Cover varied sectors and report the training class counts. Do not train on guessed sectors.
2. Identify the exact legal entity. Use an independently sourced business description with a reference, date and reason. Record what the entity itself principally sells or operates. A software vendor serving hospitals belongs under Software & IT. A hospital employing developers belongs under Health & life sciences. Use Holding & management only for an entity primarily managing holdings. Leave unresolved activities, ambiguous joint businesses and absent categories blank. Avoid pasted personal details. Do not use prior classifications, the challenge flag or other reviewers' answers.
3. Before accessing evaluation labels, set the product's minimum precision and coverage. Pass both as fractions via --precision and --coverage. Omit both for descriptive comparisons with no nominee. Supply --train with the exported development labels. Include optional encoders if available. Use a fresh folder and save freeze_sha256 from summary.json separately. Do not use the untrained first run as the final comparison.
4. Give each independent evaluation reviewer a separate copy of evaluation.html only. Do not distribute report.html, predictions, development results or the V5.1 ledger. Each JSONL row has snapshot, split, key, primary, reviewer and reference. Codes must identify distinct people. An unreviewed record is skipped. Never manufacture a second review by renaming a file.
5. Score a frozen run with two exports. If present, send adjudicate.html only to a third reviewer and repeat the same scoring command with --adjudicated and a new destination. Only agreed or adjudicated examples are scored. A missing review stays unresolved. The dispute page covers conflicting answers only. Blinding, honest independent evidence and one-time use of the test set require operator discipline.

```powershell
# Set $precisionFloor and $coverageFloor to the agreed fractions before fitting.
$fit = 'output/v52-fit'
& $py benchmark52.py --source $src --train output/dev.jsonl --out $fit @enc `
  --precision $precisionFloor --coverage $coverageFloor
if ($LASTEXITCODE -ne 0) { throw 'Fit failed' }
$lock = (Get-Content (Join-Path $fit 'summary.json') -Raw | ConvertFrom-Json).freeze_sha256
# Record the lock before review. Use that recorded value for subsequent scoring.
& $py benchmark52.py --source $src --frozen $fit --lock $lock `
  --first output/a.jsonl --second output/b.jsonl --out output/v52-score
```

Sparse methods use up to five folds over sorted group hashes. Each training fold needs at least two classes. Fit vocabulary, IDF and estimator inside each fold. Labelled development predictions are out of fold. The full labelled training fit predicts remaining rows. No evaluation answers enter fitting. Raw predictions include key, primary decisions and M02 weights. freeze.json records configuration, method availability, code and file digests, timings and Python allocation peaks. Native allocations are outside tracemalloc. Setup and import costs differ. Do not read these as deployment resource estimates.

## Interpreting results

The report shows overall calls per non-held company. In each reviewed slice, precision is correct divided by calls, recall is correct divided by resolved rows, and coverage is calls divided by resolved rows. Abstentions reduce recall. Null means undefined. Macro F1 averages supported truth classes. See metrics.json for class support and overlapping language slices. Keep partial results descriptive. The challenge slice is separate even when flags overlap. Never tune against either evaluation slice.

The development ranking uses macro F1, then precision, then method ID for stable ties. Only candidates meeting both declared floors can be nominated. Compare to the highest-ranked qualifying simple method. For a fully resolved random sample with at least two groups, the paired diagnostic resamples groups 1,000 times with seed 52 and reports the percentile interval of the macro F1 difference. Supported classes can vary across draws. A small or imbalanced sample, weak agreement or uncertain gains require further independent evidence. Inspect class errors, coverage differences and resource costs. Keep a simpler approach when performance is indistinguishable. A benchmark never selects or deploys a production model automatically.

## Qualification and rollback

The local development snapshot has no eligible Windows evidence. A disposable simulated V5.1 run with 2,065 profiles, 300 random rows and 14 conflicts exercised the base experiment and both pinned encoders with ONNX Runtime 1.32.0 and tokenizers 1.0.1. It had three held rows. A separate small synthetic bilingual fixture exercised paired scoring with both encoders, tokenizers 0.22.2, scikit-learn 1.8.0 and grouped sparse fits. No operator accuracy or model winner follows from these checks.

Run `python -m unittest discover -s tests -v`. The suite ran 189 tests, 186 passed, three skipped. Both population checks passed separately with ATLAS_SCALE=1. The optional native osmium fixture was unavailable. The disposable dashboard probe and offline browser checks of report, label entry, export and resume passed at 390 and 1,250 pixels. The registry, input archives, manifest, V4.2 checkpoint and tested V4.4 and V5.0 outputs retained their hashes. Windows model setup and genuine human annotation remain untested. Keep the private results and return to a81755e to roll back. No restoration or migration of the source data is required.
