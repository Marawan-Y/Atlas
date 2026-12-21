"""Offline release checks. No external traffic or operator state."""
import csv
import gzip
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import threading
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import api
import benchmark as bench
import engine
import feeds
import network
import registry
import resilience
import warehouse as wh
from tests.fixtures import add, Mock, SITE


def packed(name, data):
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w') as archive:
        archive.writestr(name,json.dumps(data))
    return f.getvalue()


class Bench(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.path=self.root/'atlas.db'
        self.db=registry.connect(self.path,True)
        self.cfg=engine.settings()
        self.stop=threading.Event()
        add(self.db,site='')
        wh.freeze(self.db)
        self.lead=dict(lei='DEMO',website=SITE,source='https://source.example/a')

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def source(self,name='local/a',rows=None):
        self.assertTrue(wh.stage(self.db,name,lambda m:rows or [self.lead],self.stop))
        wh.reconcile(self.db)

    def test_backup_previous_state(self):
        with self.db:
            registry.put(self.db,'atlas_v2','yes')
            self.db.execute("insert into attempt values(1,'DEMO',1,'unresolved','original','yesterday')")
            self.db.execute("insert into fact values('DEMO','Product','A','URL','old','review','then','now')")
        engine.enqueue(self.db,'initial')
        engine.claim(self.db,1)
        self.db.close()
        resilience.migrate(self.path,'v3')
        resilience.migrate(self.path,'v3')
        self.db=registry.connect(self.path,True)
        files=list(self.root.glob('before-v3*.sqlite'))
        self.assertEqual(len(files),1)
        with closing(sqlite3.connect(files[0])) as backup:
            self.assertEqual(backup.execute('pragma integrity_check').fetchone()[0],'ok')
            for table in ('company','task','attempt','fact','runs'):
                self.assertEqual(backup.execute('select * from '+table).fetchall(),
                                 list(map(tuple,self.db.execute('select * from '+table))))

    def test_sample_is_frozen_and_conflict_is_held(self):
        add(self.db,'SECOND','')
        wh.freeze(self.db)
        self.source()
        self.source('local/b',[dict(self.lead,website='https://other.example')])
        self.assertEqual(bench.report(self.db)['metrics']['sample'],1)
        self.assertEqual(bench.report(self.db)['metrics']['conflicts'],1)
        self.assertEqual(bench.candidates(self.db,'verify'),[])
        self.assertEqual(bench.report(self.db)['sources'][0]['exclusive_hits'],0)

    def test_rollback_and_refresh(self):
        self.source()
        def bad(meta):
            yield dict(self.lead,website='https://bad.example')
            raise ValueError('truncated')
        self.assertFalse(wh.stage(self.db,'local/a',bad,self.stop))
        wh.reconcile(self.db)
        self.assertEqual(self.db.execute('select website from v3_choice').fetchone()[0],SITE)
        self.assertEqual(bench.report(self.db)['sources'][0]['error'],'truncated')
        self.source(rows=[dict(self.lead,website='https://new.example')])
        self.assertEqual(self.db.execute('select website from v3_choice').fetchone()[0],'https://new.example/')
        self.assertEqual(self.db.execute('select count(*) from v3_lead').fetchone()[0],2)

    def test_cancellation(self):
        self.stop.set()
        self.assertFalse(wh.stage(self.db,'cancel',lambda m:[self.lead],self.stop))
        self.assertFalse(self.db.execute('select * from v3_lead').fetchall())

    def test_readonly_pilot_then_promotion(self):
        self.source()
        rid=engine.enqueue(self.db,'initial')
        original=api.profile(self.db,'DEMO')
        bench.probe(self.db,'pilot',self.cfg,Mock(),self.stop)
        self.assertEqual(original,api.profile(self.db,'DEMO'))
        self.assertEqual(bench.candidates(self.db,'pilot'),[])
        info=bench.report(self.db)
        self.assertIsNone(info['metrics']['precision'])
        self.assertFalse(info['accepted'])
        self.assertEqual(info['metrics']['verified'],1)
        self.assertEqual(api.progress(self.db)['remaining'],dict(queued=1))
        bench.export(self.db,self.root)
        with (self.root/'sample.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(next(csv.DictReader(f))['identity_url'],SITE+'impressum')
        bench.probe(self.db,'verify',self.cfg,Mock(),self.stop)
        self.assertEqual(bench.report(self.db)['promoted'],1)
        obj=api.profile(self.db,'DEMO')
        self.assertEqual(obj['result'],'complete')
        self.assertEqual(obj['attempts'][0]['run'],rid)
        self.assertEqual(obj['links'][0]['source_url'],self.lead['source'])
        self.assertEqual(bench.candidates(self.db,'verify'),[])
        self.assertTrue(api.progress(self.db)['run']['finished'])

    def test_failure_retains_queue(self):
        self.source()
        engine.enqueue(self.db,'initial')
        for pages in [{},{SITE:'Other GmbH'}]:
            with self.db:
                self.db.execute('delete from v3_probe')
            bench.probe(self.db,'verify',self.cfg,Mock(pages),self.stop)
            self.assertEqual(api.progress(self.db)['remaining'],dict(queued=1))
            self.assertEqual(api.profile(self.db,'DEMO')['website'],'')
            self.assertEqual(bench.candidates(self.db,'verify'),[])

    def test_labels_atomic_and_negative_veto(self):
        self.source()
        bench.probe(self.db,'pilot',self.cfg,Mock(),self.stop)
        p=self.root/'reviews.csv'
        header='lei,domain,correct\nDEMO,demo.example,0\n'
        p.write_text(header+'DEMO,wrong.example,1\n')
        with self.assertRaises(ValueError):
            bench.labels(self.db,p)
        self.assertFalse(self.db.execute('select * from v3_label').fetchall())
        p.write_text(header)
        bench.labels(self.db,p)
        self.assertEqual(bench.report(self.db)['metrics']['precision'],0)
        self.assertEqual(bench.candidates(self.db,'verify'),[])

    def test_guard_does_not_consume_unknowns(self):
        add(self.db,'KNOWN')
        net=Mock()
        self.assertFalse(engine.process(self.db,engine.enqueue(self.db,'initial'),
            dict(self.cfg,sites_only=True,lookup=False),net,self.stop))
        self.assertEqual(api.progress(self.db)['lanes'],dict(discovery=1))
        self.assertFalse(any('wikidata' in u for u in net.calls))

    def test_local_matching_and_held_evidence(self):
        for k,v in [('name','wrong GmbH'),('country','US'),('postcode','12345'),
                    ('website','https://127.0.0.1/'),('lei','other')]:
            self.assertIsNone(wh.resolve(self.db,dict(self.lead,**{k:v})))
        with self.db:
            self.db.execute("insert into evidence values('DEMO','old','','https://other.example/','','','')")
        self.source()
        self.assertFalse(bench.candidates(self.db,'verify'))

    def test_graph(self):
        p=self.root/'sample-domain-vertices.txt.gz'
        p.write_bytes(gzip.compress(b'11\tde.demo-robotics\t99\n12\tcom.demorobotics\t3\n'))
        wh.refresh(self.db,'benchmark',self.cfg,None,self.stop,self.root,self.root)
        choice=self.db.execute('select * from v3_choice').fetchone()
        self.assertEqual((choice['weight'],choice['domain']),(1,'demo-robotics.de'))
        self.assertEqual(api.profile(self.db,'DEMO')['verified'],0)
        add(self.db,'TWIN','')
        self.assertEqual(list(feeds.vertices(self.db,p,self.stop,{})),[])

    def test_data_and_ror(self):
        a=dict(name='Demo Robotics GmbH',address='Street\n93047 Regensburg\nDeutschland',
               web=SITE,slug='demo')
        z=packed('data-master/companies/demo.json',a)
        self.assertEqual(list(feeds.archive('datenanfragen',io.BytesIO(z)))[0]['city'],'Regensburg')
        org=dict(status='active',names=[dict(value=a['name'],types=['ror_display'])],
                 id='https://ror.org/example',links=[dict(type='website',value=SITE)],
                 locations=[dict(geonames_details=dict(country_code='DE',name='Regensburg'))])
        payload=packed('v2.0-ror-data.json',[org,dict(org,status='inactive')])
        info=dict(size=len(payload),key='release.zip',links={'self':'https://zenodo.org/demo'},
                  checksum='md5:'+hashlib.md5(payload,usedforsecurity=False).hexdigest())
        class Net:
            def get(self,url,*a,**kw):
                return (json.dumps(dict(files=[info])).encode() if url==feeds.ROR else payload),url
        self.assertEqual(len(list(feeds.online(Net(),'ror',{}))),1)
        info['size']=3
        with self.assertRaises(ValueError):
            list(feeds.online(Net(),'ror',{}))
        for bad in ['[{},','[{},]','[] trailing']:
            with self.assertRaises(ValueError):
                list(feeds.json_array(io.StringIO(bad)))
        self.assertEqual(len(list(feeds.json_array(io.StringIO(json.dumps([{'a':'y'*70000},{}]))))),2)

    def test_isolated_sources_and_ttl(self):
        def fake(net,src,meta):
            if src=='wikidata':
                raise network.Unavailable('HTTP 429')
            yield self.lead
        with patch.object(feeds,'online',side_effect=fake) as reader:
            for i in range(2):
                self.assertEqual(wh.refresh(self.db,'acquire',self.cfg,Mock(),self.stop,
                    self.root,self.root),['wikidata'])
            self.assertEqual(reader.call_count,5)
        self.assertEqual(bench.report(self.db)['independent'],3)
        self.assertEqual(bench.report(self.db)['metrics']['candidates'],1)
        self.assertEqual(api.profile(self.db,'DEMO')['website'],'')

    def test_name_limit_and_outage(self):
        with patch('enrich.discover',side_effect=network.Unavailable('HTTP 429')):
            self.assertEqual(bench.targeted(self.db,self.cfg,Mock(),self.stop),['wikidata'])
        with patch('enrich.discover',return_value=[(SITE,'https://www.wikidata.org/wiki/Q1',False)]) as search:
            for i in range(2):
                bench.targeted(self.db,self.cfg,Mock(),self.stop)
            self.assertEqual(search.call_count,1)
        self.assertEqual(bench.report(self.db)['independent'],0)

    def test_graph_cache_crc_and_partial(self):
        class Stream:
            def get(self,*a,**kw):
                self.sink.write(b'bad')
        with self.assertRaises(gzip.BadGzipFile):
            feeds.download_graph(self.root,self.cfg,self.stop,Stream())
        self.assertFalse(list(self.root.glob('*.part')))
        class Good:
            def get(self,*a,**kw):
                self.sink.write(gzip.compress(b'123\tde.demo-robotics\t3\n'))
        p=feeds.download_graph(self.root,self.cfg,self.stop,Good())
        self.assertEqual(p,feeds.download_graph(self.root,self.cfg,self.stop,Stream()))

    def test_dump(self):
        p=self.root/'tiny.wikidata.json.gz'
        claims={key:[{'mainsnak':{'datavalue':{'value':value}}}]
                for key,value in [('P1278','DEMO'),('P856',SITE)]}
        p.write_bytes(gzip.compress(('[\n'+json.dumps(dict(id='Q11',claims=claims))+'\n]').encode()))
        wh.refresh(self.db,'benchmark',self.cfg,None,self.stop,self.root,self.root)
        self.assertEqual(self.db.execute('select proof from v3_choice').fetchone()[0],
                         'https://www.wikidata.org/wiki/Q11')

    def test_combined_command_no_publication(self):
        folder=self.root/'state'
        folder.mkdir()
        engine.enqueue(self.db,'initial')
        before=bench.census(self.db)
        # Isolate all filesystem sources from real operator files.
        def refresh(*args):
            return wh.refresh(*args,imports=folder)
        with patch.object(bench,'refresh',side_effect=refresh), \
             patch.object(feeds,'online',return_value=[self.lead]), \
             patch.object(feeds,'download_graph',side_effect=network.Unavailable('HTTP 503')):
            self.assertFalse(bench.execute(self.db,'v3-full',self.cfg,Mock(),self.stop,folder))
        data=json.loads((self.root/'output/benchmark/summary.json').read_text())
        self.assertEqual(before,bench.census(self.db))
        self.assertTrue(data['preservation']['unchanged'])
        self.assertEqual(data['metrics']['verified'],1)
        self.assertFalse(data['accepted'])
        self.assertEqual(data['independent'],4)

    def test_osm(self):
        p=self.root/'tiny.osm.csv'
        p.write_text('@type,@id,name,addr:city,website\nnode,123,Demo Robotics GmbH,Regensburg,demo.example')
        wh.refresh(self.db,'benchmark',self.cfg,None,self.stop,self.root,self.root)
        self.assertEqual(self.db.execute('select proof from v3_choice').fetchone()[0],
                         'https://www.openstreetmap.org/node/123')


@unittest.skipUnless(os.getenv('ATLAS_SCALE')=='1','Enable ATLAS_SCALE')
class Scale(unittest.TestCase):
    def test_full_frame(self):
        with tempfile.TemporaryDirectory() as tmp,closing(registry.connect(Path(tmp)/'db',True)) as db:
            engine.prepare(db)
            wh.freeze(db)
            frame=bench.report(db)['frame']
            self.assertEqual((frame['eligible'],frame['size'],frame['strata']),(236316,1000,145))
            self.assertEqual(frame['digest'],'8950350621bdc1394d2fe07e3bd6bce74c61ed1b9d7d16e27e507c4779dc3e0d')
            keys=[r[0] for r in db.execute('select lei from v3_sample order by ordinal')]
            stop=threading.Event()
            cfg=engine.settings()
            for i,src in enumerate(('ror','cordis','wikidata')):
                rows=[dict(lei=lei,website='https://demo.example') for lei in keys[i*200:(i+1)*200]]
                self.assertTrue(wh.stage(db,src,lambda m:rows,stop))
            wh.reconcile(db)
            stats=bench.report(db)
            self.assertEqual(stats['metrics']['discovery'],.6)
            self.assertFalse(stats['accepted'])
            with patch('enrich.discover',return_value=[]) as search:
                bench.targeted(db,cfg,Mock(),stop)
                self.assertEqual(search.call_count,25)
            self.assertEqual(db.execute('pragma integrity_check').fetchone()[0],'ok')
            self.assertFalse(db.execute('pragma foreign_key_check').fetchall())
