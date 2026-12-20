# Engineering walkthrough

## Business boundary

One reusable employer index serves many candidates. Repeating registry reconciliation, website identification and technology extraction per candidate wastes requests and repeats identity mistakes. System 01 records observable facts and uncertainty. System 02 should rank employers using a separate candidate store. System 03 must recheck the actual vacancy, location, language and eligibility at decision time. A registered office is not proof of workplace location. A company with no readable board remains eligible for discovery.

## Data flow

```mermaid
flowchart TD
  A[4 snapshot parts + manifest] --> B[Validate and normalize]
  B --> C[(Entity registry)]
  D[Wikidata / CORDIS / local CSV] --> E[Join by LEI or unique name + place]
  E --> C
  C --> F{Active}
  F -- No --> G[Retain for audit]
  F -- Yes --> H[(Durable task queue)]
  H --> I[Parallel discovery workers]
  I --> J{Identity evidence}
  J -- Conflict --> K[Review]
  J -- Missing --> L[Unresolved]
  J -- Match --> M[Bounded content and ATS reads]
  M --> N[Extract signals and source URLs]
  M -- Temporary error --> O[Bounded retries]
  O --> H
  K --> P[Single commit coordinator]
  L --> P
  N --> P
  P --> Q[(Facts, attempts and profiles)]
  Q --> R[Atlas map and local API]
  Q --> S[CSV and JSON]
  R --> T[Future matching and live-job consumers]
```

## Decision record

| File / decision | Reason and trade-off |
|---|---|
| registry.py, gzip, csv, hashlib | Stream four inputs and check manifest, bytes, schema width, row counts, status totals, LEI and UUID uniqueness. A dataframe is unnecessary for this projection. Original 59 fields stay available in the archives. Snapshot replacements require a separate installation and deliberate migration. |
| schema.sql, SQLite WAL | Local transactions and simultaneous readers without administering a database server. One writer serializes all mutations. PostgreSQL and server-side leases would be warranted for multi-host operation. |
| engine.py, ThreadPoolExecutor | Work is predominantly network I/O. Threads reuse synchronous TLS, parsers and source code. Settings cap concurrency, host pacing still wins. The default eight workers do not imply eight requests per second to the same host. |
| engine.py, task and attempt | Task LEI is unique. The OS file lock excludes other coordinators. A crash leaves running rows that the next exclusive owner requeues. A result, evidence upsert, attempt and task removal commit together. Recovery is per entity, not per HTML element. A network read may repeat. Completed tasks stay out of the initial queue. |
| enrich.py | Resolve exact LEI first. Reject conflicting given IDs. Fallback requires a unique normalized legal name with matching city or postcode. Local reviewed corrections take precedence. No guessed domain is accepted just because its spelling resembles a company. |
| network.py | Public HTTPS GET only. Check resolved addresses and redirect destinations, pin the TLS connection to an allowed address, enforce response bounds, inspect robots rules for HTML and slow requests per host. Public APIs use host allowlists. No JS execution, CAPTCHA workarounds, credentials or interactive browsing. Some JS-only sites will need manual review. |
| research.py | A second SQLite file caches compressed successful responses. A lock coalesces identical requests. Bound defaults of 384 MB of compressed payload and 24 hours reduce repeat downloads. Disk overhead and SQLite free pages can exceed this budget. Remove cache.db only while idle. |
| portals.py | Small adapters for public Ashby, Greenhouse US, Lever, Lever EU and Personio feeds, HTML links and JobPosting JSON-LD. Parse up to 100 roles as dated evidence. Embedded providers or generic career navigation can be missed. Never treat a generic landing page as a verified live vacancy. |
| taxonomy.py + language.py | 18 broad browsing categories. Keyword rules on existing industry or legal names then site excerpts. A bilingual TF-IDF cosine classifier uses category descriptions, requires two shared terms, similarity ≥0.30 and margin ≥0.10. These starting thresholds need calibration. A model signal is evidence for review, not a probability, validated industrial code or generative AI analysis. No private content goes to an LLM. |
| api.py and atlas.py | Versioned JSON plus CSV to decouple future consumers from schema changes. Bound to IPv4 loopback, Host check and per-process action token. Python HTTP server avoids dependency installation. Do not expose it on a network or treat it as a production SaaS gateway. |
| web/ | English HTML/CSS/JS with local SVG boundaries. State shading and selected city anchors avoid external geocoding and hundreds of thousands of markers. Directory search covers every city label and permits paging. Rendering is at regional level. |
| demo.py and tests/fixtures.py | Use the real parser and coordinator with isolated fixture pages for reproducible success, conflict and failure. The static preview shows up to 12 real rows per selected city and the actual totals. It can be opened without Python. |

## State transitions and refresh

A first online run processes bulk sources, then creates all active tasks. Priority favours candidate domains and existing board leads. Workers take the next due tasks automatically. Pending → running → terminal outcome, or back to queued with an exponential delay. The default retry limit is three total attempts, delays 10 and 20 seconds. An unfinished queue resumes before a fresh import. Bulk import errors roll back the source transaction and appear in the event list. Repeated discovery errors or a denial on shared discovery pause dispatch. An individual forbidden site is not retried within that attempt cycle. Other workers drain before exit. A process killed during a bulk transaction redoes that source.

| Stored result | Meaning | Next due |
|---|---|---|
| excluded | Ceased or unknown registry status, retained | No automatic web task |
| pending | No completed evaluation yet | Initial |
| complete | Site identity matched, industry present, career feed readable and no recorded page warning | 90 days by default |
| partial | Some useful evidence but at least one core check incomplete | 30 days |
| review | Conflicting candidates, identity not established or cross-domain redirect | 30 days |
| unresolved | No accepted candidate domain | 30 days |
| failed | A necessary read failed or was refused | 7 days |

Complete describes the core fields, never all possible attributes. Data from a prior attempt can remain after a failure, including old sector, scope, URL or role information. Compare the attempt times with the last_seen on each fact. Readable and verified reset on failure. Cached responses can be reused up to the configured TTL. Evidence timestamps describe processing time. Use fresh source checks for high-impact decisions.

## Practical performance

The first online sweep is potentially long. The host gate defaults to at least 1.3 seconds between request starts. If every active record required even one uncached request to the same Wikidata host, 236,340 × 1.3 seconds is about 85.3 hours of spacing alone. Extra entity lookups, policies, downtime and retry budgets can add days. This is a scenario, not a completion forecast. Prefer licensed bulk feeds in imports/ for large-scale domain discovery. The initial SPARQL join has a 50,000 result-row ceiling, possibly multiple rows per organization. CORDIS covers research participants. Neither is exhaustive. There is no general search-engine scraper.

Monitor active coverage, review rates, false matches in a stratified audit, and sources failing by host. The rate meter uses the last 101 terminal timestamps for the current run. Short samples are noisy. Pause and export before making corrections. An incremental update here means rechecking due active entities and local source updates within this snapshot. No automatic registry replacement occurs.
