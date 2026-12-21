"""Rehearse a V2 upgrade and a population-wide source join in disposable state."""
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path

import benchmark
import engine
import registry
import warehouse


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/'state'
        folder.mkdir()
        path=folder/'atlas.db'
        with closing(registry.connect(path)) as db:
            db.executescript((registry.ROOT/'schema.sql').read_text().split('-- V3')[0])
            registry.bootstrap(db)
            registry.seeds(db)
            with db:
                registry.put(db,'seeded',registry.now())
                registry.put(db,'atlas_v2','fresh')
            rid=engine.enqueue(db,'initial')
            counts=dict(complete=760,failed=1051,partial=1356,review=804,unresolved=1702)
            with db:
                for outcome,count in counts.items():
                    keys=list(db.execute('select lei from task order by priority desc,lei limit ?',(count,)))
                    db.executemany('update company set result=? where lei=?',[(outcome,k[0]) for k in keys])
                    db.executemany('insert into attempt values(?,?,1,?,?,?)',
                        [(rid,k[0],outcome,'fixture',registry.now()) for k in keys])
                    db.executemany('delete from task where lei=?',keys)
            before=benchmark.census(db)
            assert before['remaining']=={'queued':230667}
        engine.run('init',folder=folder)
        backup,=folder.glob('before-v3-*.sqlite')
        with closing(registry.connect(path)) as db,closing(registry.connect(backup)) as old:
            assert before==benchmark.census(old)==benchmark.census(db)
            for table in ('company','task','runs','attempt','fact','evidence','archive'):
                query='select * from '+table+' order by rowid'
                assert all(tuple(x)==tuple(y) for x,y in zip(old.execute(query),db.execute(query),strict=True))
            print('Before and after match across seven production tables',before,flush=True)
            stop=threading.Event()
            start=time.monotonic()
            warehouse.freeze(db)
            def synthetic(meta):
                for key, in db.execute("select lei from company where status='active'"):
                    yield dict(lei=key,website='https://fixture.example/')
            assert warehouse.stage(db,'fixture',synthetic,stop)
            warehouse.reconcile(db)
            info=benchmark.report(db)
            assert info['pool']['leads']==236340
            assert info['metrics']['candidates']==1000 and not info['accepted']
            assert len(benchmark.candidates(db,'pilot'))==1000
            assert before==benchmark.census(db)
            assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
            assert not db.execute('pragma foreign_key_check').fetchall()
            print('Synthetic join, reconciliation, checks',round(time.monotonic()-start,2),'seconds',flush=True)


if __name__=='__main__':
    main()
