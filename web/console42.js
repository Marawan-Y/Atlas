'use strict';
const byId=id=>document.getElementById(id);
const names={P0:'Single name',P1:'Multiple options · name',P2:'Single acronym',P3:'Multiple options · acronym',Aliases:'Secondary acronyms',Redirects:'Independent redirect checks',Recheck:'Recheck V4 selections'};
function child(parent,tag,text='',cls=''){
  const el=document.createElement(tag); el.textContent=text; el.className=cls; parent.append(el);return el;
}
function line(parent,key,value){
  const row=child(parent,'div','','row');child(row,'span',key);child(row,'b',value);
}
async function control(path){
  try{
    const reply=await fetch(path,{method:'POST',headers:{'X-Atlas':'__TOKEN__'}});
    if(!reply.ok)throw Error((await reply.json()).error||'Reload this page to reconnect.');
    await refresh();
  }catch(e){byId('error').textContent=e.message;}
}
byId('pause').onclick=()=>control('/pause');
const buttons={};
let seq=0;
async function refresh(){
  const id=++seq;
  try{
    const resp=await fetch('/status');if(!resp.ok)throw Error('Status unavailable');
    const s=await resp.json(); if(id!==seq)return;
    byId('error').textContent='';
    for(const [k,v] of Object.entries({checked:s.checked,verified:s.verified,fresh:s.confidence.verified||0,failed:s.failed_companies}))byId(k).textContent=v;
    const active=s.batches[s.active], total=Object.values(s.batches).reduce((a,b)=>a+b.total,0);
    byId('stage').textContent=active?s.active+' · '+active.done+' / '+active.total+' · '+(active.eta===null?'Estimating time':Math.ceil(active.eta/60)+' min remaining'):s.checked+' / '+total+' planned pairs';
    byId('note').textContent=[s.note,s.current].filter(Boolean).join(' · ');
    byId('pause').disabled=!active;
    byId('progress').value=active?active.done/active.total:s.checked/Math.max(1,total);
    let blocked=false;
    for(const [key,b] of Object.entries(s.batches)){
      if(!buttons[key]){
        const row=child(byId('jobs'),'div','','row job'), info=child(row,'div');
        child(info,'div',key+' · '+names[key]);const meta=child(info,'span'), btn=child(row,'button');
        btn.onclick=()=>control('/start/'+key);buttons[key]={btn,meta};
      }
      const {btn,meta}=buttons[key];
      meta.textContent=b.companies+' companies · '+b.done+' / '+b.total+' pairs';
      btn.disabled=!!active||b.done===b.total||((key.startsWith('P')||key==='Aliases')&&blocked);
      btn.textContent=b.done===b.total?'Done':key===s.active?'Running':b.done?'Resume':'Start live';
      if(key.startsWith('P')&&b.done<b.total)blocked=true;
    }
    const bar=byId('confidence');bar.textContent='';
    for(const key of ['verified','retained','lead','conflict','unproven','error','veto','missing']){
      const n=s.confidence[key]||0,row=child(bar,'div','','bar');child(row,'div',key);
      const m=child(row,'meter');m.max=s.sample;m.value=n;child(row,'span',n);
    }
    const sources=byId('sources');sources.textContent='';
    for(const k of ['stem','acronym','redirect','V4']){
      const v=s.sources[k]||{};line(sources,k,(v.verified||0)+' / '+Object.values(v).reduce((a,b)=>a+b,0));
    }
    const cmp=byId('compare');cmp.textContent='';
    line(cmp,'V3 · pilot',s.baseline.v3+' verified');
    line(cmp,'V4 · recovery',s.baseline.v4+' verified');
    line(cmp,'V4.1 · graph',s.baseline.v41_options+' options or conflicts · '+s.baseline.v41_single+' single');
    line(cmp,'V4.2 · integrated',s.verified+' selected · '+(s.confidence.retained||0)+' retained');
  }catch(e){byId('error').textContent='Connection lost. Check the local server.';}
}
refresh();setInterval(refresh,2000);
