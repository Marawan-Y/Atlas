"""Full, reproducible offline qualification. Does not read/write the user's state."""
import os,sys,tempfile,threading,time,unittest,sqlite3
from pathlib import Path
from contextlib import closing
from engine import prepare,settings,enqueue,claim,process
from registry import connect
from network import Unavailable
import api

class Offline:
    def get(self,*a,**kw):
        raise Unavailable('fixture • HTTP 403 (network disabled)')

@unittest.skipUnless(os.getenv('ATLAS_SCALE')=='1','Set ATLAS_SCALE=1 for the 250,100-row test')
class Scale(unittest.TestCase):
    def test_population(self):
        with tempfile.TemporaryDirectory() as tmp,closing(connect(Path(tmp)/'scale.db',True)) as db:
            start=time.monotonic()
            prepare(db)
            prepare(db)
            summary=api.counts(db,{})
            self.assertEqual((summary['total'],summary['active']),(250100,236340))
            for k in ('city','state','sector'):self.assertEqual(sum(summary[k].values()),250100)
            self.assertEqual(summary['city']['München'],10952)
            print('Counts',summary['state'],summary['sector'],flush=True)
            print('Bootstrap & group seconds',round(time.monotonic()-start,2),flush=True)
            start=time.monotonic()
            rid=enqueue(db,'initial')
            self.assertEqual(len(claim(db,7)),7)
            self.assertEqual(enqueue(db,'initial'),rid)
            self.assertEqual(db.execute('select count(*) from task').fetchone()[0],236340)
            cfg=dict(settings(),workers=16,lookup=False)
            self.assertTrue(process(db,rid,cfg,Offline(),threading.Event()))
            print('Offline queue seconds',round(time.monotonic()-start,2),flush=True)
            print('Outcomes',api.progress(db)['outcomes'],flush=True)
            self.assertEqual(tuple(db.execute('select count(*),count(distinct lei) from attempt').fetchone()),(236340,236340))
            self.assertEqual(db.execute('select count(*) from task').fetchone()[0],0)
            self.assertEqual(db.execute("select count(*) from company where result='pending'").fetchone()[0],0)
            self.assertEqual(db.execute('pragma integrity_check').fetchone()[0],'ok')
            self.assertEqual(db.execute('pragma foreign_key_check').fetchall(),[])
            api.export(db,Path(tmp))
            import csv
            with open(Path(tmp)/'companies.csv',encoding='utf-8-sig',newline='') as f:
                self.assertEqual(sum(1 for _ in csv.DictReader(f)),250100)
            self.assertEqual(enqueue(db,'due'),rid+1)
            self.assertEqual(db.execute('select count(*) from task').fetchone()[0],0)
