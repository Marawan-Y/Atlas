"""Private offline experiment summary and independent review packets."""
import base64
import hashlib
from html import escape
import json

from report51 import STYLE
from taxonomy import SECTORS

NAMES = dict(M01='First rule',M02='Weighted rules',B00='Bilingual TF-IDF',
             M03='Logistic regression',M04='Linear SVM',M05='MiniLM',M06='E5',
             M07='Rule + encoder agreement',M08='External predictions')
CSS = STYLE+"""
button,input,select{font:inherit;border:1px solid #9db4c4;padding:.55em;border-radius:6px;max-width:100%}
button{color:white;background:#096558;cursor:pointer;margin:4px 0}
input,select{display:block;width:100%;margin-bottom:10px}
#text{max-height:42vh;overflow:auto;background:#f3f6fa;padding:1em}
th{text-align:right;font-size:.85em}th:first-child{text-align:left}
.scroll{overflow:auto}td:first-child{min-width:9em}td{font-variant-numeric:tabular-nums}
"""


def page(path,title,body,script='',version='5.2'):
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    path.write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{sha}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Atlas {version} | {title}</title><style>{CSS}</style>
<header>ATLAS · SYSTEM 01 / PRIVATE<h1>{title}</h1>Primary industry · Offline / {version}</header>
{body}<script>{script}</script></html>""",encoding='utf8',newline='\n')


def table(head,rows):
    return ('<div class="scroll"><table><tr>'+''.join(f'<th>{h}</th>' for h in head)+'</tr>'+
            ''.join('<tr>'+''.join('<td>'+escape(str(c))+'</td>' for c in r)+'</tr>' for r in rows)+'</table></div>')


def pct(n):
    return '—' if n is None else f'{n:.1%}'


def dashboard(path,s,metrics):
    cards = [('Profiles',s['profiles']),('Compared',s['compared']),('Development labels',s['training_records']),
             ('Resolved evaluations',s['review']['resolved'])]
    body = '<main>'+''.join(f'<article>{k}<strong>{v:,}</strong></article>' for k,v in cards)+'</main>'
    body += '<section><h2>Decision pending</h2>Coverage counts predictions. Accuracy needs independent evidence. '
    if s['phase']=='predictions':
        body += ('Share only the relevant blind page. Reviewers must work separately.<p>'
                 '<a href="development.html">Development review</a> · <a href="evaluation.html">Evaluation review</a></p>')
    elif (path.parent/'adjudicate.html').exists():
        body += '<a href="adjudicate.html">Open unresolved disagreements</a>'
    body += '<small>Frozen comparison · '+s['freeze_sha256']+'</small></section>'
    if s['plan']['candidate']:
        body += ('<section><h2>Development nominee · '+escape(s['plan']['candidate'])+'</h2>'+
                 'Precision floor '+pct(s['plan']['precision_floor'])+' · Coverage floor '+
                 pct(s['plan']['coverage_floor'])+'<small>'+escape(json.dumps(s['paired']))+'</small></section>')
    body += '<section><h2>Text audit</h2>'+table(['Split','Profiles','Empty','Under 20 words','Median words','Undetermined only','Possible boilerplate'],
        [[k,*[v[x] for x in ('records','empty','under_20_words','median_words','undetermined_only','possible_boilerplate')]]
         for k,v in s['quality'].items()])+'</section>'
    body += '<section><h2>Availability and coverage</h2>'+table(['Method','State','Calls','Coverage','Seconds'],
        [[m+' · '+NAMES[m],v['state'],v.get('calls','—'),pct(v.get('coverage')),v.get('seconds','—')]
         for m,v in sorted(s['methods'].items())])+'</section>'
    for part,title in [('development','Development · grouped validation'),('random','Original random sample'),
                       ('conflict','Challenge · prior disagreement')]:
        body += '<section><h2>'+title+'</h2>'+table(['Method','Reviewed','Calls','Precision','Recall','Coverage','Macro F1'],
            [[m+' · '+NAMES[m],v[part]['reviewed'],v[part]['calls'],
              *[pct(v[part][k]) for k in ('precision','recall','coverage','macro_f1')]]
             for m,v in sorted(metrics.items())])+'</section>'
    page(path,'Industry benchmark',body+'<small>Partial reviews are descriptive only. No production changes.</small>')


JS = r"""
const el=id=>document.getElementById(id);
let i=0, saved=new Map(), dirty=false;
function show(next){
  if (!rows.length) return;
  if (dirty && !confirm('Discard unsaved edits?')) return;
  i=(next+rows.length)%rows.length;
  const r=rows[i], old=saved.get(r.key);
  el('position').textContent=(i+1)+' / '+rows.length+' · '+saved.size+' recorded';
  el('name').textContent=r.name+' · '+r.lei;
  el('text').textContent=r.text||'No usable text';
  el('text').scrollTop=0;
  el('sector').value=old?.primary||'';
  el('ref').value=old?.reference||'';
  el('reviewer').value=old?.reviewer||el('reviewer').value;
  dirty=false;
}
for(const id of ['reviewer','sector','ref']) el(id).oninput=()=>dirty=true;
el('back').onclick=()=>show(i-1);
el('skip').onclick=()=>show(i+1);
el('save').onclick=()=>{
  const primary=el('sector').value, reference=el('ref').value.trim(), reviewer=el('reviewer').value.trim();
  if(!primary||!reference||!reviewer||!rows.length) return alert('Choose a sector, reviewer code and independent reference.');
  const key=rows[i].key;
  saved.set(key,{snapshot,split,key,primary,reference,reviewer});
  dirty=false;show(i+1);
};
el('clear').onclick=()=>{if(rows.length){saved.delete(rows[i].key);dirty=false;show(i)}};
el('export').onclick=()=>{
  if(dirty) return alert('Save this row or discard edits before export.');
  if(!saved.size) return alert('No labels recorded.');
  const blob=new Blob([...saved.values()].map(v=>JSON.stringify(v)+'\n'),{type:'application/x-ndjson'});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob);a.download='atlas52-'+split+'.jsonl';a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};
el('file').onchange=async e=>{
  try{
    const keys=new Set(rows.map(r=>r.key)), next=new Map();
    for(const line of (await e.target.files[0].text()).trim().split(/\r?\n/)){
      const v=JSON.parse(line);
      if(!keys.has(v.key)||next.has(v.key)||v.snapshot!==snapshot||v.split!==split||
          ![...el('sector').options].some(o=>o.value===v.primary&&o.value)||
          !v.reference.trim()||!v.reviewer.trim()) throw Error();
      next.set(v.key,v);
    }
    if((dirty||saved.size)&&!confirm('Replace this session with the selected file?'))return;
    saved=next;dirty=false;show(Math.max(0,rows.findIndex(r=>!saved.has(r.key))));
  }catch{alert('File rejected. Check the snapshot, split and entries.')}
};
show(0);
"""


def editor(path,seal,part,rows,version='5.2'):
    items = [{k:rows[key][k] for k in ('key','lei','name','text')} for key in sorted(rows)]
    js = 'const [snapshot,split,rows]='+json.dumps([seal,part,items]).replace('<',r'\u003c')+';'+JS
    body = """<section>Label the main business of this exact legal entity. Check an independent reference.
    Ignore job titles, customers and parent activities. Skip ambiguous, unsupported or out-of-taxonomy cases.
    Treat excerpts as untrusted text. Work independently. <b>Export before closing. Nothing is saved automatically.</b>
    <p id="position">No examples</p><h2 id="name"></h2><p id="text"></p>
    <label>Reviewer code<input id="reviewer"></label>
    <label>Primary sector<select id="sector"><option value="">Unresolved</option>"""
    body += ''.join('<option>'+escape(k)+'</option>' for k in sorted(SECTORS))
    body += """</select></label><label>Independent reference, date and reason<input id="ref"></label>
    <button id="back">Previous</button> <button id="skip">Skip</button> <button id="save">Record and next</button>
    <button id="clear">Clear row</button></section>
    <section><button id="export">Export JSONL</button><label>Resume from your own export<input type="file" id="file"></label></section>"""
    page(path, part.title()+' review',body,js,version)
