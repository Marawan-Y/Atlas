# Atlas work orders

Owner approves scope with the technical lead. Atlas Engineer implements. The lead reviews, records acceptance and controls release. Both orders below were assigned on 21 December 2026 against V3 cddfdb8. See [measurements and runbook](V4_AUDIT.md). Check GitHub for the current PR head and merge status before resuming.

## ATLAS-WO-001 · V4.0 network and verification recovery

**Implementation under review. Live comparison pending.** Keep the frozen 1,000 entities and 144 selected pairs. Improve robots redirect handling, canonical host selection, TLS and HTTP diagnostics, bounded transient recovery and request traces. Preserve verified HTTPS, public-address checks, pacing, denials, evidence and operator vetoes.

- Offline acceptance requires a matched baseline of 32 verified, 95 errors and 17 unproven, rejection of changed samples and pairs, and zero production writes.
- Operational acceptance requires a new per-pair result or documented veto on all 144 with transitions, regressions, error categories, proof and preservation checked. Report reachable sites separately from identity recoveries.
- Next action for the lead is a controlled live comparison from the backed-up operator installation. Investigate every lost verification. Record the aggregate results in the audit before a release decision.

## ATLAS-WO-002 · V4.1 discovery and employer relevance

**Implementation under review. Full graph and independent evidence evaluation pending.** Rank observed domains across TLDs by legal name, brand and acronym. Assess reverse Impressum lookup with attributable offline evidence. Compare registration, court and address. Treat group relationships and employer relevance separately.

- Exercise exact, ambiguous, conflicting, parent-only and missing evidence with fixtures. Preserve provenance and negative labels. Keep candidate rankings out of the production tables.
- Measure incremental unique coverage on the same 1,000 entities using the cached graph and permitted evidence. Review ambiguous cases and check false matches before considering integration. Do not equate proposed leads with verified coverage.
- Next action for the lead is to run the cached graph, audit new leads against primary evidence and record any gaps. V4.1 can run offline independently of V4 live availability. It cannot change the comparison cohort.

## Future order template

Copy into a new entry. Give it a unique ID, date, assigned engineer, base SHA, objective, exclusions, protected data, acceptance measurements, dependencies, test commands, rollback, PR and current status. At handoff record what changed, what remains, who acts next and any release decision. Preserve earlier outcomes and append corrections with dates.
