Drop permitted UTF-8 organisation CSV, CSV.GZ or CORDIS organisation ZIP files here. Columns are case-insensitive. Example header below. This folder can contain sensitive data. It is intentionally ignored by Git.

    lei,name,city,postcode,country,website,industry_text,source,projectid,products,technology,teams,roles,project,countries,employees,businessmodel,nace,languages

Exact LEI wins. Without an LEI only an unambiguous exact normalized legal name plus postcode or city joins. A supplied postcode and city must both match when both are given. Use DE for country. Use | inside multi-valued fields. Include an HTTPS evidence URL. If omitted, the audit uses the source label for added facts.

Only reviewed overrides belong in approved.csv. Keep one current row per LEI. Use the same headers plus careers_url,parentcountry,parent,operations. Use ISO country codes and the exact operation labels Multinational or Germany only when supported by independent evidence. The system treats these as operator assertions. Do not copy untrusted leads into this file. The file is applied last. Removal does not erase prior evidence. Import a correction to supersede the corresponding field. Run offline then due. A paused queue resumes before a new due sweep.
