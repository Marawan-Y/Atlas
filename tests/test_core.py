import csv,json,unittest,tempfile,threading,os,time
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from contextlib import closing
import atlas,api,engine,registry,enrich,network,research,portals
from engine import settings,enqueue,claim,process
from registry import connect
from tests.fixtures import SITE,BOARD,FEED,PAGES,Mock,add

class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)
        self.db=connect(self.path/'run.db',True)
        self.cfg=dict(settings(),workers=1,retry_seconds=0)
        add(self.db)
    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()
    def row(self):
        return dict(self.db.execute("select * from company where lei='DEMO'").fetchone())
    def execute(self,net,mode='initial',worker=research.inspect):
        return process(self.db,enqueue(self.db,mode),self.cfg,net,threading.Event(),worker)
    def test_pipeline(self):
        self.assertTrue(self.execute(Mock()))
        p=api.profile(self.db,'DEMO')
        self.assertEqual(p['result'],'complete')
        self.assertEqual(p['scope'],'Multinational signal')
        self.assertEqual(p['provider'],'ashby')
        self.assertEqual(p['verified'],1)
        self.assertEqual(api.counts(self.db,{'q':'MQTT'})['total'],1)
        facts={v['kind'] for v in p['facts']}
        self.assertFalse({'Technology','Product','Project','Team','Recruitment inbox','Role','Hiring signal','Identity'}-facts)
        self.assertTrue(all(v['url'].startswith('https:') for v in p['facts']))
        self.assertTrue(self.execute(Mock(),'all'))
        self.assertEqual(len(p['facts']),len(api.profile(self.db,'DEMO')['facts']))
    def test_no_website(self):
        with patch.object(research,'discover',return_value=[]):
            c=dict(self.row(),website='')
            self.assertEqual(research.inspect(c,Mock(),self.cfg)['result'],'unresolved')
    def test_wikidata(self):
        class WD:
            def get(self,url,**kw):
                v={'search':[{'id':'Q1'}]} if 'wbsearch' in url else {'entities':{'Q1':{'claims':{k:[{'mainsnak':{'datavalue':{'value':v}}}] for k,v in [('P1278','DEMO'),('P856',SITE)]}}}}
                return json.dumps(v).encode(),url
        self.assertEqual(enrich.discover(WD(),self.row()),[(SITE,'https://www.wikidata.org/wiki/Q1',True)])
    def test_bulk(self):
        self.assertIsNone(enrich.match(self.db,dict(name='Demo Robotics GmbH',city='Regensburg',lei='OTHER')))
        hit=dict(name='Demo Robotics GmbH',city='Regensburg',projectid='123',technology='ROS|Python')
        self.assertEqual(enrich.merge(self.db,[hit],'cordis'),(1,1))
        self.assertTrue(any(f['kind']=='Project ID' for f in api.profile(self.db,'DEMO')['facts']))
        add(self.db,'SECOND')
        self.assertIsNone(enrich.match(self.db,hit))
    def test_ownership(self):
        enrich.merge(self.db,[dict(lei='DEMO',parentcountry='DE',operations='Multinational')],'approved.csv',True)
        self.assertEqual(api.counts(self.db,{'scope':'Multinational','parent':'de'})['total'],1)
        self.assertEqual(api.counts(self.db,{'parent':'other'})['total'],0)
    def test_identity_conflict(self):
        net=Mock(dict(PAGES,**{SITE+'impressum':'Demo Robotics GmbH 10115 Berlin'}))
        self.execute(net)
        self.assertEqual(self.row()['result'],'review')
        self.assertNotIn(FEED,net.calls)
    def test_multiple_candidates(self):
        enrich.merge(self.db,[{'lei':'DEMO','website':x} for x in [SITE,'https://other.example/']],'src')
        net=Mock()
        self.execute(net)
        self.assertEqual((self.row()['result'],net.calls),('review',[]))
    def test_robots_and_urls(self):
        for s in ['javascript:1','https://user@a.example','http://example.org','https://localhost','https://127.0.0.1','https://test.local','https://a.example:12']:
            self.assertFalse(network.clean(s))
        cl=network.Client(self.cfg)
        with patch.object(cl,'_raw',return_value=(200,'',b'User-agent: *\nDisallow: /')):
            with self.assertRaises(network.Unavailable):cl.get(SITE)
        with patch('socket.getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
            with self.assertRaises(network.Unavailable):network.PublicHTTPS('test.example').connect()
    def test_cache(self):
        cl=research.Cached(self.cfg,self.path/'cache')
        with patch.object(network.Client,'get',return_value=(b'abc',SITE)) as get:
            self.assertEqual(cl.get(SITE),cl.get(SITE))
            self.assertEqual(get.call_count,1)
        cl.disk.close()
    def test_feed_outage(self):
        self.execute(Mock({k:v for k,v in PAGES.items() if k!=FEED}))
        self.assertEqual(self.row()['result'],'partial')
        self.assertEqual(len(api.profile(self.db,'DEMO')['attempts']),3)
        self.assertEqual(self.row()['readable'],0)
    def test_no_false_negative(self):
        self.execute(Mock())
        self.execute(Mock({}),'all')
        self.assertEqual(self.row()['result'],'failed')
        self.assertTrue(api.profile(self.db,'DEMO')['facts'])
        self.assertEqual(self.row()['verified'],0)
    def test_stop_and_recovery(self):
        add(self.db,'OLD',status='ceased')
        rid=enqueue(self.db,'initial')
        self.assertEqual(len(claim(self.db,2)),1)
        self.db.close()
        self.db=connect(self.path/'run.db')
        self.assertEqual(enqueue(self.db,'all'),rid)
        stop=threading.Event();stop.set()
        self.assertFalse(process(self.db,rid,self.cfg,Mock(),stop))
        self.assertTrue(self.execute(Mock()))
        self.assertEqual(self.row()['result'],'complete')
        self.assertEqual(len(api.profile(self.db,'DEMO')['attempts']),1)
    def test_source_down(self):
        add(self.db,'SECOND','')
        self.assertFalse(self.execute(Mock()))
        self.assertEqual(api.progress(self.db)['remaining'],{'queued':1})
    def test_retry(self):
        n=[]
        def flaky(c,net,cfg):
            n.append(1)
            if len(n)==1:raise network.Unavailable('503')
            return research.inspect(c,net,cfg)
        self.execute(Mock(),worker=flaky)
        self.assertEqual(self.row()['result'],'complete')
        self.assertEqual(len(n),2)
    def test_sources(self):
        cases=[
            ('greenhouse',{'jobs':[{'id':1,'title':'Designer','absolute_url':SITE}]}),
            ('lever',[{'id':2,'text':'Designer','hostedUrl':SITE}])]
        for key,data in cases:
            self.assertEqual(next(portals.parse(key,'demo',json.dumps(data).encode()))['title'],'Designer')
        raw=b'<workzag-jobs><position><id>11</id><name>Developer</name></position></workzag-jobs>'
        self.assertEqual(next(portals.parse('personio','abc.jobs.personio.de',raw))['title'],'Developer')
        with self.assertRaises(ValueError):list(portals.parse('personio','test',b'<!DOCTYPE test>'))
    def test_bad_snapshot(self):
        (self.path/'x').write_bytes(b'invalid')
        (self.path/'m').write_text('{"x":{"bytes":7,"sha256":"bad"}}')
        with self.assertRaisesRegex(ValueError,'Checksum'):registry.bootstrap(self.db,self.path,self.path/'m')
    def test_export_filters(self):
        self.assertEqual(api.safe('=bad'),"'=bad")
        self.assertEqual(api.counts(self.db,{'city':"x' OR 1=1 --"})['total'],0)
        self.assertEqual(api.counts(self.db,{'sector':'Robotics & automation','city':'Regensburg'})['total'],1)
        self.assertEqual(api.rows(self.db,{'after':'A'})['items'][0]['lei'],'DEMO')
    def test_http(self):
        self.db.close()
        os.replace(self.path/'run.db',self.path/'atlas.db')
        with patch.object(atlas,'DATA',self.path),atlas.ThreadingHTTPServer(('127.0.0.1',0),atlas.Handler) as s:
            threading.Thread(target=s.serve_forever,daemon=True).start()
            base='http://127.0.0.1:'+str(s.server_port)
            try:
                for path in ['/','/app.js','/map.json','/style.css','/api/v1/summary','/api/v1/companies/DEMO','/api/v1/filters','/api/v1/progress','/api/v1/benchmark']:
                    with urlopen(base+path) as r:self.assertEqual(r.status,200)
                with self.assertRaises(HTTPError) as e:urlopen(Request(base+'/control/all',data=b''))
                self.assertEqual(e.exception.code,403)
                with self.assertRaises(HTTPError):urlopen(base+'/state/atlas.db')
            finally:s.shutdown()
    def test_exclusive(self):
        with engine.lock(self.path):
            with self.assertRaises(RuntimeError):
                with engine.lock(self.path):pass
    def test_text_model(self):
        import language
        self.assertEqual(language.infer('credit insurance pensions investments')[0],'Finance & insurance')
        self.assertIsNone(language.infer('Welcome everyone!'))
    def test_import_verified(self):
        with self.db:
            enrich.merge(self.db,[dict(lei='DEMO',website=SITE,industry='Robotics',careersurl=BOARD)],'approved.csv',True)
        self.execute(Mock(dict(PAGES,**{SITE:'Public website without an imprint'})))
        self.assertEqual(self.row()['verified'],1)
        self.assertEqual(self.row()['provider'],'ashby')
    def test_csv_zip(self):
        import io,zipfile
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,'w') as z:z.writestr('organisation.csv','name;country;projectID\nDemo;DE;111')
        self.assertEqual(list(enrich.zip_rows(raw))[0]['projectid'],'111')
    def test_priority_and_scope(self):
        add(self.db,'Y','')
        add(self.db,'Z','',status='unknown')
        rid=enqueue(self.db,'initial')
        self.assertEqual(claim(self.db,1)[0]['lei'],'DEMO')
        self.assertEqual(enqueue(self.db,'initial'),rid)
        self.assertEqual(len(claim(self.db,10)),2)
    def test_official_link_cannot_override_conflict(self):
        net=Mock(dict(PAGES,**{SITE+'impressum':'Demo Robotics GmbH • HRB 99 Hamburg'}))
        self.execute(net)
        self.assertEqual(self.row()['verified'],0)
    def test_registration_conflict_even_same_postcode(self):
        self.assertFalse(research.identity(self.row(),'Demo Robotics GmbH • HRB 99 93047 Regensburg'))
