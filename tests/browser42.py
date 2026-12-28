"""Loopback smoke test against an isolated mock worker. Pass browser launcher as argv."""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from benchmark42 import Console, ThreadingHTTPServer
from resolution42 import Runner
from tests.test_resolution42 import fixture, Fake

SCRIPT = b"""
(async()=>{
 const wait=ms=>new Promise(r=>setTimeout(r,ms));
 const check=(v,m)=>{if(!v)throw Error(m)};
 try{
   for(let i=0;i<80&&!buttons.P0;i++)await wait(100);
   check(buttons.P0 && buttons.P1.btn.disabled,'controls');
   check(byId('compare').textContent.includes('V4.2'),'comparison');
   check(document.documentElement.scrollWidth<=innerWidth+2,'horizontal scroll');
   await control('/start/P0');
   await control('/pause');
   await wait(1200);await refresh();
   check(buttons.P0.btn.textContent==='Resume preview','resume');
   await preview('P0');
   check(!byId('planner').hidden&&byId('execute').disabled,'preview is idle');
   byId('pick').click();
   check(selection.size===1&&!byId('execute').disabled,'resume one');
   check(document.documentElement.scrollWidth<=innerWidth+2,'preview overflow');
   byId('execute').click();
   await wait(1400);await refresh();
   check(buttons.P0.btn.textContent==='Done','done');
   check(byId('failed').textContent==='1','failed domain count');
   check(byId('breakdown').textContent.startsWith('1 of 2'),'unresolved count');
   byId('search').value='t0-0';byId('search').dispatchEvent(new Event('input'));
   const retry=document.querySelectorAll('#records button');
   check(retry.length===1 && !retry[0].disabled,'select one');
   check(document.documentElement.scrollWidth<=innerWidth+2,'results overflow');
   retry[0].click();
   await wait(1400);await refresh();
   const report=await (await fetch('/diagnostics.json')).json();
   check(report.version==='4.2.4' && byId('sources').textContent.includes('50%'),'method yield');
   byId('search').value='';byId('filter').value='transient';renderRecords();
   check(byId('records').querySelectorAll('button').length===1,'transient filter');
   check(report.checked===2 && report.attempts===3 && report.batches.P1.done===0,'selective retry');
   check(report.entities[0].ranked.find(o=>o.domain==='t0-0.example').history.length===1,'history');
   await preview('Redirects');
   check(plan.items.length===2&&plan.items.filter(i=>i.held).length===1,'screening');
   byId('pick').click();
   check(selection.size===1,'held destination excluded');
   byId('execute').click();await wait(1400);await refresh();
   check(!byId('reviews').hidden,'review case');
   const actions=byId('cases').querySelectorAll('button');
   check(actions.length===3,'review actions');
   actions[2].click();await wait(400);await refresh();
   const reviewed=await (await fetch('/diagnostics.json')).json();
   check(reviewed.reviews.length===1&&reviewed.promoted===0,'local decision');
   await fetch('/PASS-'+innerWidth);
 }catch(e){await fetch('/FAIL-'+encodeURIComponent(e.message))}
})();
"""


class Mock(Fake):
    def verify(self,row,domain):
        time.sleep(.8)
        if domain=='company.de':
            return dict(verdict='review',category='address_mismatch',reason='different postcode',
                        proof='https://company.de/imprint',basis='mock registry evidence')
        if row['lei']=='0':
            return dict(verdict='error',category='timeout',reason='timed out')
        return super().verify(row,domain)


class Probe(Console):
    def do_GET(self):
        if self.path.startswith(('/PASS-','/FAIL-')):
            print(self.path,flush=True)
            self.server.success=self.path.startswith('/PASS-')
            self.server.event.set()
            return self.reply({})
        super().do_GET()

    def reply(self,body,code=200,mime='application/json'):
        if self.path=='/console42.js':
            body+=SCRIPT
        super().reply(body,code,mime)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(('127.0.0.1',0),Probe) as server:
        server.runner=Runner(fixture(),Path(tmp),Mock())
        server.runner.plan.observe('0','company.com',['https://company.de/','https://other.example/'])
        server.event=threading.Event()
        threading.Thread(target=server.serve_forever,daemon=True).start()
        subprocess.Popen([*sys.argv[1:],f'http://127.0.0.1:{server.server_port}/'])
        assert server.event.wait(45) and server.success
        server.shutdown()
