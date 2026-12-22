"""Reconstruct the completed P2 export privately. Never contact an employer."""
import json
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

from resolution42 import Runner, load


def main(report):
    data = json.loads(report.read_text(encoding='utf-8-sig'))
    plan = load()
    assert data['fingerprint']==plan.key and data['version'] in ('4.2.1','4.2.2')
    batches = {(r['lei'],r['domain']):r['batch'] for r in data['records']}
    assert set(batches)==set(plan.jobs['P0']+plan.jobs['P1']+plan.jobs['P2'])
    rows = []
    for e in data['entities']:
        for o in e['ranked']:
            if o.get('current'):
                pair = e['lei'],o['domain']
                for check in o['history']+[o['current']]:
                    rows.append((batches[pair],*pair,json.dumps(check)))
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        with closing(sqlite3.connect(folder/'progress.sqlite')) as db, db:
            db.execute('create table config (id integer primary key, fingerprint text)')
            db.execute('insert into config values (1,?)',(plan.key,))
            for table,legacy in [('checks',True),('attempts421',False)]:
                db.execute('create table '+table+' (batch,lei,domain,result)')
                db.executemany('insert into '+table+' values(?,?,?,?)',
                    [r for r in rows if (json.loads(r[-1]).get('version','4.2')=='4.2')==legacy])
        verifier = Mock()
        runner = Runner(plan,folder,verifier)
        result = runner.status(full=True)
        if data['version']=='4.2.2':
            assert sum(bool(i['token']) for i in runner.preview('P3')['items'])==50
            assert len(result['redirect_preview'])==25
            assert sum(bool(r['review']) for r in result['records'])==3
            print('Redirects',result['redirect_screen'])
        verifier.verify.assert_not_called()
        for key in ('verdicts','checked','attempts','verified','promoted','digest','fingerprint','batches'):
            assert result[key]==data[key],key
        assert (result['checked'],result['attempts'],result['verified'],result['promoted'])==(
            (254,259,74,0) if data['version']=='4.2.1' else (254,268,75,0))
        def snapshot(export):
            return {e['lei']:(e['selected'],{o['domain']:(o['history'],o['current'])
                    for o in e['ranked']}) for e in export['entities']}
        assert snapshot(result)==snapshot(data)
        with closing(sqlite3.connect(folder/'before-423.sqlite')) as db:
            assert db.execute('pragma integrity_check').fetchall()==[('ok',)]
        print('P2 restored with all selections and attempts intact',result['issues'],result['yields'])


if __name__=='__main__':
    main(Path(sys.argv[1]))
