"""Integrity-checked GLEIF snapshot and persistent work queues. No spreadsheet writes."""
import csv
import gzip
import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'state'
OUT = ROOT / 'output'

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def norm(value):
    text = unicodedata.normalize("NFKC", value or '').casefold()
    return re.sub(r'[^a-z0-9äöü]+', ' ', text).strip()

def connect(path,init=False):
    db=sqlite3.connect(path, timeout=60)
    db.row_factory=sqlite3.Row
    db.execute('pragma foreign_keys=ON')
    db.execute('pragma cache_size=-32000')
    if init:db.executescript((ROOT/'schema.sql').read_text())
    return db

from taxonomy import city_name,classify,footprint

def log(db,kind,subject,msg):
    print(f'{kind} | {subject} | {msg}', flush=True)
    db.execute('INSERT INTO event VALUES (?,?,?,?)',(now(),kind,subject,str(msg)[:500]))

def get(db,k):
    row=db.execute('SELECT value FROM meta WHERE key=?',(k,)).fetchone()
    return row[0] if row else ''

def put(db,k,v):
    db.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',(k,v))

def bootstrap(db, folder=ROOT/'input', manifest=ROOT/'manifest.json'):
    manifest_bytes=manifest.read_bytes()
    key=hashlib.sha256(manifest_bytes).hexdigest()
    if get(db,'bootstrap')==key:
        if db.execute("SELECT COUNT(*) FROM company").fetchone()[0]!=250100:
            raise ValueError('Registry row count changed. Preserve state and restore the database from backup.')
        return
    if get(db,'bootstrap'):
        raise ValueError('Snapshot changed. Use a new installation to preserve existing state.')
    total=0
    with db:
        for name,info in sorted(json.loads(manifest_bytes).items()):
            part=folder/name
            if part.stat().st_size!=info['bytes'] or hashlib.sha256(part.read_bytes()).hexdigest()!=info['sha256']:
                raise ValueError(f'Checksum failed: {name}. Restore original input.')
            with gzip.open(part,'rt',encoding='utf-8-sig',newline='') as fh:
                rows=csv.DictReader(fh)
                if len(rows.fieldnames)!=59 or len(set(rows.fieldnames))!=59:
                    raise ValueError('Unexpected schema')
                count=0
                for a in rows:
                    if not a['lei'] or not a['company_uuid'] or None in a or None in a.values():
                        raise ValueError(f'Malformed input in {name}, record {count+1}')
                    site=a['website']
                    board=a['careers_url']
                    db.execute("""INSERT INTO company(lei,uuid,name,namekey,city,postcode,state,
                       status,registry_url,part,website,site_basis,industry,board,board_basis,form,street,registered,raw_city,raw_state,parent,parent_country,sector,scope,updated,reg_no,search)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (a['lei'],a['company_uuid'],a['legal_name'],norm(a['legal_name']),city_name(a['reg_city']),
                        a['reg_postcode'],a['reg_bundesland'],a['status'],a['primary_source_url'],
                        name,site,'snapshot' if site else '',a['industry_text'],board,
                        'snapshot' if board else '',a['legal_form'] or 'Unknown',a['reg_street'],
                        a['founding_date'],a['reg_city'],a['reg_bundesland'],a['ultimate_parent_name'] or a['direct_parent_name'],
                        a['ultimate_parent_hq_country'],classify(a['industry_text'] or a['legal_name']),
                        'Unknown',a['source_updated_at'],
                        a['register_type']+' '+a['register_number'],norm(a['legal_name'])))
                    count+=1
                if count!=info['rows']:
                    raise ValueError(f'Row count mismatch: {name}')
                total+=count
                log(db,'ingested',name,count)
        counts=dict(db.execute('SELECT status,count(*) FROM company GROUP BY status'))
        if total!=250100 or counts!={'active':236340,'ceased':13227,'unknown':533}:
            raise ValueError(f'Unexpected snapshot: {counts}')
        
        db.execute("""CREATE TEMP TABLE location AS SELECT city,postcode,min(state) region FROM company
            WHERE state!='' AND postcode!='' GROUP BY city,postcode HAVING count(distinct state)=1""")
        db.execute('CREATE INDEX loc ON location(city,postcode)')
        db.execute("""UPDATE company SET state=coalesce((select region from location l where l.city=company.city
                  and l.postcode=company.postcode),'Unknown') WHERE state=''""")
        db.execute("UPDATE company SET result='excluded' WHERE status!='active'")
        put(db,'bootstrap',key)
        put(db,'ingested_at',now())

def seeds(db, path=ROOT/'boards.csv'):
    with db, path.open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            row=db.execute('SELECT * FROM company WHERE lei=?',(r['lei'],)).fetchone()
            if not row or norm(r['brand']).replace(' ','') not in row['namekey'].replace(' ',''):
                raise ValueError('Seed brand mismatch: '+r['brand'])
            if not row['board']:
                db.execute("""UPDATE company SET board=?,brand=?,board_basis='brand lead' WHERE lei=?""",(r['board'],r['brand'],r['lei']))

