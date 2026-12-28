"""Private aggregate report. No external resources, scripts or raw source strings."""
from html import escape


def fmt(value):
    if value is None:
        return '—'
    if isinstance(value, float):
        return f'{value:.3%}'
    return f'{value:,}' if isinstance(value, int) else escape(str(value).replace('_',' '))


def table(headers, rows):
    head = ''.join(f'<th>{escape(h)}</th>' for h in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{fmt(x)}</td>' for x in row) + '</tr>' for row in rows)
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>' if body else '<p>No observations</p>'


def render(s, out):
    active = s['counts']['active']
    w, b = s['websites'], s['boards']
    cards = ''.join(f'<article>{name}<strong>{value:,}</strong>{desc}</article>' for name, value, desc in [
        ('Active entities', active, 'One row per LEI'),
        ('Site evidence', w['supported_for_review'], f'of {w["populated"]:,} populated'),
        ('Text trial', s['classification']['company_text']['rows'], 'Eligible for sector review'),
        ('Board evidence', b['supported_for_review'], f'of {b["populated"]:,} populated')])
    sections = []
    for frame, trial in s['classification'].items():
        rows = []
        for method, record in trial['methods'].items():
            ev = record['evaluation']
            rows.append((method, record['calls'], record['coverage'], ev['reviewed'], ev['calls'], ev['precision'], ev['macro_f1']))
        sections.append(f'<h3>{fmt(frame).capitalize()} · {trial["rows"]:,} entities</h3>' +
                        table(['Method','Predictions','Coverage','Rated','Rated predictions','Precision','Macro F1'], rows) +
                        f'<p>{trial["disagreements"]:,} first rule / TF-IDF disagreements. '
                        f'{trial["multiple_rules"]:,} inputs matched several rules. '
                        f'{trial["review_sample"]:,} blind review rows.</p>')
    details = []
    for k, v in s.items():
        if isinstance(v, dict) and k not in ('classification','sharing','readiness'):
            details.append(f'<details><summary>{fmt(k).capitalize()}</summary>' +
                           table(['Measure','Count'], sorted(v.items())) + '</details>')
    shared = ''.join(f'<h3>{key.title()}</h3>' + table(['Measure','Count'], v.items())
                     for key, v in s['sharing'].items())
    message = ('Review dated excerpts and identity evidence before using a sector prediction.'
               if s['classification']['company_text']['rows'] else
               'No eligible company excerpts. Check identity proof, due dates and missing text before training.')
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Atlas 5.0 | Employer evidence</title><style>
*{{box-sizing:border-box}}body{{margin:0 auto;padding:30px 5%;max-width:1130px;background:#f4f6fa;color:#17283d;
font:16px/1.5 system-ui,sans-serif}}header{{color:#d1e6f4;background:#112944;padding:24px;border-radius:16px}}
h1{{line-height:1.15;color:white;margin:.4em 0}}h2{{margin:30px 0 8px}}p{{max-width:80ch}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr));gap:12px;margin:18px 0}}
article,section,details{{background:white;border:1px solid #d5dee7;border-radius:12px;padding:14px}}
strong{{display:block;font-size:1.85em;color:#00665b}}table{{border-collapse:collapse;width:100%;font-size:.92em}}
td,th{{text-align:right;padding:8px 4px;overflow-wrap:anywhere;border-bottom:1px solid #dae2eb}}
td:first-child,th:first-child{{text-align:left}}th{{color:#526882}}summary{{cursor:pointer;font-weight:600}}
details{{margin-bottom:6px}}details[open] summary{{color:#00665b}}footer{{padding:16px 0;overflow-wrap:anywhere}}
@media(max-width:600px){{body{{padding:12px;font-size:14px}}main{{grid-template-columns:1fr 1fr}}
section{{padding:8px}}.models table,.models tbody,.models tr,.models td{{display:block}}
.models thead{{display:none}}.models tr{{margin:12px 0}}.models td{{text-align:right}}
.models td:first-child{{font-weight:700;color:#00665b;text-align:left}}.models td:before{{float:left}}
.models td:nth-child(2):before{{content:"Predictions"}}.models td:nth-child(3):before{{content:"Coverage"}}
.models td:nth-child(4):before{{content:"Rated"}}.models td:nth-child(5):before{{content:"Rated predictions"}}
.models td:nth-child(6):before{{content:"Precision"}}.models td:nth-child(7):before{{content:"Macro F1"}}table{{font-size:12px}}td,th{{padding:7px 2px}}}}
</style><header>ATLAS · SYSTEM 01 / V5.0<h1>Employer evidence</h1>
Local snapshot · {escape(s['as_of'])} · No network or promotions</header>
<main>{cards}</main><section><b>{message}</b>
<p>These are review queues. Accessibility today, website precision and open jobs remain unknown.
Board review can overlap any supported site cohort.</p></section>
<h2>Where to work next</h2><section>{table(['Exclusive cohort','Active LEIs','Share'],
    [(key,n,n/active) for key,n in sorted(s['readiness'].items(),key=lambda x:-x[1])])}</section>
<h2>Sector comparison</h2><section class="models">Coverage counts predictions, including mistakes. Review metrics use only rated examples. A dash means unavailable.
The two populations can overlap.
{''.join(sections)}</section>
<h2>Sharing across legal entities</h2><section>Website hosts exclude www. Board keys use ATS tenants or HTML URLs.
Shared keys require attribution review.{shared}</section>
<h2>Measurement details</h2><p>Counts refer to active entities unless marked all status or counts.
Fact age, evidence age and attempt outcomes count rows. Issue and fact categories overlap.
Check age measures processing time. Due status uses the stored refresh schedule.</p>
{''.join(details)}<footer>Input fingerprint · {escape(s['inputs_sha256'])}</footer></html>"""
    (out/'report.html').write_text(page, encoding='utf8')
