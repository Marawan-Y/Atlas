'use strict';
const $=id=>document.getElementById(id), F=$('filters'), fmt=n=>Number(n).toLocaleString('en-US');
const esc=x=>String(x==null?'':x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const link=u=>/^https:\/\//i.test(u)?'<a rel="noopener noreferrer" target="_blank" href="'+esc(u)+'">'+esc(u)+'</a>':esc(u);
const items=(obj,fn)=>Object.entries(obj).map(([k,v])=>fn(k,v)).join('');
const cards=o=>items(o,(k,v)=>'<div>'+esc(k)+'<strong>'+fmt(v)+'</strong></div>');
const params=()=>new URLSearchParams(new FormData(F));
let geo,summary,city='',directory=true,offset=0,mode='cities',seq=0,req=0,lastFocus,profileID;
function error(e){$('error').textContent=e.message||String(e)}
window.addEventListener('unhandledrejection',e=>error(e.reason));
async function get(path,opt){
 const r=await fetch(path,opt),d=await r.json();if(!r.ok)throw Error(d.error||'Connection failed');return d
}
const api=path=>get('/api/v1/'+path);
function options(key,values){
 for(const [v,t] of Object.entries(values))if(v)F.elements[key].add(new Option(t,v))
}
function goState(s){F.elements.state.value=F.elements.state.value===s?'':s;directory=true;city='';load()}
function svg(){
 const labels=[],names=[], max=Math.max(1,...Object.values(summary.state));
 const paths=geo.regions.map(([s,d])=>{
  const n=summary.state[s]||0;
  return '<path tabindex="0" role="button" aria-label="'+esc(s)+'" data-state="'+esc(s)+'" d="'+d+'" fill="'+(n?'hsl(165,36%,'+(88-Math.sqrt(n/max)*47)+'%)':'#e7ece9')+'"><title>'+esc(s)+' · '+fmt(n)+'</title></path>'
 });
 const regions={'Schleswig-Holstein':[222,90],'Hamburg':[237,146],'Bremen':[167,183],'Mecklenburg-Vorpommern':[372,135],'Niedersachsen':[192,236],'Berlin':[411,225],'Brandenburg':[425,280],'Sachsen-Anhalt':[312,267],'Nordrhein-Westfalen':[102,313],'Sachsen':[409,363],'Thüringen':[297,358],'Hessen':[186,397],'Rheinland-Pfalz':[94,450],'Saarland':[72,507],'Baden-Württemberg':[180,563],'Bayern':[335,545]};
 const anchors=mode==='cities'?geo.cities:regions;
 for(const [s,[x,y]] of Object.entries(anchors)){
  const n=(mode==='cities'?summary.city:summary.state)[s];if(!n)continue;
  const title=({'Frankfurt am Main':'Frankfurt','Freiburg im Breisgau':'Freiburg','Mecklenburg-Vorpommern':'MV','Schleswig-Holstein':'SH','Nordrhein-Westfalen':'NRW','Rheinland-Pfalz':'RP','Baden-Württemberg':'BW','Sachsen-Anhalt':'ST','Niedersachsen':'NI','Brandenburg':'BB'})[s]||s;
  const w=Math.max(64,title.length*7+14),a=Math.max(w/2+1,Math.min(529-w/2,x));
  const b=Math.max(22,Math.min(650,y-5));
  if(mode==='cities'&&labels.some(([xx,yy,ww])=>Math.abs(a-xx)<(w+ww)/2+4 && Math.abs(yy-b)<44))continue;
  labels.push([a,b,w]); names.push(s);
  paths.push('<g role="button" tabindex="0" data-'+(mode==='cities'?'city':'state')+'="'+esc(s)+'" transform="translate('+a+' '+b+')"><title>'+esc(s)+'</title><rect x="'+(-w/2)+'" y="-20" width="'+w+'" height="39" rx="8"/><text y="-4">'+esc(title)+'</text><text class="count" y="11">'+fmt(n)+'</text><circle cy="19" r="4"/></g>')
 }
 $('map').innerHTML=paths.join('');$('legend').textContent=(mode==='cities'?names.length+' selected city labels':'State totals')+' · Darker areas have more records · '+fmt(summary.state.Unknown||0)+' without a mapped state';
 $('pins').classList.toggle('on',mode==='cities');$('states').classList.toggle('on',mode==='states')
}
function bars(obj,attr){
 const max=Math.max(1,...Object.values(obj));
 return items(obj,(k,n)=>'<button class="item" data-'+attr+'="'+esc(k)+'">'+esc(k)+'<b>'+fmt(n)+'　›</b><i style="width:'+94*n/max+'%"></i></button>')||'<p>No results</p>'
}
function towns(){
 const norm=x=>x.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
 const a=norm($('findcity').value.trim()),term=({munich:'munchen',cologne:'koln',muenchen:'munchen',nuremberg:'nurnberg'})[a]||a;
 const entries=Object.entries(summary.city).filter(([k])=>norm(k).includes(term));
 let n=0;$('towns').innerHTML='';
 function more(){
  $('towns').insertAdjacentHTML('beforeend',bars(Object.fromEntries(entries.slice(n,n+=100)),'city'));
  if(n<entries.length){let b=document.createElement('button');b.textContent='Show more cities';b.onclick=()=>{b.remove();more()};$('towns').append(b)}
 }
 more()
}
function toggle(){
 $('directory').hidden=!directory;$('results').hidden=directory;
 $('heading').textContent=directory?'City directory':city||'All matching entities';
 $('back').textContent=directory?'View companies':'City directory'
}
async function list(){
 const ticket=++req;
 toggle();if(directory)return towns();
 const q=params();q.set('city',city);q.set('offset',offset);
 const count=city?summary.city[city]||0:summary.total;
 $('next').disabled=$('prev').disabled=true;
 $('subtitle').textContent=fmt(count)+' records · '+(q.get('state')||'All states');
 const d=await api('companies?'+q);if(ticket!==req)return;
 $('range').textContent=count?fmt(offset+1)+' – '+fmt(offset+d.items.length)+' of '+fmt(count):'No matches';
 $('prev').disabled=!offset;$('next').disabled=!d.more;
 $('list').innerHTML=d.items.map(x=>'<button class="item" data-lei="'+esc(x.lei)+'"><div>'+esc(x.name)+'<span>'+esc(x.city)+' · '+esc(x.sector)+(x.industry||x.sector==='Unknown'?'':' (inferred)')+'</span></div><em>'+esc(x.status)+'</em></button>').join('');
 $('list').scrollTop=0
}
async function load(){
 const ticket=++seq;req++;$('error').textContent='';$('health').textContent='Updating…';
 const data=await api('summary?'+params());if(ticket!==seq)return;
 summary=data;$('health').textContent='Local database';
 $('stats').innerHTML=cards({'Matching records':data.total,'Active entities':data.active,'Industry data':data.sourced,'Verified sites':data.verified,'Readable careers':data.readable});
 $('mix').innerHTML=bars(data.sector,'sector');svg();offset=0;await list()
}
async function profile(lei){
 profileID=lei;lastFocus=document.activeElement;
 $('shade').hidden=$('profile').hidden=false;
 $('profile').scrollTop=0;$('detail').textContent='Loading…';$('close').focus();
 const c=await api('companies/'+lei);if(lei!==profileID)return;
 const desc={'Coverage':c.quality.percent+'% • includes historical signals','Missing':c.quality.missing.join(', ')||'None','LEI':lei,'Registry':c.registry_url,'Status':c.status,'Legal form':c.form,'Registration':c.reg_no,
 'Founded':c.registered,'Office':[c.street,c.postcode,c.city].join(' '),'State':c.state+(!c.raw_state&&c.state!=='Unknown'?' • inferred, same city + postcode':''),
 'Original city':c.raw_city,'Sector':c.sector,'Basis':c.industry||(c.sector==='Unknown'?'Unknown':'Name signal only'),
 'Parent':c.parent,'Parent HQ':c.parent_country,'Operations':c.scope,'Site':c.website,'Site basis':c.site_basis,
 'Identity':c.verified?'Matched (last known)':'Unverified','Careers':c.board,'Career basis':c.board_basis,'Provider':c.provider,
 'Research':c.result,'Last attempt':c.checked,'Notes':c.reason};
 $('detail').innerHTML='<small>ENTITY PROFILE</small><h2>'+esc(c.name)+'</h2><dl>'+items(desc,(k,v)=>'<dt>'+esc(k)+'</dt><dd>'+(v?link(v):'—')+'</dd>')+'</dl><h3>Evidence history</h3>'+
 (c.facts.map(f=>'<article><small>'+esc(f.kind)+'</small><div>'+link(f.value)+'</div><p>'+esc(f.basis+' · '+f.confidence+' · '+f.last_seen)+'<br>'+link(f.url)+'</p></article>').join('')+
 c.links.map(f=>'<article>'+esc([f.source,f.basis,f.industry,f.recorded].join(' · '))+'<br>'+link(f.website)+' '+link(f.source_url)+'</article>').join('')||'<p>No external evidence yet.</p>')+
 '<h3>Recent attempts</h3>'+c.attempts.map(a=>'<p>'+esc(a.stamp+' · '+a.outcome+' '+a.reason)+'</p>').join('')
}
function closeProfile(){$('profile').hidden=$('shade').hidden=true;if(lastFocus)lastFocus.focus()}
$('shade').onclick=$('close').onclick=closeProfile;
document.onkeydown=e=>{
 if(e.key==='Escape')closeProfile();
 if(['Enter',' '].includes(e.key)&&e.target.closest('svg [role=button]')){
  e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))
 }
};
document.addEventListener('click',e=>{
 const hit=e.target.closest('[data-lei],[data-state],[data-city],[data-sector]');if(!hit)return;
 const d=hit.dataset;
 if(d.lei)return profile(d.lei);
 if(d.state)return goState(d.state);
 if(d.sector){F.elements.sector.value=d.sector;directory=false;city='';return load()}
 if(d.city){if(!summary)return;city=d.city;directory=false;offset=0;list();if(innerWidth<851)$('heading').scrollIntoView()}
});
$('pins').onclick=()=>{mode='cities';svg()};$('states').onclick=()=>{mode='states';svg()};
$('findcity').oninput=towns;
$('back').onclick=()=>{directory=!directory;city='';offset=0;list()};
$('prev').onclick=()=>{offset=Math.max(0,offset-30);list()};
$('next').onclick=()=>{offset+=30;list()};
$('reset').onclick=()=>{F.reset();city='';directory=true;$('findcity').value='';load()};
F.onchange=e=>{if(e.target.tagName==='SELECT'){city='';load()}};
F.onsubmit=e=>{e.preventDefault();directory=false;city='';load()};
function tab(work){
 $('home').hidden=work;$('work').hidden=!work;
 $('explore').classList.toggle('selected',!work);$('monitor').classList.toggle('selected',work);
 if(work)progress();else {load();api('filters').then(f=>{for(const v of f.provider)if(v&&!Array.from(F.elements.provider.options).some(o=>o.value===v))F.elements.provider.add(new Option(v,v))})}
}
$('explore').onclick=()=>tab(false);$('monitor').onclick=()=>tab(true);
function showLab(data){
 const m=data.metrics,f=data.frame,last=data.last;
 const pct=v=>v==null?'Unmeasured':(v*100).toFixed(1)+'%';
 $('frame').textContent=f.digest?'Fixed sample · '+fmt(f.size)+' of '+fmt(f.eligible)+' missing sites · '+fmt(f.strata)+' groups · '+f.digest.slice(0,12):'Use Local benchmark to freeze the first sample. No external requests.';
 $('sampleStats').innerHTML=cards({'Candidates':m.candidates,'Conflicts':m.conflicts,'Missing':m.missing,'Checked':m.checked,'Site verified':m.verified,'Reviewed':m.reviewed});
 $('sourceYield').innerHTML=data.sources.map(r=>'<div class="batch"><strong>'+esc(r.source)+'</strong><span>'+fmt(r.usable_links||0)+' linked</span><span>'+fmt(r.sample_hits)+' in sample</span><span>'+fmt(r.exclusive_hits)+' exclusive · '+fmt(r.selected_verified)+' selected &amp; verified</span></div>'+
  (r.error?'<p class="issue">'+esc(r.error)+(r.usable_since?' · Using previous data from '+esc(r.usable_since):'')+'</p>':'')).join('');
 $('pool').textContent='Registry · '+fmt(data.pool.leads)+' companies with leads · '+fmt(data.pool.conflicts)+' conflicts held · '+fmt(data.pool.untested)+' untested · '+fmt(data.promoted)+' promoted';
 $('gates').textContent='Discovery '+pct(m.discovery)+' · Site verified '+pct(m.verified_share)+' · '+fmt(m.errors)+' check errors · Precision '+pct(m.precision)+' · '+(data.accepted?'Targets met':'Pending targets — '+Object.keys(data.gates).filter(k=>!data.gates[k]).join(', '));
 $('preserved').textContent=data.preservation.mode?'Last non-publishing check · '+data.preservation.mode+' · '+(data.preservation.unchanged?'Production counts unchanged':'Production count mismatch'):'';
 $('probe').textContent=last.mode?last.mode+' · '+fmt(last.checked)+' / '+fmt(last.total)+' checked · '+fmt(last.verified)+' verified · '+fmt(last.verified_per_hour)+' verified / h (this session)':'';
}
async function progress(){
 showLab(await api('benchmark'));
 const d=await api('progress'),r=d.run,remaining=Object.values(d.remaining).reduce((a,b)=>a+b,0);
 const done=r?r.total-remaining:0;
 $('activity').textContent=d.active?'Running · '+d.active:d.note;
 $('current').textContent=r?'Run '+r.id+' · '+r.kind:'No research run';
 $('meter').style.width=(r&&r.total?100*done/r.total:0)+'%';
 $('runtext').textContent=r?fmt(done)+' of '+fmt(r.total)+' processed • '+fmt(remaining)+' remaining • '+(r.finished?'Ended '+r.finished:['initial','due','retry','gaps','all','verify'].includes(d.active)?'Running':'Paused'):'All active companies are eligible for the first run.';
 if(d.rate&&d.active)$('runtext').textContent+=' • '+fmt(d.rate)+' recent terminal attempts / h';
 $('outcomes').innerHTML=cards(d.outcomes);
 const c=d.coverage;
 $('quality').innerHTML=items({'Site candidates (including matched)':c.candidates,'Matched domains':c.matched,'Career links':c.career_links,'Readable careers':c.readable,'Industry data':c.industry,'Parent HQ':c.parent,'Operating footprint':c.operations},(key,n)=>'<div class="item">'+key+'<b>'+fmt(n||0)+' · '+(100*n/Math.max(1,c.active)).toFixed(2)+'%</b><i style="width:'+98*n/Math.max(1,c.active)+'%"></i></div>');
 $('lanes').textContent='Site queue '+fmt(d.lanes.sites||0)+' · Discovery '+fmt(d.lanes.discovery||0)+' · Up to 20 hosts, cooldowns first';
 $('sources').innerHTML=d.sources.map(h=>'<p><b>'+esc(h.host)+'</b> · '+fmt(h.ok)+' OK / '+fmt(h.errors)+' errors · '+esc(h.last)+' · '+h.spacing.toFixed(1)+'s spacing '+(h.until>Date.now()/1000?' · Wait until '+new Date(h.until*1000).toLocaleString():'')+'</p>').join('')||'<p>No V2 requests recorded yet.</p>';
 $('quality').innerHTML+=['Product','Project','Role','Technology','Team'].map(k=>'<div class="item">'+k+' evidence (history)<b>'+fmt(d.signals[k]||0)+'</b></div>').join('');
 $('events').innerHTML=d.events.map(e=>'<p>'+esc([e.time,e.kind,e.subject,e.message].join(' · '))+'</p>').join('');
 document.querySelectorAll('[data-action]').forEach(b=>b.disabled=b.dataset.action==='pause'?!d.active:!!d.active)
}
$('refresh').onclick=progress;
document.querySelectorAll('[data-action]').forEach(b=>b.onclick=async()=>{
 const act=b.dataset.action;
 const prompts={v3:'Fetch bulk sources and check sample sites without publishing?', 'v3-full':'Download bulk sources and the 1 GB graph, then check sample sites without publishing?',acquire:'Download the bulk datasets? No names are sent.',graph:'Download and scan the Common Crawl domain graph (about 1 GB)?',pilot:'Check sample sites without changing company profiles?',targeted:'Send up to 25 unmatched company names to Wikidata?',verify:'Check candidates across the full registry and write verified matches to production? This can proceed even below benchmark targets.'};
 if((prompts[act]||['initial','due','retry','gaps'].includes(act))&&!confirm(prompts[act]||'Start public site research?'))return;
 b.disabled=true;
 try{await get('/control/'+act,{method:'POST',headers:{'X-Atlas':document.querySelector('meta[name=token]').content}})}finally{progress()}
});
setInterval(()=>{if(!$('work').hidden)progress()},6000);
async function boot(){
 geo=await get('/map.json');
 const f=await api('filters');
 for(const k of ['sector','state','form','provider'])options(k,Object.fromEntries(f[k].map(a=>[a,a])));
 options('result',Object.fromEntries(['pending','partial','complete','review','failed','unresolved','excluded'].map(a=>[a,a])));
 options('proof',{site:'Verified domain',board:'Readable careers',source:'Industry data',hint:'Name inference',candidate:'Unverified domain',unlinked:'No domain',inferred:'Inferred state'});
 await load()
}
boot()
