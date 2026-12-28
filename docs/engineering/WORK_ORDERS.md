# Atlas work orders

Owner approves scope with the technical lead. Atlas Engineer implements. The lead reviews, records acceptance and controls release. The first two orders were assigned on 21 December 2026 against V3 cddfdb8. See [measurements and runbook](V4_AUDIT.md). Check GitHub for the current PR head and merge status before resuming.

## ATLAS-WO-001 · V4.0 network and verification recovery

**Implementation under review. Live pilot completed with 60 verified, 23 unproven and 61 errors.** Keep the frozen 1,000 entities and 144 selected pairs. Improve robots redirect handling, canonical host selection, TLS and HTTP diagnostics, bounded transient recovery and request traces. Preserve verified HTTPS, public-address checks, pacing, denials, evidence and operator vetoes.

- Offline acceptance requires a matched baseline of 32 verified, 95 errors and 17 unproven, rejection of changed samples and pairs, and zero production writes.
- Operational acceptance requires a new per-pair result or documented veto on all 144 with transitions, regressions, error categories, proof and preservation checked. Report reachable sites separately from identity recoveries.
- The live pilot retained all 32 prior verifications and added 28. Review identity evidence before release.

## ATLAS-WO-002 · V4.1 discovery and employer relevance

**Implementation under review. Graph evaluated. Independent evidence evaluation remains open.** Rank observed domains across TLDs by legal name, brand and acronym. Assess reverse Impressum lookup with attributable offline evidence. Compare registration, court and address. Treat group relationships and employer relevance separately.

- Exercise exact, ambiguous, conflicting, parent-only and missing evidence with fixtures. Preserve provenance and negative labels. Keep candidate rankings out of the production tables.
- Measure incremental unique coverage on the same 1,000 entities using the cached graph and permitted evidence. Review ambiguous cases and check false matches before considering integration. Do not equate proposed leads with verified coverage.
- The graph generated 415 new positive leads including 76 single options. Audit them under WO-003. V4.1 can run offline independently of V4 live availability. It cannot change the comparison cohort.

## ATLAS-WO-003 · V4.2 entity resolution and evidence integration

**Implemented on the review branch. Live acceptance pending.** Assigned to Atlas Engineer and the technical lead against 3a84a86 on 21 December 2026. Preserve the 1,000-row cohort, 60 prior proofs and original reports. Keep production read-only. See [qualification record](V42_AUDIT.md) for reproduction and rollback.

- Integrate historical evidence, stage 415 companies by name and acronym strength, apply legal identity and veto rules, isolate redirect checks and provide a private progress console with resumable work and diagnostics.
- The lead must review P0 proof and contradictions, then qualify broader batches and the independent redirect and recheck results. Preserve conflicting evidence. Do not release on candidate volume alone.

## ATLAS-WO-004 · V4.2.1 corrections

**Implemented for review. P1 held.** Assigned on 22 December 2026 against cedc39c. P0 completed 36 checks with two verified, one conflict, 15 unproven and 18 failed. See the [audit and rollback guide](V421_AUDIT.md).

- P0 covers court abbreviations, German street normalization, contextual register numbers and positive and negative regression cases.
- P1 engineering covers legal-note links, network diagnostics, single-pair retries and separate pair and company metrics. Shipping these features does not start the P1 candidate batch.
- The lead should compare the five targeted live rechecks with their original evidence before advancing. Preserve all earlier attempts.

## Future order template

Copy into a new entry. Give it a unique ID, date, assigned engineer, base SHA, objective, exclusions, protected data, acceptance measurements, dependencies, test commands, rollback, PR and current status. At handoff record what changed, what remains, who acts next and any release decision. Preserve earlier outcomes and append corrections with dates.

## ATLAS-WO-005 · V4.2.2 evidence reconciliation and discovery quality

22 December 2026 · Atlas Engineer and technical lead · base e5031a5 · draft PR 3. Implemented for review. Supersedes the prior P1 hold after completion through P2. All further live work remains paused.

- Reconcile court and registration variants. Collect linked evidence after address discrepancies. Require human review for mismatched addresses with strong identity evidence.
- Rank acronym candidates separately from proof. Identify possible parking and unrelated operators, retain independently proven alternatives and distinguish ambiguity from conflicting evidence.
- Preserve the original input, operator vetoes, attempts and 74 selections. Maintain access restrictions, selective retry and source yield metrics. No production writes, release or change to the frozen graph.
- See the [audit, commands and rollback](V422_AUDIT.md). The lead reviews selective evidence before authorizing further batches.

## ATLAS-WO-006 · V4.2.3 redirect screening and candidate selection

22 December 2026 · Atlas technical lead · base 22c3ae4 · draft PR 3. Implemented for review. The previous nine live checks retained 74 selections and added one. Further live work remains paused.

- Add local previews and bounded candidate selection. Identify possible migrations, possible group destinations, shared services, parking and weak relationships. Keep ambiguous court information out of automatic verification.
- Log human address decisions separately. Preserve prior checks, graph, registry, vetoes and source evidence. Limit P3 to the fixed top 50 pairs, including after a restart.
- The next operator should follow the [validation and rollback guide](V423_AUDIT.md). Review the offline summary and the held destinations before starting any live work. No changes to production, main or the frozen sample.


## ATLAS-WO-007 · V4.2.4 verification review and pilot closure

22 December 2026 · Atlas technical lead · base 36d1ec7 · draft PR 3. P3's authorized 50 pairs completed: 0 verified, 31 errors, 9 conflicts and 10 unproven. The remaining 1,996 pairs stay held. The original P3 measurement is retained. The next development stage is V4.3 source discovery, not more acronym probing.

- Fix the review workflow for ambiguous court evidence, expose the source of address discrepancies separately from identity proof, and report a completed bounded pilot with no remaining authorized ETA.
- Keep case actions audit-only; positive annotations are not proof, and reject-match decisions block rechecks. Preserve checkpoint fingerprint, results, histories, prior selections, vetoes and network policy. Do not change parser thresholds based on P3 failures alone.
- Qualify with synthetic fixtures and a disposable replay of the latest operator export (310 pairs, 325 attempts, 77 selections, zero promotions). Keep the draft and production/main unchanged; no further live batches without a separate work order.
- See [the decision, upgrade and rollback](V424_AUDIT.md). Operator validation remains open.

## ATLAS-WO-008 · V4.3 multi-source comparison

22 December 2026 · Atlas technical lead · base 3779475 · draft PR 3. WO-007 operator checkpoint accepted. Offline benchmark implemented for review. The live evaluation remains open.

- Keep 1,000 entities, the graph, 310 checks and 77 selections fixed. Compare local legal notices, directories and OpenStreetMap. Preserve attribution, alternative domains, vetoes and source overlap. Report review coverage separately from retrieved candidates.
- The small private feasibility trial produced six pairs for five previously missing entities. One pair passed the combined screen. The project still needs a permitted OSM extract and independent validation before any coverage claim.
- See [the comparison guide, thresholds and rollback](V43_AUDIT.md). No population acquisition, new live verification batch, main update or production change.

## ATLAS-WO-009 · V4.3.1 regional acquisition and evidence review

22 December 2026 · Atlas technical lead · base 0d5b97c · draft PR 3. Engineering implemented for review. WO-008 operator replay accepted. Live company evaluation remains closed.

- Add bounded regional Overpass acquisition, cache validation, independent source runs, address and domain review reasons, and a separate preview for legal checks. Preserve the frozen registry, checkpoint, operator vetoes, Aliases and remaining P3 holds.
- Real Berlin and Bremen extracts yielded no eligible pairs. One operator observation outside the registered region is held. Hamburg acquisition failed. Keep independent review and any further company traffic under separate authorization.
- See [measurements, controls and rollback](V431_AUDIT.md). No population expansion, merge, production promotion or deployment.

## ATLAS-WO-010 · V4.3.2 reverse legal search and directory comparison

23 December 2026 · Atlas technical lead · base cf4422c · draft PR 3. WO-009 Windows offline replay accepted. Engineering and bounded discovery trial completed for review. Independent labels remain open.

- Keep the original roadmap. Limit this experiment to positions 11–20 among the 421 missing companies. Compare register and court queries with locality and directory queries. Stop after one pass. Preserve the checkpoint, vetoes and competing evidence.
- 28 planned public searches yielded four distinct pairs across three companies. Two candidates passed screening and two alternatives were held. No direct company requests or promotions. No authorization for live verification, registry expansion or release.
- See [the audit and replay procedure](V432_AUDIT.md). Evaluate the result against the MVP before expanding search volume. V4.4 remains pending.

## ATLAS-WO-011 · V4.4 company universe audit and deduplication

23 December 2026 · Atlas technical lead · base 6be0644 · draft PR 3. V4.3.2 offline Windows replay accepted. Existing registry audited. No new source import.

- Match all four original files to SQLite, preserve identifiers, city totals, operator evidence and historical records. Produce a distinct active LEI view and a private prioritized review list. Treat brands, company relationships, websites and hiring signals separately.
- All 250,100 records reconciled. The 236,340 active identities include 27 pairs for comparison. Eleven pairs lack complete registration keys and sixteen have differing keys. No cross-LEI merge was supported.
- Review [the audit, reproducibility checks and update policy](V44_AUDIT.md). Keep independent website precision, registry expansion, production integration, deployment and main changes outside this order.

## ATLAS-WO-012 · V5.0 existing data assessment and employer intelligence readiness

26 December 2026 · Atlas technical lead · base 6924a79 · draft PR 3. V4.4 Windows reconciliation accepted. Offline assessment implemented for review. Operator measurement and independent sector labels remain open.

- Reconcile the V4.4 projection. Audit existing site, career and industry evidence, sharing, historical accessibility signals, source completeness, freshness and processing outcomes. Export private review cohorts.
- Compare four local sector methods with explicit abstention, prepare blind samples and support paired scoring of external predictions. Keep model selection conditional on independently measured quality.
- See [qualification, model decision and rollback](V50_AUDIT.md). No registry expansion, live requests, paid dependencies, trained production classifier, deployment or merge.

## ATLAS-WO-013 · V5.1 company intelligence extraction and feature engineering

27 December 2026 · Atlas technical lead · base 618f526 · draft PR 3. V5.0 Windows run accepted. Offline V5.1 implemented for review. Operator extraction and independent human review remain open.

- Replay the original V5.0 evidence in one read transaction. Preserve the full text cohort and conflicts, provenance, check times and confidence semantics. Create local profiles, clean German and English segments and a multi-dimensional taxonomy.
- Keep prior sector guesses out of model inputs. Protect the original review sample and related groups. Reserve conflicts for additional evaluation without double counting. Keep model comparison and selection in V5.2.
- See [the operating guide, limitations and rollback](V51_AUDIT.md). No registry writes, live enrichment, production promotion, paid services or release.

## ATLAS-WO-014 · V5.2 classification intelligence and model benchmarking

27 December 2026 · Atlas technical lead · base a81755e · draft PR 3. Windows V5.1 extraction accepted. Benchmark and blind review implemented. Operator measurements, independent labels and the model decision remain open.

- Audit text quality and partition integrity, freeze paired industry predictions, support group-aware development and separate random and conflict metrics. Keep every unknown visible.
- Exercise rules, sparse models, local multilingual encoders and agreement. External predictions are optional. [Run and decision guide](V52_AUDIT.md).
- No employer requests, new registry records, paid services, checkpoint changes, production selection, release or merge. No private inputs, weights or reports in Git.

## ATLAS-WO-015 · V5.2.1 classification diagnostics, calibration and reference pilot

27 December 2026 · Atlas technical lead · base fdd3325 · draft PR 3. Windows V5.2 predictions accepted. Implementation and synthetic qualification complete. Operator diagnostics and independent development labels remain open.

- Verify the original freeze, compare every available pair on development and reproduce both encoders at 0.03 before inspecting score distributions and seven margins. Break down coverage and disagreements. Prepare up to 100 distinct groups for blind review.
- Keep the 300 random and 14 extra evaluation cases locked. No production changes, downloads, company requests, publishing, merge or model selection. [Operating guide, tests and rollback](V521_AUDIT.md).

## ATLAS-WO-016 · V5.3 organization type and industry classification

28 December 2026 · Atlas technical lead · base 5e04073 · draft PR 3. Development implementation and rehearsal complete. Operator replay and new independent development reviews remain open.

- Use the frozen V5.1 profiles and V5.2.1 traces. Separate organizational form, activity and secondary evidence. Detect poor inputs, represent missing decisions and test both E5 margins. Preserve the development pilot and extend it by up to 100 unrelated groups.
- No use of evaluation labels, recruitment claims, state updates, production selection, paid services or release. No network or encoder inference in the V5.3 command. [Validation, handoff and rollback](V53_AUDIT.md).

## ATLAS-WO-017 · V5.4 technical capabilities intelligence

28 December 2026 · Atlas technical lead · base 715f4cf · draft PR 3. Implementation and offline qualification complete. Full operator replay and independent precision remain open.

- Keep every development entity. Bind technical signals to their dated excerpts, preserve conflicting contexts, and segregate role links, observed past listings and unknown current availability.
- Describe finance concentration, missing industry evidence and differences in organization mix with a small diagnostic sample. Use no evaluation labels, live calls, downloads of models, paid services or state updates.
- [Operating procedure, checks and rollback](V54_AUDIT.md). Development branch only.
