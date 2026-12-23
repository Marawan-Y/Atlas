"""Replay a private V4.2.3 export into a disposable checkpoint; no traffic."""
import json
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

from resolution42 import Runner, load


def snapshot(report):
    return {e['lei']:(e['selected'],{o['domain']:(o['history'],o['current'])
            for o in e['ranked']}) for e in report['entities']}


def main(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    plan = load()
    assert data['fingerprint']==plan.key and data['version']=='4.2.3'
    by_pair = {(e['lei'],o['domain']):o for e in data['entities'] for o in e['ranked']}
    checks, attempts = [], []
    for r in data['records']:
        pair = r['lei'],r['domain']
        option = by_pair[pair]
        for check in option['history']+[option['current']]:
            row = (r['batch'],*pair,json.dumps(check))
            (checks if check.get('version','4.2')=='4.2' else attempts).append(row)
    attempts.sort(key=lambda r:json.loads(r[-1])['stamp'])
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        with closing(sqlite3.connect(folder/'progress.sqlite')) as db, db:
            db.execute('create table config (id integer primary key, fingerprint text)')
            db.execute('insert into config values (1,?)',(plan.key,))
            for table,rows in [('checks',checks),('attempts421',attempts)]:
                db.execute('create table '+table+' (batch,lei,domain,result)')
                db.executemany('insert into '+table+' values(?,?,?,?)',rows)
            db.execute('create table reviews423 (lei,domain,attempt,action,stamp)')
            db.executemany('insert into reviews423 values(:lei,:domain,:attempt,:action,:stamp)',data['reviews'])
        verifier = Mock()
        result = Runner(plan,folder,verifier).status(full=True)
        verifier.verify.assert_not_called()
        for key in ('verdicts','checked','attempts','verified','promoted','digest','fingerprint','confidence',
                    'sources','issues','reviews','redirect_screen','pilot_done'):
            assert result[key]==data[key],key
        assert snapshot(result)==snapshot(data)
        assert result['pilot']['done']==50 and result['pilot']['held']==1996
        assert result['pilot']['verdicts']=={'error':31,'conflict':9,'unproven':10}
        assert result['pilot']['complete'] and result['batches']['P3']['eta']==0
        assert sum(bool(r['review']) for r in result['records'])==4
        assert (result['checked'],result['attempts'],result['verified'],result['promoted'])==(310,325,77,0)
        with closing(sqlite3.connect(folder/'before-424.sqlite')) as db:
            assert db.execute('pragma integrity_check').fetchall()==[('ok',)]
        print('P3 restored with all saved attempts and selections intact:',result['pilot'])


if __name__=='__main__':
    main(Path(sys.argv[1]))
