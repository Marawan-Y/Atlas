"""WO-006. No external traffic or production writes."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from benchmark42 import Console, ThreadingHTTPServer, TOKEN
from controls423 import redirect_risk
from identity42 import Verifier
from resolution42 import Runner, Plan
from tests.test_identity42 import ABSENT, ROW
from tests.test_resolution42 import fixture, Fake


def pilot():
    # The first six entries score below the 50 subsequent tied candidates.
    options = [dict(domain=f'test{i}.'+('com' if i<6 else 'de'),score=10,
                    blocked=False,veto=False) for i in range(56)]
    return Plan([dict(lei='L',name='Test GmbH')],[],
                [dict(lei='L',baseline='missing',status='conflict',ranked=options)],set())


class Controls(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.runner=Runner(fixture(),self.folder,Fake())

    def test_pilot_fixed_across_partial_run_restart_and_completion(self):
        r=Runner(pilot(),self.folder/'pilot',Fake())
        items=r.preview('P3')['items']
        self.assertEqual(items[0]['domain'],'test6.de')
        self.assertTrue(all(i['held'] for i in items[50:]))
        self.assertEqual(sum(bool(i['token']) for i in items),50)
        token=items[3]['token']
        for tokens,limit in [([],1),([token,token],2),([token],0),([token],True),([token],51),
                             ([token,items[0]['token']],1),(['x'*64],1),([None],1)]:
            with self.assertRaises(ValueError):
                r.start('P3',tokens,limit)
        r.start('P3',[token],1)
        r.thread.join()
        r=Runner(pilot(),self.folder/'pilot',Fake())
        self.assertEqual(r.status()['pilot_done'],1)
        with self.assertRaises(ValueError):
            r.start('P3',[token],1)
        remaining=[i['token'] for i in r.preview('P3')['items'] if i['token']]
        r.start('P3',remaining,49)
        r.thread.join()
        self.assertEqual(r.status()['pilot_done'],50)
        self.assertFalse(any(i['token'] for i in r.preview('P3')['items']))
        self.assertEqual(r.status()['promoted'],0)

    def test_redirect_holds(self):
        row=dict(name='Example Tools GmbH',parent='Acme AG')
        for domain,expected in [('exampletools.com','possible migration'),
            ('acme.com','possible parent'),('static1.squarespace.com','shared infrastructure'),
            ('ww38.exampletools.de','possible parking'),('domainmarkt.de','possible parking'),
            ('example-group.de','possible group or brand'),('random.de','no clear relationship'),
            ('exampletools.unrelated.com','unclassified host')]:
            self.assertEqual(redirect_risk(row,domain,['example-tools.de']),expected)
        r=self.runner
        r.plan.observe('0','example-tools.de',['https://exampletools.com/','https://random.de/'])
        ok,held=r.preview('Redirects')['items']
        self.assertIsNone(held['token'])
        with self.assertRaises(ValueError):
            r.start('Redirects')
        r.plan.accept('P0',r.plan.jobs['P0'][0],dict(verdict='verified'))
        with self.assertRaises(ValueError):
            r.start('Redirects',[ok['token']],1)

    def test_address_review_is_local_versioned_and_stale_safe(self):
        r=self.runner
        with patch.object(r.verifier,'verify',return_value=dict(
                verdict='review',category='address_mismatch',proof='https://test.example')):
            r.start('P0')
            r.thread.join()
        row=r.status()['records'][0]
        token=row['review']['token']
        r.annotate(token,'defer')
        with self.assertRaises(ValueError):
            r.annotate(token,'reject match')
        r=Runner(fixture(),self.folder,Fake())
        current=r.status()['records'][0]['review']
        self.assertEqual(current['decision']['action'],'defer')
        r.annotate(current['token'],'reject match')
        with self.assertRaises(ValueError):
            r.retry(row['token'])
        r.annotate(r.status()['records'][0]['review']['token'],'confirmed discrepancy')
        self.assertEqual(r.status()['checked'],2)
        self.assertIsNone(r.plan.resolve('0')['selected'])
        r.retry(row['token'])
        r.thread.join()
        self.assertIsNone(r.status()['records'][0]['review'])
        self.assertEqual(len(r.status(full=True)['reviews']),3)

    def test_trial_api(self):
        with ThreadingHTTPServer(('127.0.0.1',0),Console) as server:
            server.runner=Runner(pilot(),self.folder/'pilot',Fake())
            threading.Thread(target=server.serve_forever,daemon=True).start()
            self.addCleanup(server.shutdown)
            base='http://127.0.0.1:'+str(server.server_port)
            with urlopen(base+'/pending/P3') as response:
                token=json.load(response)['items'][1]['token']
            def submit(path,headers,body):
                with urlopen(Request(base+path,data=json.dumps(body).encode(),headers=headers)) as reply:
                    return reply.status
            headers={'X-Atlas':TOKEN}
            valid=dict(tokens=[token],limit=1)
            for path,h,body in [('/run/P3',{},valid),('/start/P3',headers,{}),
                    ('/run/P3',headers,dict(tokens=['test.example'],limit=1)),
                    ('/run/P3',headers,dict(limit=1)),('/start/Redirects',headers,{})]:
                with self.assertRaises(HTTPError):
                    submit(path,h,body)
            self.assertEqual(submit('/run/P3',headers,valid),202)
            server.runner.thread.join()
            self.assertEqual(server.runner.status()['checked'],1)
            server.shutdown()

    def test_short_frankfurt_review_never_aliases_oder(self):
        row=dict(ROW,name='Example AG',court='Amtsgericht Frankfurt am Main')
        for court,extra,expected in [('Frankfurt','', 'review'),('Frankfurt (Oder)','', 'conflict'),
                ('Frankfurt',' HRB 999','conflict'),('Frankfurt am Main','','verified')]:
            page='Example AG i.A. Liquidatoren Registergericht '+court+' HRB 33'+extra
            v=Verifier({})
            with patch.object(v,'_request',side_effect=[ABSENT,(200,'',page.encode())]):
                result=v.verify(row,'example.de')
            self.assertEqual(result['verdict'],expected)
            if expected=='review':
                self.assertIn('liquidation notice',result['reason'])
                self.assertEqual(result['category'],'ambiguous_court')
