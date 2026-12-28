"""Reconstruct the original P0 checkpoint in a disposable folder. No network."""
import json
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from identity42 import Verifier
from resolution42 import Runner, load


def main(report):
    data=json.loads(report.read_text(encoding='utf-8-sig'))
    plan=load()
    assert data['fingerprint']==plan.key
    records=[(e['lei'],o['domain'],o['current']) for e in data['entities']
             for o in e['ranked'] if o.get('current')]
    assert len(records)==36 and [(lei,domain) for lei,domain,_ in records]==plan.jobs['P0']
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        with closing(sqlite3.connect(folder/'progress.sqlite')) as db, db:
            db.execute('create table config (id integer primary key, fingerprint text)')
            db.execute('insert into config values (1,?)',(plan.key,))
            db.execute('create table checks (batch,lei,domain,result,primary key(lei,domain))')
            db.executemany('insert into checks values(?,?,?,?)',
                           [('P0',lei,domain,json.dumps(r)) for lei,domain,r in records])
        verifier=Verifier({})
        runner=Runner(plan,folder,verifier)
        start=runner.status(full=True)
        for key in ('confidence','verdicts','checked','verified','failed_companies','promoted'):
            assert start[key]==data[key],key
        assert start['failures']['response_too_large']==1 and start['unresolved_checked']==34
        assert start['failure_stages']=={'robots':17,'home':1}
        assert start['batches']['P1']['done']==0
        print('P0 restored',start['checked'],start['verdicts'],start['failures'],flush=True)
        # Synthetic public-notice fragments, checked against the real registry rows.
        cases=[
            ('be1eye.de','Be1Eye GmbH Am Neumarkt 30 22041 Hamburg Registergericht AG Hamburg HRB 133323','verified'),
            ('unmuessig-timber.com','Unmüssig Timber GmbH Bertoldstraße 44 D-79098 Freiburg Registry court AG Freiburg Registration number 1219','verified'),
            ('kaleidoscube.com','Kaleidoscube GmbH Mörikestraße 67 70199 Stuttgart HRB 772864','verified'),
            ('merkel-czeschner.de','Merkel-Czeschner GmbH Oberwaldstraße 4 76474 Au am Rhein HRB 520419','conflict'),
            ('kimmig.ch','Kimmig ski instructors','unproven')]
        for domain,notice,expected in cases:
            entry=next(r for r in start['records'] if r['domain']==domain)
            answers=[(404,'',b''),(200,'',b'<a href="/legalnote">Legal Note</a>'),
                     (200,'',notice.encode())]
            with patch.object(verifier,'_request',side_effect=answers) as mock:
                runner.retry(entry['token'])
                runner.thread.join()
                assert mock.call_count==3
            result=plan.results[entry['lei'],domain]
            assert result['verdict']==expected,(domain,result)
            print(domain,expected,result['basis'])
        end=runner.status(full=True)
        assert end['checked']==36 and end['attempts']==41 and end['batches']['P1']['done']==0
        with closing(sqlite3.connect(folder/'before-421.sqlite')) as db:
            assert db.execute('pragma integrity_check').fetchall()==[('ok',)]
            assert db.execute('select count(*) from checks').fetchone()==(36,)
        restored=Runner(load(),folder,verifier).status(full=True)
        assert restored['entities']==end['entities']
        for entity in restored['entities']:
            for option in entity['ranked']:
                if option.get('current'):
                    key=entity['lei'],option['domain']
                    assert (option['history']+[option['current']])[0]==next(
                        r for lei,domain,r in records if (lei,domain)==key)
        print('All 36 original records preserved after mock rechecks and restart. P1 untouched.')


if __name__=='__main__':
    main(Path(sys.argv[1]))
