"""Non-publishing workload tests with fake HTTPS and a disposable checkpoint."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from benchmark42 import Console, ThreadingHTTPServer, TOKEN
from resolution42 import Plan, Runner, read_rows


def fixture(veto=()):
    rows = [dict(lei=str(i),name='Company '+str(i)) for i in range(7)]
    graph=[]
    for i, scores in enumerate([[30],[30],[30,10],[10],[10,10],[30,30],[0]]):
        options=[dict(domain=f't{i}-{j}.example',score=s,blocked=False,veto=False)
                 for j,s in enumerate(scores)]
        graph.append(dict(lei=str(i),baseline='candidate' if i==5 else 'missing',
                          status='conflict' if len(options)>1 else 'review',ranked=options))
    live=[dict(lei='5',domain='t5-1.example',v4=dict(verdict='verified',basis='LEI'))]
    return Plan(rows,live,graph,set(veto))


class Fake:
    def verify(self,row,domain):
        return dict(verdict='verified',basis='fixture',proof='https://'+domain+'/')


class Integration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.plan=fixture()
        self.runner=Runner(self.plan,self.folder,Fake())

    def test_priority_and_strong_evidence(self):
        self.assertEqual([len(self.plan.jobs[k]) for k in ('P0','P1','P2','P3')],[2,1,1,2])
        with self.assertRaises(ValueError):
            self.runner.start('P1')
        entry=self.plan.resolve('5')
        self.assertEqual(entry['ranked'][0]['domain'],'t5-1.example')
        self.assertEqual(len(entry['ranked']),2)
        self.plan.accept('Recheck',('5','t5-1.example'),dict(verdict='conflict'))
        self.assertIsNone(self.plan.resolve('5')['selected'])
        self.assertEqual(self.plan.resolve('5')['status'],'conflict')
        self.assertEqual(fixture([('5','t5-1.example')]).jobs['Recheck'],[])

    def test_pause_resume_and_stale_checkpoint(self):
        entered,release=threading.Event(),threading.Event()
        class Slow(Fake):
            def verify(self,row,domain):
                entered.set()
                release.wait(5)
                return super().verify(row,domain)
        r=self.runner
        r.verifier=Slow()
        r.start('P0')
        self.assertTrue(entered.wait(2))
        with self.assertRaises(ValueError):
            r.start('P0')
        r.stop.set()
        release.set()
        r.thread.join(3)
        self.assertEqual(r.status()['checked'],1)
        resumed=Runner(fixture(),self.folder,Fake())
        resumed.start('P0')
        resumed.thread.join(3)
        self.assertEqual(resumed.status()['checked'],2)
        with self.assertRaises(ValueError):
            resumed.start('P0')
        with self.assertRaises(ValueError):
            Runner(fixture([('0','t0-0.example')]),self.folder,Fake())

    def test_redirect_is_separate_and_conflicting_verifications_held(self):
        p=self.plan
        p.accept('P0',('0','t0-0.example'),dict(verdict='unproven',redirects=[
            'https://other.example/','https://other.example/path','http://bad.example/']))
        self.assertEqual(p.jobs['Redirects'],[('0','other.example')])
        self.assertIsNone(p.resolve('0')['selected'])
        p.accept('Redirects',('0','other.example'),dict(verdict='verified',redirects=['https://third.example/']))
        self.assertEqual(len(p.jobs['Redirects']),1)
        self.assertEqual(p.resolve('0')['selected'],'other.example')
        for pair in p.jobs['P3']:
            p.accept('P3',pair,dict(verdict='verified'))
        self.assertIsNone(p.resolve('4')['selected'])
        self.assertEqual(p.resolve('4')['status'],'conflict')

    def test_integrity(self):
        path=self.folder/'corrupt.jsonl'
        path.write_text('{}')
        with self.assertRaises(ValueError):
            read_rows(path,'different')

    def test_local_controls_and_export(self):
        with ThreadingHTTPServer(('127.0.0.1',0),Console) as server:
            server.runner=self.runner
            threading.Thread(target=server.serve_forever,daemon=True).start()
            base=f'http://127.0.0.1:{server.server_port}'
            try:
                for headers in ({},{'X-Atlas':TOKEN,'Host':'other.example'}):
                    with self.assertRaises(HTTPError) as err:
                        urlopen(Request(base+'/start/P0',data=b'',headers=headers))
                    self.assertEqual(err.exception.code,403)
                with urlopen(Request(base+'/start/P0',data=b'',headers={'X-Atlas':TOKEN})) as response:
                    self.assertEqual(response.status,202)
                self.runner.thread.join(3)
                with urlopen(base+'/diagnostics.json') as response:
                    data=json.load(response)
                self.assertEqual(data['checked'],2)
                self.assertEqual(data['promoted'],0)
                self.assertEqual(data['sources']['stem']['verified'],2)
                self.assertEqual(len(data['entities']),7)
            finally:
                server.shutdown()
