async function test(){
 const signal=a=>fetch('PROBE_PATH'+encodeURIComponent(a))
 const until=async(fn,label)=>{for(let k=0;k<200;k++){if(fn())return;await new Promise(r=>setTimeout(r,80))}throw Error(label+' '+$('error').textContent)}
 try{
 await signal('Browser '+navigator.userAgent);
 await until(()=>document.querySelector('[data-city="München"]'),'map');
 await signal('labels '+document.querySelectorAll('g[data-city]').length+' '+$('stats').textContent)
 const assert=(v,why)=>{if(!v)throw Error(why)};
 await signal('Width '+innerWidth+' / document '+document.documentElement.scrollWidth+' / map height '+$('map').getBoundingClientRect().height);
 assert(document.documentElement.scrollWidth<=innerWidth+2,'horizontal scroll');
 assert($('map').getBoundingClientRect().height>100,'map height');
 assert(document.querySelectorAll('#map path').length===16,'state count');
 assert(summary.total===250100,'registry count');
 $('states').click();assert(document.querySelectorAll('g[data-state]').length===16,'state mode');$('pins').click();
 document.querySelector('g[data-city="München"]').dispatchEvent(new MouseEvent('click',{bubbles:true}));
 await until(()=>document.querySelector('[data-lei]'),'list')
 await signal($('range').textContent);assert($('range').textContent.includes('10,952'),'city count')
 $('next').click();await until(()=>$('range').textContent.startsWith('31'),'page 2');
 document.querySelector('[data-lei]').click();await until(()=>$('detail').textContent.includes('Registry'),'profile')
 await signal($('detail').textContent.slice(0,100))
 $('close').click();$('monitor').click();await until(()=>$('quality').textContent.includes('Matched domains'),'work')
 assert($('sources').textContent.length>0,'health panel');
 assert($('gates').textContent.includes('Precision'),'V3 precision');assert(document.querySelectorAll('#lab [data-action]').length===9,'actions');assert(document.documentElement.scrollWidth<=innerWidth+2,'enrichment overflow');
 await signal('Run coverage panel ready')
 $('explore').click();$('reset').click();F.elements.status.value='active';F.elements.status.dispatchEvent(new Event('change',{bubbles:true}));
 await signal('filter '+params()+' seq '+seq);await until(()=>summary.total===236340,'active filter '+JSON.stringify(summary.total))
 $('findcity').value='Munich';towns();assert($('towns').textContent.includes('München'),'English name alias');
 $('reset').click();await until(()=>summary.total===250100,'reset')
 F.elements.q.value='robot';F.dispatchEvent(new Event('submit',{cancelable:true}));await until(()=>summary.total<250100&&summary.total>0,'keyword search')
 await signal('Search records '+summary.total)
 await signal('PASS')
 }catch(e){await signal('FAIL '+e.message)}
}
test()
