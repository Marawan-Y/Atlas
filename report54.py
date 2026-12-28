"""Self-contained private report. No network resources or active source links."""
from base64 import b64encode
from hashlib import sha256
from html import escape

from report52 import pct, table
from report53 import js_data, options
from technical54 import DOMAINS, LEVELS, SCOPED

STYLE = """
*{box-sizing:border-box}body{margin:0 auto;padding:24px 4% 70px;max-width:1230px;background:#eff4f6;
font:15px/1.5 system-ui,sans-serif;color:#142f40;overflow-wrap:anywhere}
header{background:#0b2941;color:#e3eff4;border-radius:20px;padding:26px 30px}
header b, .kicker{color:#74e4ca;letter-spacing:.13em;font-weight:700;font-size:12px}
h1{font-size:clamp(24px,4vw,36px);letter-spacing:-.03em;line-height:1.15;margin:12px 0}
h2{font-size:21px;margin:0 0 8px}p{margin:6px 0 12px}
section,article,.tile,details{background:white;border:1px solid #d5e0e5;border-radius:14px;padding:18px;margin:12px 0}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}.tile{margin:12px 0 0}
.tile span,small{display:block;color:#546879;font-size:13px}.tile strong{font-size:28px;display:block;font-variant-numeric:tabular-nums}
strong{color:#036558}.alert{background:#fff7e2;border-color:#e7ce88}
summary{cursor:pointer;font-weight:650}summary small{font-weight:400}
button,input,select{font:inherit;padding:9px;border-radius:8px;border:1px solid #99b1bc;max-width:100%;
background:#fff;color:#122d41}select,input{width:100%;margin-top:4px}label{font-size:14px;font-weight:600}
button{color:white;background:#026758;border:0;cursor:pointer}button:disabled{opacity:.45;cursor:default}
button:hover:enabled{background:#003e37}button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #cd8122}
.range{display:flex;align-items:center;justify-content:space-between;margin-top:12px;gap:8px}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:14px}
th,td{text-align:right;border-bottom:1px solid #e3eaed;padding:7px;white-space:nowrap}th:first-child,td:first-child{text-align:left}
th{color:#486176;font-weight:600}tr:hover{background:#f3f8fa}.bar{height:8px;border-radius:6px;background:#e8eff3;display:flex;overflow:hidden}
.bar i{background:#097969}.bar em{background:#5782a2}.cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 22px}
.domain{background:transparent;color:#16344a;font-size:14px;text-align:left;padding:7px 0;display:block;width:100%}
.domain:hover:enabled{background:#ecf6f7}.domain span{float:right;margin-left:4px}
article{border-left:4px solid #92aabd}article[data-status=attributed]{border-left-color:#087968}
article[data-status=role_without_attribution]{border-left-color:#986507}
h3{margin:3px 0 6px;font-size:18px}blockquote{padding:10px;margin:6px 0;background:#f1f5f8;border-radius:8px}
article details{padding:10px;margin-bottom:0}hr{border:none;border-top:1px solid #dae5e7;margin:15px 0}
@media(max-width:750px){body{padding:12px}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.cols{grid-template-columns:1fr}
section,article,details,header{padding:13px}.tile{padding:10px;margin-top:4px}.range{font-size:13px}}
"""

SCRIPT = """
const el=id=>document.getElementById(id);
function add(host,tag,msg){const e=document.createElement(tag);e.textContent=msg;host.appendChild(e);return e}
function sources(node,list){
 for(const f of list)add(node,'small',[f.origin,f.date,f.basis,f.confidence,f.source].filter(Boolean).join(' · '));
}
function detail(r,node,hits){
 const review=sample[r.key];
 if(review){
   add(node,'b','Audit · '+review.category);
   add(node,'p',r.sector_checks.industry_reason);
   for(const c of review.context){add(node,'blockquote',c.excerpt);sources(node,c.sources)}
   add(node,'hr','');
 }
 for(const hit of hits){
   add(node,'strong',hit.domain+' / '+hit.term);
   add(node,'small',levels[hit.level]+' · '+hit.reason);
   add(node,'blockquote',hit.excerpt);
   sources(node,hit.refs.map(ref=>r.references[ref]));
   add(node,'hr','');
 }
 const drop=Object.entries(r.suppressed).map(([k,v])=>k+' ('+v+')');
 if(drop.length)add(node,'small','Filtered or repeated · '+drop.join(' / '));
 if(!hits.length)add(node,'p','No eligible technical observation. Capability remains unknown.');
}
let offset=0;
function render(reset=true){
 if(reset)offset=0;
 const [q,domain,level,sector,form,status,audit]=['q','domain','level','sector','form','status','audit'].map(id=>el(id).value);
 const matches=[];
 for(const r of rows){
   if(sector&&sector!==(r.industry||'Unresolved'))continue;
   if(form&&form!==r.organization||status&&status!==r.status||audit&&sample[r.key]?.category!==audit)continue;
   const hits=r.evidence.filter(h=>(!domain||h.domain===domain)&&(!level||h.level===level||
     level==='scoped'&&scoped.includes(h.level)));
   if((level||domain)&&!hits.length)continue;
   if(q&&![r.name,r.lei,...hits.flatMap(h=>[h.term,h.matched])].join(' ').toLowerCase().includes(q.trim().toLowerCase()))continue;
   matches.push([r,hits]);
 }
 const list=el('list');list.replaceChildren();
 el('count').textContent=matches.length?(offset+1)+'–'+Math.min(offset+12,matches.length)+' of '+matches.length:'No matching profiles';
 el('prev').disabled=!offset;el('next').disabled=offset+12>=matches.length;
 for(const [r,hits] of matches.slice(offset,offset+12)){
   const a=add(list,'article','');a.dataset.status=r.status;
   add(a,'small',[r.organization,r.industry||'Activity unresolved',r.lei].join(' · '));
   add(a,'h3',r.name);
   const tags=[...new Set(hits.map(h=>h.domain+' / '+h.level.replaceAll('_',' ')))];
   add(a,'p',tags.join('  ·  ')||'No eligible signal');
   const d=add(a,'details','');add(d,'summary','Evidence ('+hits.length+')'+(sample[r.key]?' · Audit sample':''));
   d.addEventListener('toggle',()=>{if(d.open&&d.childElementCount===1)detail(r,d,hits)});
 }
}
for(const field of document.querySelectorAll('input,select'))field.oninput=()=>render();
el('prev').onclick=()=>{offset-=12;render(false)};
el('next').onclick=()=>{offset+=12;render(false)};
el('clear').onclick=()=>{document.querySelectorAll('input,select').forEach(e=>e.value='');render()};
for(const b of document.querySelectorAll('.domain'))b.onclick=()=>{
  el('clear').click();el('domain').value=b.dataset.name;render();el('explorer').scrollIntoView()
};
render();
"""


def select(field, label, choices, extra=''):
    return (f'<label>{label}<select id="{field}"><option value="">All</option>{extra}'
            + options(choices) + '</select></label>')


def render(path, items, s, bias, sample, pilot=False):
    n = len(items)
    title = 'Technical evidence' + (' · text pilot' if pilot else '')
    cohort = 'Development pilot' if pilot else 'Development entities'
    data = s['entities']
    if pilot:
        body = """<section class="alert" dir="rtl" lang="ar"><b>تجربة محدودة على ١٠٠ كيان من عينة التطوير</b>
        استخدمت النص المجمّع من عينة المراجعة وربطته بنتائج تجربة 5.3. حدود الصفحات والتواريخ وسجلات الوظائف غير متاحة هنا،
        لذلك كل نتيجة تُعرض كذكر للتقنية فقط. لا يمكن قياس دقة النظام أو حجم الطلب على التوظيف من هذه العينة.</section>"""
    else:
        body = ''
    unresolved = bias['by_industry']['unresolved']
    cards = [(cohort, n), ('Any technical signal', data['any_signal'])]
    if pilot:
        cards.extend([('No eligible term', n - data['any_signal']),
                      ('Signals with unresolved industry', unresolved['any_signal'])])
    else:
        cards.extend([('Attributed activity', data['attributed']), ('Past listing evidence', data['historical_role'])])
    body += '<div class="grid">' + ''.join(
        f'<div class="tile"><span>{k}</span><strong>{v}</strong></div>' for k, v in cards) + '</div>'
    description = ('Text mentions only.' if pilot else
                   'Teal shows attributed activity. Blue shows other signals only.')
    maximum = max(m['any_signal'] for m in s['domains'].values()) or 1
    body += ('<section><h2>Domain coverage</h2><small>Unique entities per domain. '
             + description + ' Domains overlap. Select a row to inspect evidence.</small><div class="cols">')
    for domain, m in sorted(s['domains'].items(), key=lambda row: -row[1]['any_signal']):
        direct, total = m['attributed'], m['any_signal']
        display = str(total) if pilot else f'{direct} / {total}'
        body += (f'<button class="domain" data-name="{escape(domain)}"><span>{display}</span>{escape(domain)}'
                 f'<div class="bar"><i style="width:{100*direct/maximum}%"></i>'
                 f'<em style="width:{100*(total-direct)/maximum}%"></em></div></button>')
    body += f'</div><small>Bar scale · 0 to {maximum} entities. Counts show '
    body += ('mentions only.' if pilot else 'attributed / any.') + '</small><hr>'
    body += (f'<b>Industry unresolved</b> · {unresolved["any_signal"]} of {unresolved["n"]} '
             'entities have technical signals')
    body += ('.' if pilot else f', including {unresolved["scoped"]} with attributed activity.') + '</section>'
    if not pilot:
        body += '<details><summary>Evidence levels and denominators</summary>'
        body += table(['Level', 'Meaning', 'Entities'], [(k, v, data[k]) for k, v in LEVELS.items()])
        body += ('<p>Products, operational use and internal work count as attributed. '
                 'Historical listings and career links are separate. A missing signal means unknown. '
                 'A date is the observation time. Independent precision remains unmeasured.</p></details>')
    f = bias['finance']
    body += ('<details><summary>Industry concentration and sample composition'
             f'<small>Finance · {f["proposed"]} of {f["classified"]} classified · '
             f'{pct(f["share_of_classified"])} of classified · {pct(f["share_of_all"])} of all</small></summary>'
             '<p>Both columns use the frozen organization mapping. The active registry includes all legal forms. '
             'Neither company names nor agreement between methods validates an industry.</p>')
    body += table(['Organization', 'Active', 'Active %', 'Here', 'Here %', 'Classified', 'Finance', 'Any signal'],
                  [(k, v['active'], pct(v['active_share']), v['n'], pct(v['development_share']),
                    v['classified'], v['finance'], v['any_signal']) for k, v in bias['by_organization'].items()])
    body += (f'<p>Bank or insurance name cues · {pct(f["name_cue_active_share"])} active and '
             f'{pct(f["name_cue_development_share"])} here. M02 also assigned finance in '
             f'{f["m02_also_finance"]} of the {f["proposed"]} proposals. '
             'The data cannot isolate the cause of the difference.</p>')
    if not pilot:
        body += table(['Group', 'Entities', 'Any signal', 'Attributed', 'Past listings'],
                      [(k, v['n'], v['any_signal'], v['scoped'], v['role_history'])
                       for k, v in {**bias['by_industry'], **bias['insufficient']}.items()])
        body += '<small>The insufficient-evidence breakdown is a subset of unresolved activity.</small>'
    body += '</details><section id="explorer"><h2>Explore entities</h2><div class="grid">'
    body += '<label>Company, LEI or term<input id="q" type="search" placeholder="Search"></label>'
    body += select('domain', 'Technical domain', DOMAINS)
    body += select('level', 'Evidence level', ('mention',) if pilot else LEVELS,
                   '' if pilot else '<option value="scoped">Any attributed</option>')
    body += select('sector', 'Industry', {x['industry'] or 'Unresolved' for x in items})
    body += select('form', 'Organization', {x['organization'] for x in items})
    body += select('status', 'Profile status', s['status'])
    if sample:
        body += select('audit', 'Audit sample', {a['category'] for a in sample.values()})
    else:
        body += '<input type="hidden" id="audit">'
    body += """<button id="clear">Reset filters</button></div><div class="range"><button id="prev">Previous</button>
    <b id="count" aria-live="polite"></b><button id="next">Next</button></div></section><div id="list"></div>"""
    order = ['attributed', 'role_without_attribution', 'weak_only', 'no_signal']
    ordered = sorted(items, key=lambda x: (order.index(x['status']), x['name'].casefold()))
    js = 'const [rows,sample,levels,scoped]=' + js_data([ordered, sample, LEVELS, SCOPED]) + ';' + SCRIPT
    pin = b64encode(sha256(js.encode()).digest()).decode()
    path.write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{pin}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Atlas 5.4 | {title}</title><style>{STYLE}</style><header><b>ATLAS &nbsp; / &nbsp; SYSTEM 01 &nbsp; · &nbsp; 5.4</b>
<h1>{title}</h1>Private development data · Offline observations · Current vacancies unknown</header>
{body}<script>{js}</script></html>""", encoding='utf8', newline='\n')
