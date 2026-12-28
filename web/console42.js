'use strict';
const byId=id=>document.getElementById(id);
const names={P0:'Single name',P1:'Multiple options · name',P2:'Single acronym',P3:'Multiple options · acronym',Aliases:'Secondary acronyms',Redirects:'Independent redirect checks',Recheck:'Recheck V4 selections'};
function child(parent,tag,text='',cls=''){
  const el=document.createElement(tag); el.textContent=text; el.className=cls; parent.append(el);return el;
}
function line(parent,key,value){
  const row=child(parent,'div','','row');child(row,'span',key);child(row,'b',value);
}
async function control(path,data){
  try{
    const reply=await fetch(path,{method:'POST',body:data?JSON.stringify(data):undefined,headers:{'X-Atlas':'__TOKEN__'}});
    if(!reply.ok)throw Error((await reply.json()).error||'Reload this page to reconnect.');
    byId('error').textContent='';await refresh();return true;
  }catch(e){byId('error').textContent=e.message;}
}
byId('pause').onclick=()=>control('/pause');
let last='',records=[],busy=false;
function renderRecords(){
  const target=byId('records'),filter=byId('filter').value,search=byId('search').value.trim().toLowerCase();
  target.textContent='';
  for(const r of records){
    if(filter==='transient'?r.recovery!=='transient':filter&&filter!==r.verdict)continue;
    if(![r.name,r.domain,r.lei,r.detail,r.category,r.stage,r.batch,r.issue,r.classification,r.recovery].join(' ').toLowerCase().includes(search))continue;
    const row=child(target,'div','','job'),who=child(row,'div',r.name);
    child(who,'span',r.domain+' · '+r.batch+' · '+r.attempts+' attempt'+(r.attempts===1?'':'s'));
    const outcome=child(row,'div',r.verdict+' · v'+r.version);
    child(outcome,'span',r.category?r.stage+' / '+r.category.replace(/_/g,' '):r.detail);
    const notes=[r.relationship,r.issue,r.recovery,r.category?'':r.classification];
    if(r.priority)notes.push('Priority '+r.priority.points+' · '+Object.keys(r.priority.signals).join(', '));
    if(notes.some(Boolean))child(outcome,'span',notes.filter(Boolean).join(' · '));
    const btn=child(row,'button',r.token?'Recheck live':'Restricted');
    btn.disabled=busy||!r.token;
    btn.onclick=()=>{btn.disabled=true;last='';control('/retry/'+r.token);};
  }
  if(!target.children.length)child(target,'p',records.length?'No matching checks.':'No saved checks yet.');
}
byId('filter').onchange=renderRecords;
byId('search').oninput=renderRecords;
const buttons={};
let seq=0;
async function refresh(){
  const id=++seq;
  try{
    const resp=await fetch('/status');if(!resp.ok)throw Error('Status unavailable');
    const s=await resp.json(); if(id!==seq)return;
    for(const [k,v] of Object.entries({checked:s.checked,verified:s.verified,fresh:s.confidence.verified||0,failed:s.verdicts.error||0}))byId(k).textContent=v;
    byId('affected').textContent=s.failed_companies+' companies affected';
    byId('attempts').textContent=s.attempts+' attempts · '+s.checked+' distinct pairs';
    byId('breakdown').textContent=s.unresolved_checked+' of '+s.checked_companies+' checked companies have no selection. '+(s.confidence.error||0)+' companies have error as their primary status. A failed check can leave other leads.';
    byId('summary').textContent=Object.entries(s.failures).map(([k,n])=>n+' '+k.replace(/_/g,' ')).join(' · ');
    const signature=JSON.stringify([s.active,s.records]);
    if(signature!==last){last=signature;records=s.records;busy=!!s.active;renderRecords();renderReviews();updateRun();}
    const active=s.batches[s.active], total=Object.values(s.batches).reduce((a,b)=>a+b.total,0);
    byId('stage').textContent=active?s.active+' · '+active.done+' / '+active.total+' · '+(active.eta===null?'Estimating time':Math.ceil(active.eta/60)+' min remaining'):s.checked+' checked pairs · '+total+' planned (including held)';
    if(active && !s.retrying)byId('stage').textContent=s.active+' · '+s.run_done+' / '+s.run_total+' selected · '+active.done+' / '+active.total+' overall';
    if(s.retrying){byId('stage').textContent='Checking one saved pair';byId('progress').removeAttribute('value');}
    byId('note').textContent=[s.note,s.current].filter(Boolean).join(' · ');
    byId('pause').disabled=!active;
    if(!s.retrying)byId('progress').value=active?s.run_done/Math.max(1,s.run_total):s.checked/Math.max(1,total);
    let blocked=false;
    for(const [key,b] of Object.entries(s.batches)){
      if(!buttons[key]){
        const row=child(byId('jobs'),'div','','row job'), info=child(row,'div');
        child(info,'div',key+' · '+names[key]);const meta=child(info,'span'), btn=child(row,'button');
        btn.onclick=()=>preview(key);buttons[key]={btn,meta};
      }
      const {btn,meta}=buttons[key];
      meta.textContent=b.companies+' companies · '+b.done+' / '+b.total+' pairs';
      btn.disabled=!!active||b.done===b.total||((key.startsWith('P')||key==='Aliases')&&blocked);
      btn.textContent=b.done===b.total?'Done':key===s.active?'Running':b.done?'Resume preview':'Preview';
      if(key==='P3'){
        meta.textContent+=' · Pilot '+s.pilot_done+' / '+Math.min(b.total,50);
        meta.textContent+=' · '+s.pilot.held+' outside pilot';
        if(s.pilot.complete){
          btn.disabled=true;btn.textContent='Pilot complete';
          meta.textContent+=' · '+(s.pilot.verdicts.verified||0)+' verified, '+
            (s.pilot.verdicts.error||0)+' failed, '+(s.pilot.verdicts.conflict||0)+' conflict, '+
            (s.pilot.verdicts.unproven||0)+' unproven, '+(s.pilot.verdicts.review||0)+' review';
        }
      }
      if(key==='Redirects')meta.textContent+=' · '+(s.redirect_screen.eligible||0)+' eligible';
      if(key.startsWith('P')&&b.done<b.total)blocked=true;
    }
    byId('issues').textContent=Object.entries(s.issues).map(([k,n])=>n+' '+k).join(' · ');
    const bar=byId('confidence');bar.textContent='';
    for(const key of ['verified','retained','lead','review','conflict','unproven','error','veto','missing']){
      const n=s.confidence[key]||0,row=child(bar,'div','','bar');child(row,'div',key);
      const m=child(row,'meter');m.max=s.sample;m.value=n;child(row,'span',n);
    }
    const sources=byId('sources');sources.textContent='';
    for(const k of ['stem','acronym','redirect','V4']){
      const v=s.yields[k];line(sources,k,v?v.verified+' / '+v.checked+' · '+v.percent+'%':'No checks');
    }
    const cmp=byId('compare');cmp.textContent='';
    line(cmp,'V3 · pilot',s.baseline.v3+' verified');
    line(cmp,'V4 · recovery',s.baseline.v4+' verified');
    line(cmp,'V4.1 · graph',s.baseline.v41_options+' options or conflicts · '+s.baseline.v41_single+' single');
    line(cmp,'V4.2.4 · integrated',s.verified+' selected · '+(s.confidence.retained||0)+' retained');
  }catch(e){byId('error').textContent='Connection lost. Check the local server.';}
}

function renderReviews(){
  const target=byId('cases');target.textContent='';
  for(const r of records.filter(r=>r.review)){
    const row=child(target,'div','','job'), info=r.review;
    child(row,'div',r.name+' · '+r.domain);
    child(row,'span',r.detail+' · '+info.basis);
    child(row,'span','Registry · '+info.registry);
    child(row,'span','Proof · '+info.proof);
    for(const url of info.discrepancy_sources||[])if(url!==info.proof)child(row,'span','Discrepancy · '+url);
    const actions=child(row,'div','','row');
    child(actions,'b',info.decision?info.decision.action:'Awaiting review');
    for(const action of info.actions){
      const button=child(actions,'button',action);
      button.disabled=busy||!!(info.decision&&info.decision.action===action);
      button.onclick=()=>control('/review/'+action.replace(/ /g,'-')+'/'+info.token);
    }
  }
  byId('reviews').hidden=!target.children.length;
}
let plan=null, selection=new Set(), loading=false, previewId=0;
function limit(){
  const n=Number(byId('limit').value);
  return Number.isInteger(n)&&n>=1&&n<=50?n:0;
}
function updateRun(){
  const size=selection.size;
  byId('chosen').textContent=size+' selected · '+(limit()||'Invalid')+' limit';
  byId('execute').disabled=!plan||busy||loading||!size||size>limit();
  byId('pick').disabled=!plan||busy||loading||!limit();
}
function renderPlan(){
  const target=byId('pending');target.textContent='';
  const eligible=plan.items.filter(i=>i.token);
  byId('planTitle').textContent=plan.batch+' · '+names[plan.batch];
  byId('planMeta').textContent=eligible.length+' eligible · '+(plan.items.length-eligible.length)+' held. '+
    (plan.batch==='P3'?'Only the fixed top 50 are shown. Ties follow the original order. ':
     plan.batch==='Redirects'?'Only same-label migration candidates can run. ':'')+
    'A priority score is not identity evidence.';
  for(const i of plan.items){
    if(plan.batch==='P3'&&i.rank>50)continue;
    const label=child(target,'label'), box=child(label,'input');
    box.type='checkbox';box.disabled=!i.token;box.checked=selection.has(i.token);
    label.className=box.checked?'pick':'';
    const name=child(label,'div','#'+i.rank+' · '+i.name+' · '+i.domain);
    if(i.origins.length)child(name,'span',i.origins.join(', ')+' → '+i.domain);
    if(i.priority){
      const terms=Object.entries(i.priority.signals).map(([k,v])=>k+' '+(v>0?'+':'')+v);
      child(name,'span','Priority '+i.priority.points+' · '+(terms.join(' · ')||'No additional signals'));
    }
    if(i.risk||i.held)child(name,'span',i.held?'Held · '+i.held:i.risk,i.held?'hold':'');
    box.onchange=()=>{
      if(box.checked)selection.add(i.token);else selection.delete(i.token);
      label.className=box.checked?'pick':'';updateRun();
    };
  }
  updateRun();
}
async function preview(batch){
  const id=++previewId;
  byId('planner').hidden=true;plan=null;selection.clear();updateRun();
  try{
    const reply=await fetch('/pending/'+batch), data=await reply.json();
    if(id!==previewId)return;
    if(!reply.ok||data.locked)throw Error(data.error||'Complete earlier checks first.');
    plan=data;byId('run-error').textContent='';renderPlan();
    byId('planner').hidden=false;byId('planner').scrollIntoView();
  }catch(e){byId('error').textContent=e.message;}
}
byId('limit').oninput=updateRun;
byId('pick').onclick=()=>{
  selection=new Set(plan.items.filter(i=>i.token).slice(0,limit()).map(i=>i.token));renderPlan();
};
byId('clear').onclick=()=>{selection.clear();renderPlan();};
byId('closePlan').onclick=()=>{++previewId;plan=null;selection.clear();byId('planner').hidden=true;};
byId('execute').onclick=async()=>{
  if(loading||busy||!plan)return;
  loading=true;updateRun();
  const running=plan;
  const ok=await control('/run/'+plan.batch,{tokens:Array.from(selection),limit:limit()});
  loading=false;
  if(plan===running){
    if(ok)byId('closePlan').click();else byId('run-error').textContent=byId('error').textContent;
  }
  updateRun();
};
refresh();setInterval(refresh,2000);
