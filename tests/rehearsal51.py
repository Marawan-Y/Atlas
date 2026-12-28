"""Disposable full-registry V5.1 rehearsal. All enrichment is synthetic."""
import hashlib
import json
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from shutil import copyfile
from unittest.mock import patch

import assess50
from registry import ROOT

STAMP = '2026-12-26T16:00:00+00:00'


def fixture(root):
    root.mkdir(exist_ok=True)
    (root/'state').mkdir()
    copyfile(ROOT/'manifest.json', root/'manifest.json')
    uri = (ROOT/'state/atlas.db').resolve().as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as live, closing(sqlite3.connect(root/'state/atlas.db')) as db:
        live.backup(db)
        # Work exclusively on the disposable copy.
        for table in ('fact','evidence','attempt','v3_label'):
            db.execute('delete from '+table)
        db.execute("""update company set website='',board='',site_basis='',board_basis='',industry='',
                   sector='',parent='',brand='',scope='',verified=0,readable=0,provider='',reason='',
                   checked='',due=0,result='pending' where status='active'""")
        db.execute("update company set website='',board='' where status!='active'")
        rows = db.execute("select lei,name from company where status='active' order by lei limit 3971").fetchall()
        for i, (lei, name) in enumerate(rows):
            site = f'https://org{i}.example/'
            board = f'https://jobs.lever.co/tenant{i}' if i < 1539 else ''
            ok, readable = int(i < 2065), int(i < 693)
            result = 'partial' if ok else 'review'
            db.execute("""update company set website=?,site_basis='snapshot',verified=?,board=?,
                board_basis='official link',provider='lever',readable=?,result=?,checked=?,due=? where lei=?""",
                (site,ok,board,readable,result,STAMP,1802000000,lei))
            db.execute('insert into attempt(lei,outcome,stamp) values(?,?,?)',(lei,result,STAMP))
            if not ok:
                continue
            text = ('We design and manufacture industrial sensors for applications in production.' if i%2
                    else 'Wir entwickeln und fertigen industrielle Sensoren für die Fertigung.')
            text = f'Accept all cookies | {text} Our product series is Atlas {i}.'
            facts = [('Identity',' '.join(name.split())[:420],site,'legal name + registration','matched'),
                     ('Overview',text,site,'excerpt','observed'),
                     ('About',text,site+'about','excerpt','observed'),
                     ('Technology','Python',site,'mention','signal')]
            if i < 14:
                facts.append(('Sector conflict','A vs B',site,'classifier disagreement','review'))
            if board:
                facts.append(('Career link',board,site,'navigation','linked'))
            if readable:
                facts.append(('Feed',f'https://api.lever.co/v0/postings/tenant{i}?mode=json',board,'public ATS','observed'))
            db.executemany('insert into fact values(?,?,?,?,?,?,?,?)',
                           [(lei,*f,STAMP,STAMP) for f in facts])
        db.commit()
    s = assess50.run(root/'baseline',root=root,now=datetime(2026,12,26,17,tzinfo=timezone.utc))
    assert s['classification']['company_text']['rows']==2065 and s['readiness']['text with conflict']==14
    assert s['boards']['supported_for_review']==693


def check(root):
    from profile51 import run
    path = root/'state/atlas.db'
    before = hashlib.sha256(path.read_bytes()).digest()
    with patch('socket.getaddrinfo', side_effect=AssertionError('unexpected network')):
        s = run(root/'baseline', root/'result', root=root, expect=2065, conflicts=14)
    assert before == hashlib.sha256(path.read_bytes()).digest()
    assert s['profiles']==2065 and s['review']['random']==300 and s['review']['conflicts']==14
    assert s['board_review']==693 and s['usable_text']==2065
    print(json.dumps(s, indent=2))


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        fixture(Path(tmp))
        check(Path(tmp))
