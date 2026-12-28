# Atlas System 01 · project knowledge

Atlas is a local, single-user directory of German legal entities. A legal entity, a domain, an operating brand, a parent company and a hiring employer can all differ. Keep them separate. Candidate profiles, outreach and application submission are out of scope.

## Data flow

| Area | Entry points | Invariant |
|---|---|---|
| Snapshot | manifest.json, input/, registry.py, taxonomy.py | Four compressed parts from 8 December 2026. Preserve 250,100 rows, 236,340 active, LEI identity and city totals. |
| Application | atlas.py, api.py, web/, docs/CONTRACT.md | Localhost only. Keep controls private and preserve API compatibility. |
| Production | engine.py, schema.sql, resilience.py | One writer. Preserve state/atlas.db, pending tasks, history, reviews and evidence. |
| Web | network.py, research.py, portals.py, signals_v2.py | Public HTTPS, robots and pacing. Identity proof precedes career evidence. |
| V3 | feeds.py, warehouse.py, benchmark.py | Stage attributable sources, reconcile conflicts, freeze by LEI, pilot separately. The explicit verify command can write even when aggregate gates fail. |
| V4 experiments | v4.py, discovery.py | Separate CLI reports under output/. No migration, automatic promotion, dashboard integration or change to V3 commands. |

V2 isolated discovery failures from queued work. V3 added bulk sources and a fixed benchmark. The V3 base is [cddfdb8](https://github.com/Marawan-Y/Atlas/commit/cddfdb844083a4f5cd4f5c923efcfaa116b3298f). For subsequent history use the current Git log and [order register](WORK_ORDERS.md). The installation's current state is local and can change independently of Git.

## Evidence as of 21 December 2026

The operator's V3 sample came from 232,358 eligible entities across 144 strata. Its ordered LEI digest is `734238e9b0f062bf36d2c50a0713ec2782e0cc034caaa95128f3a0dd2dd037f6`. A fresh installation produces a different sample. Never regenerate the operator sample to satisfy a test.

Common Crawl supplied all 157 sample hits before conflict resolution. Other feeds had useful registry links but contributed no sample hits. Of 1,000 entities, 144 had candidates, 13 conflicted and 843 remained missing. Of the 144, 32 passed identity checks, 95 returned errors and 17 lacked proof. Discovery was 14.4%, verified share 3.2%, reviewed precision unknown. No promotions. Even perfect recovery on these 144 cannot achieve 60% discovery. This is why the two orders measure different outcomes.

V3 acceptance requires all gates in benchmark.py together. Check 1,000 rows, at least 60% discovery, three qualifying bulk sources, all candidates checked, at least 100 verified with every verification reviewed and at least 95% reviewed precision. Keep negative reviews bound to LEI and domain. Never count an unavailable site as an absent employer.

Read [V3 audit](../V3-AUDIT.md), [V3 test history](../V3-RESULTS.md), [engineering notes](../ENGINEERING.md) and [V4 audit](V4_AUDIT.md) before reproducing results.

## V4.2 handoff

The December V4 live pilot reached 60 verified, 23 unproven and 61 errors on 144 pairs. V4.1 generated 415 new positive leads. Its independent ranking displaced 15 prior proofs. Use [the V4.2 console](V42_AUDIT.md) for the combined decision. resolution42.py owns replay and checkpoints, identity42.py owns policy-aware identity checks and benchmark42.py serves the private console. Release is pending a live operator run and review.

## V4.2.1 handoff

The operator completed P0 and retained the 60 earlier matches plus two new ones. The old 18 failed checks and 16 primary errors have different denominators. Read the [targeted review guide](V421_AUDIT.md) before P1. Legacy rows remain immutable. Replay the ordered attempts421 log after checks to recover the current state.

## V4.2.2 handoff · 22 December 2026

P0 through P2 completed under the prior versions. The current checkpoint has 254 pairs, 259 attempts and 74 selections, including 60 retained. The stem method verified 14 of 214 checked pairs. Acronyms verified zero of 40, with 29 failed checks. These numbers measure the original run. V4.2.2 has no live yield measurement. Use [WO-005](V422_AUDIT.md) before further work. Keep P3, redirects, aliases and bulk rechecks paused.

## V4.2.3 handoff · 22 December 2026

The latest V4.2.2 export has 254 pairs, 268 attempts, 75 selections and no promotions. Three address discrepancies concern two companies. Old attempts keep their original interpretation. Previews never refresh evidence. WO-006 adds a separate reviews423 log and locks P3 to the original 50 highest ranked pairs. The pre-upgrade backup is before-423.sqlite. See [the operating guide](V423_AUDIT.md). A held destination is a risk assessment, not a finding of abuse.


## V4.2.4 handoff · 22 December 2026

The six selected redirect checks added two selections. The bounded P3 pilot then checked 50 pairs across 45 entities with zero new verifications, 31 errors, 9 conflicts and 10 unproven. Across all checks, acronym yield is 0/90, stem yield 15/214, redirect yield 2/6. There are 77 selected entities on the 1,000-row cohort (60 retained and 17 verified), 310 checked pairs, 325 attempts and zero promotions. Verified coverage is not reviewed precision. P3 is not representative of the whole graph.

The owner agreed to advance through V4.2.4 (verification defects), V4.3 (multi-source discovery and benchmarking), V4.4 (universe expansion and deduplication), V5 (employer classification and recruitment intelligence), and V6 (continuous opportunity monitoring). Preserve the frozen cohort through the discovery comparison. Do not unlock the other 1,996 P3 candidates or Aliases by default. See [WO-007](V424_AUDIT.md).

## V4.3 handoff · 22 December 2026

The operator confirmed the 4.2.4 checkpoint. Use benchmark43.py and sources43.py for the isolated comparison. The first ten missing entities supplied a small feasibility sample. Five had indexed notices, and two received targeted directory cross-checks. The combined screen retained one candidate and held five pairs. Verified selections remain 77. No live yield, representative precision or real OSM results are available. See [WO-008](V43_AUDIT.md) for reproduction and outstanding evaluation.

## V4.3.1 handoff · 22 December 2026

The operator reproduced V4.3 with 77 selections, 310 historical checks and 325 attempts. Regional OSM screening found zero eligible pairs across Berlin and Bremen. The Bremen extract also linked one out-of-state operator, held for conflicting locality. Hamburg failed upstream. Keep source failures, holds, reviewed precision and verified coverage separate. A legal check can corroborate an observed domain and cannot count as a second independent discovery. Review the [WO-009 audit](V431_AUDIT.md) before further work. No live company batch has started. V4.4 remains pending.

## V4.3.2 handoff · 23 December 2026

The owner retained the original roadmap with bounded discovery research and an MVP review after each major stage. WO-010 tested the next ten previously missing entities. The register query found both screened candidates. Directory evidence introduced competing domains for a third entity. Secondary lookups supported the two candidates, but independent precision remains unknown. Preserve the 77 selections, 310 historical checks and 325 attempts. Consult the [trial audit](V432_AUDIT.md) before further work. Keep private captures, reviews and replay files out of Git.

## V4.4 handoff · 23 December 2026

WO-011 reconciled every record with the fixed snapshot. The audit preserves one legal identity per LEI, retains ceased records and isolates unknown status. The 363 DUPLICATE and 170 ANNULLED source flags already fall outside the active queue. No registration key repeated among 213,958 usable authority/type/number keys. Review 11 active pairs with incomplete registration keys first. Keep 16 active pairs with different keys separate pending better evidence. See [the audit and review procedure](V44_AUDIT.md). No discovery results have been promoted. Website precision remains an independent gate.

## V5.0 handoff · 26 December 2026

WO-012 starts System 01 employer intelligence with an [offline assessment](V50_AUDIT.md). The operator reproduced the V4.4 partition on Windows. Local link counts vary by installation. Measure readiness on the installation that owns the evidence. Keep registry expansion deferred. The 77 V4.2 selections remain a separate experiment.

Use deterministic checks for identity, freshness, conflicting sources, board provenance and abstention. Name-based sectors are browsing hints. Compare models on independently labelled examples before selecting one. Never train against production guesses, treat ATS recognition as a vacancy or use a sector to decide whether an entity employs people.

## V5.1 handoff · 27 December 2026

WO-013 accepts the Windows V5.0 run on 618f526. Freeze the original eligible text population, including conflicts. Keep deterministic evidence checks, multi-dimensional fields and separate evaluation inputs for a future hybrid architecture. [V5.1](V51_AUDIT.md) exports private review profiles, clean text and an untouched evaluation sample. Use the independent random slice for primary evaluation and report conflicts separately. Neither a keyword nor a page language establishes a capability or hiring requirement. No crawling or model selection in this stage.

## V5.2 handoff · 27 December 2026

WO-014 accepts the Windows V5.1 extraction on a81755e. The [private industry benchmark](V52_AUDIT.md) uses cleaned text alone. Preserve the random evaluation sample, challenge flags and related-company holds. Compare rules, bilingual prototypes, supervised sparse models and local encoders. Keep primary industry separate from technical capabilities and opportunities. A development nomination is provisional. Independent labels, a frozen comparison and a product decision are still required. No empirical model winner on the operator cohort yet.

## V5.2.1 handoff · 27 December 2026

WO-015 accepts the Windows V5.2 prediction run on fdd3325. Rule and MiniLM coverage were close for M02 and M05. Their overlap and correctness cannot be inferred from those totals. E5 abstained frequently at 0.03 and limited M07 coverage. [Development diagnostics](V521_AUDIT.md) use the saved prediction lock, replay encoder margins and prepare a private pilot. Preserve the independent evaluation and holds. No threshold or model has earned production selection.

## V5.3 handoff · 28 December 2026

WO-016 accepts the V5.2.1 Windows run and the V5.2.2 provisional scoring pass. M02 is the comparator. The old AI pilot informed development of the rules, so matches on that pilot do not estimate generalization. [V5.3](V53_AUDIT.md) separates organization, economic activity and mention-level signals. The member sector does not establish an association's own activity. Use the private profiles as development inputs for technical capabilities. Do not filter employers by primary sector or infer hiring from mentions. Keep evaluation, official coding, live discovery and production qualification separate.

## V5.4 handoff · 28 December 2026

WO-017 accepts the V5.3 Windows development run on 715f4cf. Keep primary industry provisional. [Technical intelligence](V54_AUDIT.md) replays the prior decisions but reads technical evidence independently from frozen V5.1 observations, including records without an industry. Organization prevalence differs between the active registry and the development subset. Use the descriptive slices and diagnostic excerpts to investigate concentration. Avoid causal claims and sector-based exclusions.

Future employer intelligence should distinguish offerings, operational use, in-house work, historical listings and weak leads. Check the original observation and date before reuse. No live vacancy confirmation, eligibility ranking, model selection or production release in V5.4.
