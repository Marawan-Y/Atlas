# Atlas V5.2.1 | Development diagnostics and reference pilot

WO-015 · 27 December 2026 · base fdd3325 · draft PR 3

## Run from the repository root

Use the original V5.2 environment. Keep the V5.1 folder, the original prediction folder with freeze.json and predictions.jsonl, and both local model folders intact. Use the independently recorded freeze_sha256 from the V5.2 prediction run. Every run needs a fresh output directory.

```powershell
$py = 'output/v52-env/Scripts/python.exe'
$lock = Read-Host 'Original V5.2 freeze_sha256'
$run = 'output/v521-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
& $py benchmark521.py --lock $lock --out $run
if ($LASTEXITCODE -ne 0) { throw 'Diagnostics failed' }
Start-Process (Join-Path $run 'report.html')
```

By default the command finds output/v52-*/freeze.json by digest, obtains the expected snapshot from that file, finds output/v51-*/checksums.jsonl by digest and uses output/v52-models/{minilm,e5}. If moved, pass --frozen, --source and --models with the relevant directories. Use the original model and tokenizer files. Installing packages and downloading weights are outside this run. It never uses the production database, contacts employers or loads evaluation labels.

The Windows prediction run included 1,741 development companies, 314 evaluation companies and 10 held companies. The 2,055 non-held V5.2 predictions are checked for integrity and membership. All subsequent diagnostics, inference, threshold experiments and sampling use development only. Comparing these new counts directly with the old 2,055-company totals would mix denominators.

## Diagnostic contract

The original V5.2 output stored decisions but no margins. Recompute top and runner-up scores with the original pinned weights and the same bilingual descriptions. Require exact agreement on each accepted class and abstention at 0.03 for both models. Stop on any mismatch. Check original package versions, machine and files before retrying. Do not edit past predictions to make a run pass. Reproduced decisions do not prove identical floating-point scores.

- report.html summarizes model coverage and paired calls. cases.html contains private company names and identifiers for MiniLM versus first and weighted rules. Each pair partitions the cohort into same sector, different sectors, left only, right only and neither. Agreement uses only shared calls. M07 depends on M02 and the encoder, so their agreement is not independent evidence.
- diagnostics.json includes all directional sector conflicts, sector involvement, label support, prototype choices before the threshold, score percentiles, token limits, language and length coverage, pilot metrics and all pair combinations. A disputed row can involve multiple sectors. A sector is implicated when at least one method predicts it and another predicts a different sector. Abstention alone is not disagreement.
- Language bins are exclusive. Mixed means a mixed segment or both German and English segments. An undetermined fragment does not override recognized language. Word-count bins are below 20, 20–99, 100–199 and 200+. Reaching 128 MiniLM or 512 E5 tokens signals possible truncation. These are associations, not causes.
- traces.json retains original top two scores and labels, margin, token counts, runtime details and an alternate probe prefixing each description with the sector name. Compare changed top choices and calls at 0.03 using the same company vector. This sensitivity check cannot establish improved accuracy.
- Thresholds are inclusive at 0, 0.005, 0.010, 0.020, 0.030, 0.050 and 0.100. Zero allows ties according to the encoder ranking. A margin is a cosine difference, not a probability. Before review these curves show only coverage. After review inspect precision, recall and supported-class macro F1 on resolved labels, including the random subset separately. The program does not optimize on coverage or choose a model.
- cases.jsonl links development keys to predictions, diagnostic flags and assigned pilot strata. summary.json is the aggregate run record. Keep the original cache_lock separately for repeat scoring.

## Blind development review

The pilot reserves the first 40 groups in a deterministic hash ordering independent of predictions, one hash-selected company per group. This is a group sample. It is not a simple random sample of all companies. The remaining targets are 25 companies with at least two different predicted sectors, 15 with the smallest MiniLM margins below 0.03, 10 where all available methods abstain, and 10 with short text, solely undetermined language or possible boilerplate. MiniLM is the low-margin probe because E5 already abstained on most companies. Matching reassigns overlapping groups among the targeted slots, never the random slots. Unfilled slots use distinct reserve groups. Expect fewer than 100 only if the population lacks 100 groups. Report actual counts separately. No class balance is guaranteed.

Only give an authorized reviewer review.html. It contains the identity and untrusted excerpt of selected development companies. Predictions, reason for selection and group links are withheld. Follow [V5.2 industry and reference guidance](V52_AUDIT.md). Check the entity's own activity against independent evidence. Record reviewer code, source, date and reason. Skip uncertainty. Export before closing and resume from the exported JSONL. Keep all private files out of Git. Avoid sharing the analyst reports with reviewers. The software validates format, membership and snapshot. It cannot certify a person's independence or the quality of a reference.

To rescore a saved export locally without reloading either encoder, use the same lock, original inputs and the independently saved cache_lock. Use explicit --source and --frozen if needed.

```powershell
$cacheLock = Read-Host 'Original V5.2.1 cache_lock'
$next = 'output/v521-labelled-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
& $py benchmark521.py --lock $lock --cache $run --cache-lock $cacheLock `
    --labels "$HOME/Downloads/atlas52-development.jsonl" --out $next
if ($LASTEXITCODE -ne 0) { throw 'Pilot scoring failed' }
Start-Process (Join-Path $next 'report.html')
```

Each key must be unique and in this pilot. The pilot labels can later serve as development evidence under the V5.2 protocol. The targeted sample overrepresents difficult examples. Even the random 40 are small. Do not use any of these results as held-out accuracy. Check unresolved rates, sector support and the need for additional training data. Predeclare settings and freeze the final fit before opening the original evaluation review. No new crawling or general-purpose classifier training is part of this order.

## Qualification and rollback

Local files matched the development head for the changed existing paths. A disposable index was used for review. The available local V5.1 export has zero profiles. The Windows summary lacks prediction rows. The synthetic rehearsal generated 2,065 mock profiles with 2,048 groups, 1,741 development rows, 314 evaluation rows and 10 holds. Both real encoders reproduced all 3,482 development decisions from a separate fdd3325 run. The pilot filled all five quotas, excluded protected rows and preserved 100 unique groups. This checks the implementation only.

Reproduce in a disposable location with existing weights. Run `python -m tests.rehearsal521 output/v51-mock`, then `python benchmark52.py --source output/v51-mock --out output/v52-mock --minilm output/v52-models/minilm --e5 output/v52-models/e5`. Use the resulting synthetic freeze lock with the first command above. Never substitute this lock for a real experiment.

The standard suite ran 197 tests, 194 passed with three skips. Both population checks passed separately. The optional native osmium fixture was unavailable. The loopback dashboard probe passed. Offline Chromium checks at 390 and 1,250 pixels exercised report, company drilldown, review, export, resume and cached scoring. Registry, archives, manifest, V4.2 checkpoint and tested V5.1 files retained their hashes. Recheck with `python -m unittest discover -s tests -v` and ATLAS_SCALE=1 for population tests. Windows replay and human labelling remain unverified. For rollback preserve private results and return to fdd3325. No state migration or restoration is needed.
