# Atlas v1 · local integration contract

Use UTF-8. Run the server locally. Read from http://127.0.0.1:8787/api/v1 with GET. Consumers should avoid dashboard control routes. There is no remote authentication. A multi-user backend requires a separate security and tenancy design.

| Endpoint | Output |
|---|---|
| /summary | Counts for total, active, verified, sourced, readable plus state, city and sector dictionaries. Aggregations use all current filters. |
| /filters | Distinct state, form, sector, provider, scope values present in this installation. |
| /companies?after=&limit=100 | Stable ascending LEI page. The presence of after, even empty, activates this mode. Response contains items, more and next. Pass next back as after until more is false. Use a paused database for a consistent multi-page export. |
| /companies?city=M%C3%BCnchen&offset=0&limit=30 | Alphabetical browsing, tie-break by LEI. Default 30, maximum 250. |
| /companies/{lei} | One local profile including facts, source links, dates and last 30 attempts. Unknown LEIs return 404. |
| /progress | Last run, remaining queue by phase, outcomes across active records, current coverage, throughputs and recent events. The active flag only describes tasks started in this web process. |

The summary and list accept exact city, state, status, form, sector, result, provider and scope. q performs a normalized substring search of entity text, raw industry, historical fact values and website, or exact LEI, UUID or postcode. Use URL encoding. parent accepts de, other and unknown. proof accepts site, board, source, hint, unlinked, candidate and inferred. Empty values disable a filter. Operations and ownership are independent. Registered office in Germany cannot establish that an organization operates only in Germany.

## Example consumer

```python
import json
from urllib.parse import urlencode
from urllib.request import urlopen

base = 'http://127.0.0.1:8787/api/v1/'
def read(path):
    with urlopen(base + path, timeout=60) as response:
        return json.load(response)

query = dict(after='', status='active', proof='board', limit=100)
while True:
    page = read('companies?' + urlencode(query))
    for company in page['items']:
        print(company['lei'], company['board'], company['provider'], company['checked'])
    if not page['more']:
        break
    query['after'] = page['next']
```

## Entity model

A company is identified by its LEI (string) and company UUID. One company may have many fact observations, attempts and external joins. The projected website and board are the selected sources. Additional discovered career links remain facts. Board URLs may repeat across companies. A shared board is not evidence that every vacancy belongs to every group entity. Deduplicate fetches by provider and canonical URL in System 03, retain attribution confidence for each employer. Do not select solely on raw website or board presence.

Facts are keyed by LEI, kind, value, URL and basis. Corrections can coexist with older observations. Confidence labels include observed, matched, candidate, linked, reviewed, inferred and signal. None are numerical probabilities. Search includes history. Display last_seen to users. Use a dated feed recheck for current openings. UTC timestamps are ISO strings. The due field is Unix time in seconds. Empty strings and Unknown represent missing evidence. Flags 0 and 1 are integers.

System 02 can use products, projects, industry, technologies, role families and recency plus verified office and ownership information. Keep a separate discovery path for low-information entities. System 03 should prioritize readable sources, mark failed polls separately from closures and check each original posting. Never treat a technology mention as an open job, an English site as a language waiver, or an industry label as eligibility.

## Offline exchange

Export writes six files to output/. companies.csv holds the profile projection, facts.csv supplies the long-form signals, evidence.csv the bulk joins, attempts.csv the research audit, exceptions.csv the unresolved active set and summary.json the aggregate progress. Each file is replaced atomically. Export while idle, wait for the full set before reading. CSV encoding is UTF-8 BOM, comma separator. Read postal codes and identifiers as text. Potential spreadsheet formula prefixes get an apostrophe in CSV. JSON retains the original strings.

## Maintenance

Backup state/ only after closing the server and CLI. Keep settings, imports and input manifest with the backup. The disposable cache can be removed when idle. Restore the entire state directory to a separate copy of the same version. Never replace a live database or sync a live WAL. Keep the four gzip files intact. If a replacement manifest is required, create a new workspace and migrate reviewed data by exact identifiers after schema verification. A fresh copy will not deduplicate against a different installation.

## V3 additions

GET /api/v1/benchmark returns the frozen frame, per-source batch health and sample attribution, pool, metrics, targets (gates), accepted, last probe throughput, promoted count and preservation counts for the last non-publishing check. Fractions use 0–1. Missing denominators produce null. Counts in pool cover source-linked companies across the full registry, including existing sites. Sample membership is fixed before acquisition. The progress endpoint continues to describe the production queue. Only verify promotes V3 evidence. A successful check outside an existing task can create an attempt with a null run. Its V3 history is recorded in checks.csv.

output/benchmark/ contains sample.csv (frozen membership plus current decisions), sources.csv (batch history), leads.csv (latest successful proposals), checks.csv (all site checks) and summary.json. Each file is replaced separately. Read after the writer finishes. Source strings are untrusted. CSV text is escaped for common spreadsheet formula prefixes. Never use leads.csv as the verified employer index.
