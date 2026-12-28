"""Generate a self-contained, private, read-only review page without scripts."""
import json
from html import escape

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f2f5f6;color:#152e3a;font:16px/1.5 system-ui,sans-serif}
main{width:min(1080px,94%);margin:28px auto}header,section{padding:clamp(16px,3vw,34px);border-radius:14px}
header{background:#102f3c;color:white}header p{color:#c6dce1;margin:8px 0}
h1,h2,p{margin:0 0 10px}h1{font-size:clamp(24px,4vw,36px)}h2{font-size:21px}
small{font-size:12px;letter-spacing:1px;font-weight:650}header small{color:#78e1cc}
section{margin-top:16px;background:white;border:1px solid #dfe6e9}
.grid,.pair{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.grid{margin-top:20px}.grid div{border-top:1px solid #54808a;padding-top:10px}
b{display:block;font-size:26px;font-variant-numeric:tabular-nums}strong{color:#126454}
.pair{grid-template-columns:1fr 1fr;padding:12px}.pair div{background:#f0f5f6;padding:14px;border-radius:8px}
summary{cursor:pointer;padding:12px 0;font-weight:600}details{border-top:1px solid #dde5e8}
code{font-size:13px}article,details,.pair div{min-width:0;overflow-wrap:anywhere}
span{font-size:13px;color:#516875}article{margin-top:20px}footer{margin:18px 0;color:#516875;font-size:13px}
@media(max-width:630px){.grid,.pair{grid-template-columns:1fr}.grid b{display:inline;margin-right:8px}}
"""


def card(row):
    fields = [row['name'],row['street'],row['postcode']+' '+row['city'],
              row['reg_no'].strip() or 'Register number unavailable',row['authority'],
              row['lei_status']]
    return ('<div>'+'<br>'.join(escape(v) for v in fields)+'<br><code>'+escape(row['lei'])+
            '</code><br><span>'+escape(row['part'])+' · row '+str(row['ordinal'])+'</span></div>')


def render(summary,out):
    info, review = summary['partition'],summary['review']
    status, groups = summary['registration_status'],summary['collisions']
    with (out/'review.jsonl').open(encoding='utf8') as stream:
        active = [r for r in map(json.loads,stream) if r['left']['status']==r['right']['status']=='active']
    sections = []
    for label in ('register collision','incomplete register keys','different register keys','recorded succession'):
        items = [r for r in active if r['assessment']==label]
        if not items:
            continue
        sections.append(f'<article><h2>{label.capitalize()} · {len(items)}</h2>')
        for r in items:
            a,b = r['left'],r['right']
            place = a['city'] if a['city']==b['city'] else a['city']+' / '+b['city']
            match = 'postal address' if 'name_address' in r['reasons'] else 'locality'
            if r['priority']=='1_register_conflict':
                match = 'registration'
            sections.append(f"""<details><summary>{escape(a['name'])}
                <span> · {escape(place)} · {match}</span></summary>
                <div class="pair">{card(a)}{card(b)}</div></details>""")
        sections.append('</article>')
    text = f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>Atlas 4.4 | Registry audit</title><style>{STYLE}</style>
    <main><header><small>ATLAS &nbsp; / &nbsp; SYSTEM 01 &nbsp; / &nbsp; V4.4</small>
    <h1>Registry audit</h1><p>Germany · 8 December 2026 snapshot · Private review</p>
    <div class="grid"><div><b>{summary['reconciled']:,}</b>Records reconciled</div>
    <div><b>{info['canonical']:,}</b>Active legal identities</div>
    <div><b>{review['active_pairs']:,}</b>Active pairs to inspect</div></div></header>
    <section><h2>Identity checks</h2>
    <p><strong>{groups['authority_register']['groups']:,} repeated authority keys</strong> across
    {summary['coverage']['register_usable']:,} usable registrations. A key combines authority,
    register type and number. {groups['name']['members']:,} records share a normalized name.</p>
    <p>{info['history']:,} ceased identities remain in history.
    {info['quarantine']:,} records are set aside, including {status.get('DUPLICATE',0):,}
    marked DUPLICATE and {status.get('ANNULLED',0):,} marked ANNULLED by the source.
    No records were merged or removed.</p></section>
    <section><h2>Review active pairs</h2><p>Expand a pair to compare identities.
    Check official records before linking companies. A shared address does not establish a common employer.</p>
    {''.join(sections)}</section>
    <footer>All {review['pairs']:,} pairs are in review.jsonl. Source row numbers exclude the header.
    Website evidence and hiring relationships are outside this audit.</footer></main></html>"""
    with (out/'report.html').open('x',encoding='utf8') as stream:
        stream.write(text)
