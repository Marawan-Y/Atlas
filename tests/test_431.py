"""WO-009 exercises actual adapters and verification with fake transports."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import acquire431 as osm
import benchmark431 as bench
from network import Unavailable
from sources43 import Index, observations
from tests.test_identity42 import HOME, PROOF, ROW


def transport(*replies):
    # Exercise Client._request, including its accounting, without opening a socket.
    responses = []
    for status, data in replies:
        response = Mock(status=status)
        response.getheader.side_effect = lambda name,default=None: default
        response.read.return_value = data
        responses.append(response)
    connection = Mock()
    connection.getresponse.side_effect = responses
    return patch('network.PublicHTTPS',return_value=connection)


def response():
    return dict(osm3s=dict(timestamp_osm_base='2026-05-31T22:37:44Z'), elements=[
        dict(type='area',id=osm.REGIONS['bremen'][2]),
        dict(type='node',id=18,tags={'name':'Demo AG','addr:city':'Bremen','website':'demo.example'}),
        dict(type='count',tags=dict(nodes='1',ways='0',relations='0',total='1'))])


class Regional(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_api_receipt_cache_and_tamper(self):
        url = osm.endpoint('bremen')
        self.assertIn('DE-HB',url)
        with transport((200,json.dumps(response()).encode())) as http:
            path, info = osm.acquire(self.root,'bremen')
            self.assertEqual(info['requests'],1)
            self.assertEqual(next(observations('osm',path))['website'],'demo.example')
            self.assertEqual(osm.acquire(self.root,'bremen')[1]['requests'],0)
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                osm.acquire(self.root,'bremen')
            self.assertEqual(http.call_count,1)

    def test_server_failure_and_no_automatic_retry(self):
        for region,reply in [('bremen',(403,'',b'')),('berlin',(302,'https://foreign.example',b'')),
                             ('hamburg',(200,'',b'<html>runtime error</html>'))]:
            with patch.object(osm.Client,'_request',return_value=reply) as http:
                with self.assertRaises((Unavailable,ValueError)):
                    osm.acquire(self.root,region)
                self.assertTrue((self.root/region/'failure.json').exists())
                self.assertFalse((self.root/region/'receipt.json').exists())
                with self.assertRaises(ValueError):
                    osm.acquire(self.root,region)
                self.assertEqual(http.call_count,1)

    def test_partial_wrong_region_duplicate_and_count(self):
        path = self.root/'in.csv.gz'
        for change in ('partial','wrong','duplicate','count'):
            data = response()
            rows = data['elements']
            if change=='partial':
                data['remark']='timeout'
            elif change=='wrong':
                rows[0]['id'] += 1
            elif change=='duplicate':
                rows.insert(1,rows[1])
            else:
                rows[-1]['tags']['total']='2'
            with self.assertRaises(ValueError):
                osm.extract(json.dumps(data).encode(),'bremen',path)
            self.assertFalse(list(self.root.iterdir()))

    def test_incompatible_options_before_traffic(self):
        for args in (['--fetch'],['--region','bremen'],['--osm','x','--live-limit','1'],
                     ['--osm','x','--confirm','x','--live-limit','1','--diagnostics','x'],
                     ['--fetch','--region','berlin','--confirm','x','--live-limit','1']):
            with self.assertRaises(ValueError):
                bench.run(bench.arguments(['--out',str(self.root/'out'),*args]),self.root)

    def test_geography(self):
        rows = {'a':dict(state='Berlin'),'b':dict(state='Bremen')}
        entities = {k:dict(status='missing') for k in rows}
        results = [dict(lei=k,evidence=[dict(source=s)]) for k,s in
                   [('a','directory'),('b','osm'),('b','osm')]]
        self.assertEqual(bench.regional(rows,entities,results,'berlin'),
                         dict(state='Berlin',sample=1,missing=1,matched=0,missing_matched=0,outside_region=1))

    def test_operator_only_stays_held_even_if_locality_matches(self):
        data = response()
        data['elements'][1]['tags']['operator'] = 'Separate GmbH'
        path = self.root/'in.csv.gz'
        osm.extract(json.dumps(data).encode(),'bremen',path)
        index = Index({'x':dict(name='Separate GmbH',city='Bremen')},
                      [('x','Separate GmbH','Bremen','')])
        self.assertFalse(bench.base.import_source(index,'osm',path)[0])
        links, _ = bench.base.import_source(index,'osm',path,operators=True)
        self.assertEqual(links[0]['holds'],['OSM operator only'])

    def test_optional_native_pbf(self):
        try:
            import osmium
        except ImportError:
            self.skipTest('Optional osmium 4.x')
        path = self.root/'fixture.osm.pbf'
        with osmium.SimpleWriter(str(path)) as writer:
            writer.add_node(osmium.osm.mutable.Node(id=12,location=(10,53),tags={
                'name':'Demo AG','addr:city':'Bremen','contact:website':'demo.example'}))
        item, = observations('osm',path)
        self.assertEqual(item['source'],'https://www.openstreetmap.org/node/12')
        self.assertEqual(item['website'],'demo.example')


class Legal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.plan = SimpleNamespace(key='frozen',rows={'a':dict(ROW,state='Berlin')})
        self.entities = {'a':dict(status='missing')}
        self.row = dict(lei='a',domain='demo.example',disposition='candidate',correct=None,
                        holds=[],evidence=[dict(source='osm')])
        self.summary = dict(labels_sha256=None,sources={'osm':{'sha256':'source'}})
        self.batch = self.preview()

    def preview(self):
        return bench.preview(self.plan,self.entities,[self.row],self.summary,self.folder)

    def collect(self):
        return bench.collect(self.folder,self.plan,self.batch,1,self.batch['confirm'])

    def test_preview_binding_and_cap(self):
        old = self.batch['confirm']
        self.summary['labels_sha256'] = 'edited'
        self.assertNotEqual(old,self.preview()['confirm'])
        with self.assertRaises(ValueError):
            bench.collect(self.folder,self.plan,self.preview(),1,old)
        self.row['disposition']='held'
        self.assertFalse(self.preview()['queue'])
        self.row['disposition']='candidate'
        self.entities['a']['status']='review'
        self.assertFalse(self.preview()['queue'])
        self.entities['a']['status']='missing'
        for i in range(bench.CAP):
            (self.folder/f'{i}.claim').touch()
        self.assertIsNone(self.preview()['confirm'])
        with self.assertRaises(ValueError):
            self.collect()

    def test_interruption_preserves_claim(self):
        with patch('benchmark431.Verifier.verify',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.collect()
        self.assertFalse(self.preview()['queue'])
        with self.assertRaises(FileExistsError):
            self.collect()

    def test_denial_preserved(self):
        with patch('network.Client._request',return_value=(403,'',b'')) as http:
            record, = self.collect()
            self.assertTrue(record['policy_failure'])
            self.assertEqual(http.call_count,1)
        self.assertEqual(bench.outcomes(self.folder,[self.row])['policy_failures'],1)
        self.assertFalse(self.preview()['queue'])

    def test_imprint_and_independent_negative_review(self):
        with transport((404,b''),(200,HOME[2]),(200,PROOF.encode())), patch('network.time.sleep'):
            record, = self.collect()
        self.assertEqual(record['requests'],3)
        self.assertEqual(record['result']['proof'],'https://demo.example/impressum')
        self.assertIsNone(bench.outcomes(self.folder,[self.row])['verified_precision'])
        self.row.update(correct=0,disposition='held')
        self.assertEqual(bench.outcomes(self.folder,[self.row],'osm')['verified_precision'],0)
        self.assertIsNone(bench.outcomes(self.folder,[self.row],'notice')['verified_precision'])

    def test_competing_and_change_are_held(self):
        link = dict(source='notice',matches=['name','reg_no','court'],holds=['conflicting city, postcode'])
        self.row.update(disposition='held',holds=link['holds'],evidence=[link])
        self.assertEqual(bench.reconcile(self.row),'possible address change')
        self.row['holds'].append('multiple proposed domains')
        self.assertEqual(bench.reconcile(self.row),'competing domains')
        self.assertFalse(self.preview()['queue'])
