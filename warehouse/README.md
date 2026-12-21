# Optional local sources for V3

Put permitted copies here, outside imports/. Run `python atlas.py benchmark` for an offline comparison. Local files, review labels, state and outputs are ignored by Git. Never store secrets in source URLs. Do not copy approved.csv here.

| File suffix | Contents |
|---|---|
| .csv or .csv.gz | UTF-8 header `lei,name,city,postcode,country,website,source`. Exact LEI or unique legal name with matching city or postcode. Use country DE. If supplying both city and postcode both must match. Use original HTTPS proof URLs. |
| .zip | CORDIS CSV archive including the organisation or participant file. |
| .ror.zip or .ror.jsonl | ROR v2 release ZIP with JSON array, or one v2 record per line. |
| .datenanfragen.zip | [Datenanfragen repository archive](https://codeload.github.com/datenanfragen/data/zip/refs/heads/master). |
| .osm.csv or .osm.csv.gz | German OpenStreetMap export with `@type,@id,official_name,name,addr:city,addr:postcode,addr:country,website,contact:website`. Use a Germany extract and respect ODbL attribution and any further obligations. |
| -domain-vertices.txt.gz | Common Crawl domain-level graph vertices. Tab-separated numeric ID, reversed domain, host count. Atlas reads .de only. Use the original release name. |
| .wikidata.json.gz or .wikidata.json.bz2 | Optional line-oriented Wikidata JSON array dump. Only P1278 and P856 pairs with an exact LEI are used. Very large, never downloaded automatically. |
| reviews.csv | Reserved. Copy output/benchmark/sample.csv under this name and fill correct only for independently checked rows. Keep LEI and domain unchanged. 1 = confirmed, 0 = wrong, blank = undecided. Use UTF-8 comma CSV and treat LEIs as text. Run `python atlas.py score`. |

A local source is identified by its filename. Change its modification time or size to reprocess a corrected edition under the same name. The last successful batch stays active after a failed refresh or file removal. Old batches remain in the database. Using different names for identical data inflates raw source overlap. Only named built-in datasets contribute to the automatic source count. No local import authorizes email, outreach or submission.
