"""Static profile explorer. No active source links, scripts, trackers or remote resources."""
from html import escape

STYLE = """
*{box-sizing:border-box}body{margin:auto;padding:24px 4%;max-width:1120px;background:#f3f6fa;color:#192f45;
font:16px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}header{background:#102e47;color:#d5f3f1;padding:24px;
border-radius:16px}h1{color:white;line-height:1.15;margin:10px 0}main{display:grid;grid-template-columns:repeat(auto-fit,
minmax(min(185px,100%),1fr));gap:10px;margin:16px 0}article,section,details{background:white;border:1px solid #d5e0ea;
padding:14px;border-radius:12px;margin:6px 0}strong{color:#08685a;display:block;font-size:1.8em}summary{cursor:pointer;
font-weight:650}small{display:block;color:#546678}a{color:#005d72;font-weight:600}li{margin:8px 0}
table{width:100%;border-collapse:collapse}td{padding:6px;border-bottom:1px solid #dae2eb}td+td{text-align:right}
@media(max-width:600px){body{font-size:14px;padding:12px}main{grid-template-columns:1fr 1fr}section,details{padding:9px}}
"""


def page(path, title, stamp, body):
    path.write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Atlas 5.1 | {escape(title)}</title><style>{STYLE}</style>
<header>ATLAS · SYSTEM 01 / PRIVATE<h1>{escape(title)}</h1>Frozen evidence · {escape(stamp)}</header>
{body}</html>""",encoding='utf8')


def profile(p):
    def source(i):
        r = p['references'][i]
        return escape(' · '.join([r['origin'],r['basis'],r['confidence'],r['date'],r['source']]))
    flag = ' · Sector conflict' if p['sector_conflict'] else ''
    body = f'<details><summary>{escape(p["name"])}{flag}</summary><small>{escape(p["lei"])}</small>'
    body += '<h3>Clean text</h3>' if p['segments'] else '<p>No text survived cleaning.</p>'
    for s in p['segments']:
        body += f'<p><b>{escape(s["language"])}</b> {escape(s["text"])}</p>'
        body += ''.join(f'<small>{source(i)}</small>' for i in s['refs'])
    if p['suggestions']:
        body += '<h3>Keyword mentions for review</h3>'
        for s in p['suggestions']:
            body += f'<p>{escape(s["dimension"])} · {escape(s["value"])}</p>'
            body += ''.join(f'<small>{source(i)}</small>' for i in s['refs'])
    body += '<details><summary>Recorded evidence</summary>'
    for dim, items in p['evidence'].items():
        if items:
            body += f'<h4>{escape(dim.replace("_"," ").capitalize())}</h4>'
            for item in items:
                body += f'<p>{escape(item["value"])}</p><small>{source(item["ref"])}</small>'
    return body+'</details></details>'


def render(s,out,records):
    index = sorted(records(out/'profiles.jsonl'),key=lambda p:(p['name'].casefold(),p['lei']))
    links = []
    for i in range(0,len(index),75):
        group = index[i:i+75]
        filename = f'companies-{i//75+1:03d}.html'
        title = f'Companies {i+1}–{i+len(group)}'
        links.append(f'<li><a href="{filename}">{title}</a> · {escape(group[0]["name"])} — '
                     f'{escape(group[-1]["name"])}</li>')
        page(out/filename,title,s['as_of'],'<p><a href="report.html">Return to summary</a></p>'
             '<p>Historical evidence only. Keyword matches are unconfirmed. Keep this view away from blind reviewers.</p>'
             + ''.join(profile(p) for p in group))
    cards = ''.join(f'<article>{k}<strong>{v:,}</strong></article>' for k,v in [
        ('Profiles',s['profiles']),('With clean text',s['usable_text']),
        ('Blind review rows',s['review']['distinct']),('Sector conflicts',s['review']['conflicts'])])
    body = f'<main>{cards}</main><section>'
    if not index:
        body += '<p>No eligible text in this installation.</p>'
    body += (f'<b>{s["review"]["random"]} sampled profiles · {s["review"]["overlap"]} conflicts in sample</b>'
             '<p>Additional conflicts are challenge examples. Keep their results separate. '
             'No sector has been independently rated in this export.</p></section>'
             '<h2>Profiles by legal name</h2><ol>'+''.join(links)+'</ol>'
             '<h2>Feature coverage</h2><p>Counts overlap. Language describes the excerpt only. '
             'The und category contains uncertain passages. Exclusions count observations or segments.</p>')
    for field in ('language_presence','split','field_presence','suggested_dimensions','exclusions'):
        body += '<details><summary>'+field.replace('_',' ').capitalize()+'</summary><table>'
        body += ''.join(f'<tr><td>{escape(k.replace("_"," "))}</td><td>{v:,}</td></tr>'
                        for k,v in s[field].items())+'</table></details>'
    page(out/'report.html','Company intelligence',s['as_of'],body)
