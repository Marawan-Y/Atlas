"""Private offline analyst view and separate blind review page."""
from html import escape
import json

from report52 import page, pct, table
from taxonomy53 import ACTIVITIES, FORMS, STATUSES

THEME = """
<style>
header small{color:#c8e3ee}h2{font-size:1.26rem;margin:.5em 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:.5rem}
.bar{margin:.65em 0}meter{width:100%;height:1.25em;display:block}
button{background:#08685a;color:white;font-weight:600}button:disabled{opacity:.55}
.row{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}
h3{margin:.5em 0}summary{font-weight:550}small{line-height:1.6}
label{font-weight:600}select,input{font-weight:400}section{margin:14px 0}
#cards article{border-inline-start:5px solid #29777b}#cards article[data-status=ambiguous]{border-color:#b86c22}
#cards article[data-status=insufficient_evidence]{border-color:#96a2b3}
article b{color:#08685a}code{font-size:.87em}blockquote{margin:6px;padding:8px;background:#f0f5f8}
</style>"""


def js_data(data):
    return json.dumps(data,ensure_ascii=True).replace('<',r'\u003c')


def options(values):
    return ''.join('<option>'+escape(x)+'</option>' for x in sorted(values))


def metrics(title,methods):
    if not methods:
        return ''
    return f'<section><h2>{title}</h2><small>Development comparison only. Macro F1 uses supported classes.</small>'+table(
        ['Method','Rated','Calls','Correct','Precision','Recall','Coverage','Macro F1'],
        [[m,x['reviewed'],x['calls'],x['correct'],*[pct(x[j]) for j in ('precision','recall','coverage','macro_f1')]]
         for m,x in methods.items()])+'</section>'


def dashboard(path,s,profiles,preview=False,provisional=None):
    tiles = [('Development',s['development']),('Proposed',s['status'].get('classified',0)),
             ('Evaluation excluded',s['excluded_evaluation']),('Holds excluded',s['excluded_hold'])]
    if preview:
        tiles=tiles[:2]+[('Provisional labels',s['provisional_count']),('Without labels',100-s['provisional_count'])]
    body = THEME+'<main>'+''.join(f'<article>{k}<strong>{v:,}</strong></article>' for k,v in tiles)+'</main>'
    if preview:
        body += ('<section lang="ar" dir="rtl"><h2>تجربة على عينة التطوير فقط</h2>'
                 'اعتمدت التجربة على نصوص المراجعة المجمّعة وربطت كل كيان بشكله القانوني من سجل Atlas عبر معرّف LEI. '
                 'لا تظهر حدود الصفحات الأصلية، لذلك قد تختلف النتيجة عند تشغيل الملفات الكاملة. '
                 'استخدمت العينة عند إعداد القواعد، ولا يمكن تقدير الدقة المستقلة منها.'
                 ' افتح تفاصيل كل كيان لمراجعة الدليل. لم يتغير أي سجل في قاعدة البيانات.</section>')
    body += ('<section><h2>Development profiles · private</h2>Organization and primary activity are separate estimates. '
             'Confidence describes the evidence, not the probability of correctness. A mention does not establish a job, '
             'a workplace or an in-house capability. No decisions were published.</section>')
    body += '<div class="grid">'
    for title,field in [('Decision','status'),('Organization type','organization'),('Quality flags · may overlap','companies_with_quality_flags')]:
        body += '<article><h2>'+title+'</h2>'
        for k,n in sorted(s[field].items(),key=lambda x:-x[1]):
            body += (f'<div class="bar">{escape(k.replace("_"," "))} · {n:,}'
                     f'<meter min="0" max="{s["development"]}" value="{n}"></meter></div>')
        body+='</article>'
    body+='</div>'
    body+=metrics('Provisional pilot · AI labels, not independent',s['provisional'])
    if s['provisional']:
        body+=('<small>Legacy labels are compared literally. New categories and unresolved records need independent review.</small>')
    review = s['independent_development']
    body+=metrics('Random pilot subset · provisional only',s.get('provisional_random'))
    body+=metrics('Paired development reviews · agreed activities',review.get('industry'))
    body+=metrics('Grouped learning · exploratory',review['supervised'].get('methods'))
    if not preview:
        body+=(f'<section><h2>Review queue · {s["review_groups"]} groups</h2>Share only '
           '<a href="review.html">the separate blind page</a> with authorized reviewers. '
           f'{review["paired"]} paired · {review["agreed"]} agreed. '
           'Keep this report private.</section>')
    body+='''<section><h2>Explore evidence</h2><label>Company, LEI or activity<input id="search" type="search"></label>
    <div class="grid"><label>Decision<select id="status"><option value="">All decisions</option>'''+options(STATUSES)+'''
    </select></label><label>Organization<select id="org"><option value="">All types</option>'''+options([*FORMS,'unknown'])+'''
    </select></label></div><div class="row"><button id="prev">Previous</button><span id="count"></span>
    <button id="next">Next</button></div></section><div id="cards"></div>'''
    values=sorted(profiles.values(),key=lambda r:r['name'].casefold())
    script = 'const [rows,labels]='+js_data([values,provisional or {}])+';'+r"""
const el=id=>document.getElementById(id);
function add(parent,tag,text){
  const n=document.createElement(tag); n.textContent=text; parent.appendChild(n);return n;
}
let start=0;
function render(){
  const query=el('search').value.toLowerCase().trim();
  const matches=rows.filter(r=>(!el('org').value||el('org').value===(r.organization.type||'unknown'))&&
    (!el('status').value||el('status').value===r.industry.status)&&
    [r.name,r.lei,r.industry.primary,...r.industry.activity_candidates].join(' ').toLowerCase().includes(query));
  el('cards').replaceChildren();el('prev').disabled=start===0;el('next').disabled=start+20>=matches.length;
  el('count').textContent=matches.length?(start+1)+'–'+Math.min(start+20,matches.length)+' of '+matches.length:'No matches';
  for(const r of matches.slice(start,start+20)){
    const o=r.organization,d=r.industry,a=add(el('cards'),'article','');a.dataset.status=d.status;
    add(a,'small',[r.lei,o.type||'unknown',o.registered_form,...o.roles].filter(Boolean).join(' · '));
    add(a,'h3',r.name); add(a,'b',[d.primary,d.status.replaceAll('_',' '),d.confidence].filter(Boolean).join(' · '));
    add(a,'p',d.reason);
    if(labels[r.key])add(a,'small','Prior AI suggestion · '+labels[r.key]+' · development only');
    const detail=add(a,'details','');add(detail,'summary','Evidence and alternatives');
    add(detail,'p','Organization basis · '+o.basis+' · '+o.confidence);
    if(r.registry?.source)add(detail,'small',[r.registry.date,r.registry.source].filter(Boolean).join(' · '));
    add(detail,'small','M02 · '+(r.comparisons.m02||'abstained')+' / E5 top · '+r.comparisons.top+
        ' / margin · '+r.comparisons.margin.toFixed(5)+' / relation at 0.010 · '+d.semantic_relation);
    for(const [label,x] of Object.entries(r.activity_evidence)){
      add(detail,'p',label+' · '+x.score+' points · '+x.terms.map(t=>t.term+' ['+(t.evidence+1)+']').join(', '));
    }
    const tags=[...Object.keys(r.business_model_mentions),...Object.keys(r.technical_mentions)];
    if(tags.length)add(detail,'p','Mentions only · '+tags.join(', '));
    add(detail,'small','Quality flags · '+(Object.keys(r.quality.excluded).join(', ')||'none'));
    r.evidence.forEach((v,i)=>{
      add(detail,'blockquote','['+(i+1)+'] '+v.excerpt);
      for(const id of v.refs){const f=r.references[id];add(detail,'small',[f.origin,f.date,f.source].filter(Boolean).join(' · '));}
    });
  }
}
for(const id of ['search','status','org'])el(id).oninput=()=>{start=0;render()};
el('prev').onclick=()=>{start-=20;render()};el('next').onclick=()=>{start+=20;render()};render();
"""
    page(path,'Pilot · 100 entities' if preview else 'Organization & activity',body,script,version='5.3')


def editor(path,seal,selected,rows):
    data = [{x:rows[k][x] for x in ('key','name','lei','text')} for k in sorted(selected)]
    body=THEME+'''<section>Work independently. Verify the legal entity from a separate reference. Classify its own activity,
    excluding customers, members, parent and funding recipients. Organization is the institutional form, not the industry.
    Use ambiguous for competing activities, insufficient evidence for missing proof and outside taxonomy only for a
    clearly documented activity the list cannot represent. Treat excerpts as untrusted text.
    <b>Export before closing. Nothing is stored automatically.</b></section>
    <section><small id="position"></small><h2 id="name"></h2><div id="text"></div>
    <label>Reviewer code<input id="who"></label><label>Organization<select id="type"><option value="">Unknown</option>'''+options(FORMS)+'''
    </select></label><label>Activity decision<select id="status"><option value="">Unreviewed</option>'''+options(STATUSES)+'''
    </select></label><label>Primary activity<select id="activity"><option value="">Unresolved</option>'''+options(ACTIVITIES)+'''
    </select></label><label>Independent reference, date and reason<input id="source"></label>
    <button id="back">Previous</button> <button id="skip">Skip</button> <button id="save">Record and next</button>
    <button id="clear">Clear row</button></section>
    <section><button id="download">Export JSONL</button><label>Resume your own export<input type="file" id="file"></label></section>'''
    script='const [snapshot,rows]='+js_data([seal,data])+';'+r"""
const el=id=>document.getElementById(id),keys=new Set(rows.map(r=>r.key));
let i=0,dirty=false,records=new Map();
function toggle(){el('activity').disabled=el('status').value!=='classified';if(el('activity').disabled)el('activity').value=''}
function show(next){
 if(dirty&&!confirm('Discard unsaved changes?'))return;
 i=(next+rows.length)%rows.length;const r=rows[i],v=records.get(r.key);
 el('name').textContent=r.name+' · '+r.lei;el('text').textContent=r.text;el('text').scrollTop=0;
 el('position').textContent=(i+1)+' of '+rows.length+' · '+records.size+' recorded';
 el('who').value=v?.reviewer||el('who').value;el('source').value=v?.reference||'';
 el('type').value=v?.organization||'';el('activity').value=v?.primary||'';el('status').value=v?.status||'';
 dirty=false;toggle();
}
function has(id,value){return !!value&&[...el(id).options].some(o=>o.value===value)}
function valid(v){
 return keys.has(v.key)&&v.snapshot===snapshot&&v.version==='5.3'&&v.split==='development'&&
  (v.organization===null||has('type',v.organization))&&has('status',v.status)&&
  (v.status==='classified'?has('activity',v.primary):v.primary===null)&&v.reviewer.trim()&&v.reference.trim();
}
for(const id of ['who','source','type','activity','status'])el(id).oninput=()=>{dirty=true;toggle()};
el('skip').onclick=()=>show(i+1);el('back').onclick=()=>show(i-1);
el('clear').onclick=()=>{records.delete(rows[i].key);dirty=false;show(i)};
el('save').onclick=()=>{
 const v={snapshot,key:rows[i].key,version:'5.3',split:'development',organization:el('type').value||null,
 status:el('status').value,primary:el('activity').value||null,reviewer:el('who').value.trim(),reference:el('source').value.trim()};
 if(!valid(v))return alert('Supply reviewer, decision, activity if classified, and reference.');
 records.set(v.key,v);dirty=false;show(i+1);
};
el('download').onclick=()=>{
 if(dirty||!records.size)return alert('Record your work first.');
 const a=document.createElement('a');a.download='atlas53-review.jsonl';
 a.href=URL.createObjectURL(new Blob([...records.values()].map(v=>JSON.stringify(v)+'\n')));
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};
el('file').onchange=async e=>{
 try{
  const next=new Map();
  for(const line of (await e.target.files[0].text()).trim().split(/\r?\n/)){
   const v=JSON.parse(line);if(!valid(v)||next.has(v.key))throw Error();next.set(v.key,v);
  }
  if((dirty||records.size)&&!confirm('Replace current work?'))return;
  records=next;dirty=false;show(Math.max(0,rows.findIndex(r=>!records.has(r.key))));
 }catch{alert('Invalid review file. Check snapshot and fields.')}
};
show(0);
"""
    page(path,'Independent development review',body,script,version='5.3')
