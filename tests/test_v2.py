import json
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import api
import engine
import enrich
import network
import portals
import research
import resilience
from registry import connect
from tests.fixtures import add, Mock, SITE, PAGES


class Release(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'atlas.db'
        self.db=connect(self.path,True)
        self.cfg=dict(engine.settings(),workers=2,retry_seconds=0)
        add(self.db)

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def test_v1_resume_and_backup(self):
        db=self.db
        add(db,'second','')
        rid=engine.enqueue(db,'initial')
        first=engine.claim(db,1)[0]
        with db:
            engine.save(db,first,research.inspect(first,Mock(),self.cfg),self.cfg)
            db.execute('drop table health')
            db.execute('drop index lane')
        engine.claim(db,1)
        self.db.close()
        resilience.migrate(self.path)
        resilience.migrate(self.path)
        self.db=connect(self.path,True)
        copies=list(self.path.parent.glob('before-v2*'))
        self.assertEqual(len(copies),1)
        with closing(sqlite3.connect(copies[0])) as old:
            self.assertEqual(old.execute('select phase from task').fetchone()[0],'running')
        self.assertEqual(engine.enqueue(self.db,'initial'),rid)
        self.assertEqual(engine.claim(self.db,1)[0]['lei'],'second')
        self.assertEqual(len(api.profile(self.db,'DEMO')['attempts']),1)
        self.assertTrue(api.profile(self.db,'DEMO')['facts'])

    def test_discovery_outage_drains_sites(self):
        add(self.db,'second','')
        add(self.db,'third')
        r=engine.enqueue(self.db,'initial')
        with self.db:self.db.execute("update task set ready=? where lei='third'",(int(time.time())+1,))
        self.assertFalse(engine.process(self.db,r,self.cfg,Mock(),threading.Event()))
        self.assertEqual(api.progress(self.db)['lanes'],{'discovery':1})
        self.assertEqual(api.progress(self.db)['outcomes']['complete'],2)

    def test_auto_resume(self):
        with self.db:self.db.execute("update company set website=''")
        err=network.Unavailable('HTTP 429 at www.wikidata.org')
        with patch.object(research,'discover',side_effect=[err,[]]) as source:
            cfg=dict(self.cfg,retry_seconds=1)
            self.assertTrue(engine.process(self.db,engine.enqueue(self.db,'initial'),cfg,Mock(),threading.Event()))
            self.assertEqual(source.call_count,2)

    def test_health(self):
        cl=network.Client(self.cfg)
        with patch.object(cl,'_request',return_value=(429,'',b'')):
            with self.assertRaises(network.Unavailable):cl.get(SITE,api=True)
        with self.db:cl.flush(self.db)
        item=api.progress(self.db)['sources'][0]
        self.assertEqual(item['errors'],1)
        self.assertGreater(item['spacing'],1.3)
        self.assertEqual(resilience.delay('123'),123)
        self.assertEqual(resilience.category('certificate expired'),'certificate')

    def test_ror(self):
        p=self.path.with_name('open.ror.jsonl')
        p.write_text(json.dumps(dict(id='https://ror.org/example',status='active',
          names=[dict(value='Demo Robotics GmbH',types=['label'])],
          locations=[dict(geonames_details=dict(country_code='DE',name='Regensburg'))],
          links=[dict(type='website',value=SITE)])))
        self.assertEqual(enrich.merge(self.db,enrich.records(p),p.name),(1,1))

    def test_dynamic_and_parent(self):
        org={'legalName':'Demo Robotics GmbH','parentOrganization':{'name':'Robot Group','headquarters':{'addressCountry':'NL'}}}
        script='<script type="application/ld+json">'+json.dumps(org)+'</script>'
        page='<script id="__NEXT_DATA__" type="application/json">{"jobs":[{"title":"Test","jobUrl":"/roles/test"}]}</script>'
        pages=dict(PAGES)
        pages[SITE]+=script
        pages[SITE+'career']=page
        engine.process(self.db,engine.enqueue(self.db,'initial'),self.cfg,Mock(pages),threading.Event())
        obj=api.profile(self.db,'DEMO')
        self.assertEqual(obj['parent_country'],'NL')
        self.assertTrue(obj['quality']['fields']['Role'])
        self.assertTrue(obj['quality']['fields']['parent'])
        self.assertEqual(obj['result'],'complete')

    def test_feeds(self):
        for url,obj in [( 'https://demo.recruitee.com/',dict(offers=[dict(title='Engineer',careers_url=SITE)])),
                        ('https://careers.smartrecruiters.com/demo',dict(content=[dict(name='Developer',id=7)])),
                        ('https://apply.workable.com/demo/',dict(results=[dict(title='Manager',shortcode='m')]))]:
            provider,token=portals.adapter(url)
            self.assertEqual(len(list(portals.parse(provider,token,json.dumps(obj)))),1)

    def test_gaps_and_reasons(self):
        pages=dict(PAGES)
        pages[SITE]='Demo Robotics GmbH 93047 Regensburg'
        engine.process(self.db,engine.enqueue(self.db,'initial'),self.cfg,Mock(pages),threading.Event())
        p=api.profile(self.db,'DEMO')
        self.assertIn('Missing',p['reason'])
        self.assertIn('careers',p['quality']['missing'])
        engine.enqueue(self.db,'gaps')
        self.assertEqual(len(engine.claim(self.db,1)),1)

    def test_variant_and_conflict(self):
        c=dict(self.db.execute("select * from company").fetchone(),street='Ring 12')
        self.assertTrue(research.identity(c,'DemoRobotics GmbH Ring 12 93047 Regensburg'))
        self.assertFalse(research.identity(c,'DemoRobotics GmbH Ring 12 93047 HRB 999'))
        self.assertFalse(research.identity(c,'DemoRobotics GmbH 93047'))

    def test_sector_conflict(self):
        with patch.object(research,'infer',return_value=('Finance & insurance',.9,['bank','credit'])):
            c=dict(self.db.execute("select * from company").fetchone())
            d=research.inspect(c,Mock(),self.cfg)
            self.assertTrue(any(f[0]=='Sector conflict' for f in d['facts']))
