# Atlas V5.3 | Organization type and industry classification

WO-016 · 28 December 2026 · based on 5e04073 · draft PR 3

## Run offline

Keep the original V5.1 profile export, V5.2 prediction freeze and V5.2.1 diagnostic folder together under output. Use the independently saved cache_lock from V5.2.1. The core path works on Python 3.10+ without installed ML packages. It loads no ONNX session and does not send requests. Run from the repository root with immutable input folders and a fresh destination.

```powershell
$lock = Read-Host 'Saved V5.2.1 cache_lock'
$run = 'output/v53-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$pilot = Join-Path $HOME 'Downloads/Atlas-522-provisional.jsonl'
$extra = @()
if (Test-Path -LiteralPath $pilot) { $extra = @('--pilot-labels', $pilot) }
python classify53.py --cache-lock $lock --out $run @extra
if ($LASTEXITCODE -ne 0) { throw 'Profile run failed' }
Start-Process (Join-Path $run 'report.html')
```

If necessary supply --cache with the folder containing traces.json, --frozen with the V5.2 freeze folder and --source with the V5.1 folder. Default discovery checks file digests under v52*, v52-* and v51-* respectively. A missing optional pilot file omits provisional metrics only. A supplied file must match this snapshot, split and pilot. Never edit a stored digest to resolve a mismatch.

The loader verifies the pinned traces, V5.1 feature reconstruction and review groups, V5.2 prediction integrity and exact agreement of both cached encoder decisions at 0.03. It regenerates and checks the V5.2.1 sample digest. Original artifacts contain protected records. Their membership and integrity are checked, but only development rows reach classification, reporting, manual review or model fitting. On the operator run expect 1,741 profiles, 314 protected evaluation rows and 10 holds. No database or checkpoint is required by this command.

## What to inspect

- report.html is an analyst-only local explorer. Search by entity, LEI or proposed activity. Filter by decision and organization. Expand evidence to see retained clauses, references, matched terms, M02 and E5 signals. The independent review page is separate.
- profiles.jsonl is keyed by the original V5.1 key and LEI. Keep snapshot, group and split with every use. The registry object preserves available legal form and registry provenance. A name match is indicative. The evidence array is indexed from zero in JSON. The UI shows one-based indices. Follow refs into references for the source, date and confidence. The original source files preserve all excluded excerpts.
- Activity, business model mentions, product or service excerpt indices and technology mentions are distinct. These are development hypotheses. Absent mentions do not establish absence. No employer eligibility, current opening or location is inferred. Every profile has production_eligible false and hiring_status null.
- taxonomy.json lists the internal vocabulary. It separates institutional form, organizational role cues and 25 activity families. Automation and robotics are technical signals. Industrial production of robots can support industrial engineering. Social services, advocacy, professional representation, public administration, heritage, sport, grants and emergency services have distinct activity families. The schema does not assign official WZ or NACE codes. An excerpt cannot establish the exact principal activity for official coding. See [Destatis guidance on WZ 2025](https://www.destatis.de/DE/Methoden/Klassifikationen/Gueter-Wirtschaftsklassifikationen/klassifikation-wz-2025.html).
- summary.json is the aggregate record. manifest.json pins the code modules listed, review queue, inputs and outputs. A completed directory contains both. The private HTML files embed local content. Keep all exports and labels out of Git.

## Decision procedure and limits

Identify organizational form from the registry where supported, otherwise use legal-name cues. Preserve evidence of a role independently, for example a healthcare institution can be a company. Route conflicting identity cues to review. A registered association alone does not establish charitable status. A professional association must show representation evidence before assignment. A foundation may fund an activity without performing it.

Inspect cleaned V5.1 segments independently. Reject duplicates, short fragments, boilerplate, negations, investor text and corporate news. Split likely customer or member clauses away from the entity's own claims. Long navigation-heavy clauses of at least 25 words can retain downweighted terms after menu stripping. A flag can therefore coexist with retained evidence. Clause rules are conservative and can miss real activity or retain some menus. They cannot resolve every affiliate relationship, language or news headline.

Strong phrases receive four points and contextual phrases two. A product source or first-person action adds one. Rescued menu text loses one. Keep the highest score per distinct matched term and at most three terms per activity. Ordinary eligibility requires four points and an anchor or two different terms. Special checks apply to finance, grants, representation and government services. Public bodies and associations can supply corroborating structural evidence. Points are not probabilities. Competing anchors or a small lead can force abstention.

- classified means a proposed primary activity with evidence, subject to review.
- ambiguous covers competing signals, form conflicts, possible funding versus operational roles and changes under semantic checks.
- insufficient_evidence includes missing or weak excerpts and cases without an activity anchor. Lack of a keyword alone cannot prove an activity is outside the vocabulary.
- outside_taxonomy requires an explicit unmapped activity cue. Current examples include worship services, funeral operations and casino operation. Reviewers can mark other unsupported activities.

M02 stays frozen. Compare evidence rules with cached E5 top labels at 0.005 and 0.010. E5 cannot supply a missing activity. It may veto a context-only result for overlapping vocabulary. If a candidate changes across variants, hold it as ambiguous. Corroborated means agreement with M02 and E5 at 0.010, never independent verification. Legacy comparisons use literal labels, so new and retired categories need separate review. No threshold or winner is selected.

## Independent development reviews

Give only review.html to each authorized independent reviewer. It includes the original pilot and up to 100 additional distinct development groups selected by fixed hash ordering. It hides predictions, strata and prior answers. Check the exact legal entity against an independent business reference. Record organization if known, decision, activity if classified, reviewer code, source, date and rationale. Export before closing. Resume from your own JSONL file. The two exports must cover matching rows for paired diagnostics and use disjoint reviewer codes. Codes do not prove independence.

```powershell
$next = 'output/v53-reviewed-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
python classify53.py --cache-lock $lock --out $next --first output/a.jsonl --second output/b.jsonl
if ($LASTEXITCODE -ne 0) { throw 'Review validation failed' }
```

Only matching status and activity decisions enter the activity reference. Agreement on organizational type is separate. Track forced calls on jointly nonclassified cases. Disagreements remain open. The old provisional file is scored separately and never trains a model. Grouped word and character TF-IDF logistic regression and linear SVM comparisons run only with optional scikit-learn, at least two agreed classes, five distinct groups per represented class, class coverage in training folds and remaining unlabelled rows. This engineering floor supports diagnostics only. Predictions used for learning metrics are out of fold. No trained estimator changes the exported profiles.

## Qualification and rollback

The local snapshot predated V5.2.1. A separate local review index used the verified remote head files. Standard discovery ran 210 tests with 207 passes and three skips. Both population checks passed separately with ATLAS_SCALE=1. The optional native osmium fixture was unavailable. The disposable loopback probe passed. Offline Chromium exercised both private views at 390 and 1,250 pixels, including export, resume and paired rescoring.

A previous-stage full synthetic encoder run was stopped by automated review over a runtime telemetry attempt. Do not rerun inference for V5.3. A separate full-size offline rehearsal used controlled mock traces, checked all splits and produced a 200-group blind queue. For a small offline reproduction run `python -m unittest tests.test_53 -v`. The available pilot was inspected as flattened text, without full page boundaries. Registry forms were recovered from the pinned input by matching LEI and legal name. It informed rules and cannot validate them independently. No private records or pilot outputs are included in Git. Full operator replay, independent evidence and production performance remain open.

Keep the unchanged V5.1 and V5.2 artifacts. Return to 5e04073 to roll back. No restoration of registry state, API changes or migration is required. The next development consumer can inspect technical mentions with their evidence. Continue to protect the original evaluation until a final fit is frozen.
