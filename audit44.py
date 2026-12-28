"""WO-011. Offline reconciliation of the fixed Atlas registry and its local projection."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path

from registry import ROOT, city_name, norm
from identity44 import analyse
from report44 import render

MANIFEST = 'f71a7b4608bc61963ab749b15da9e43409bdc35a370a208a81e8bb94c6d3ef8e'
HEADER = '9b4a9e5acb7d7710460bcebb470a93e84795ac4c387774ac21a554af05cdbee3'
TOTALS = {'active':236340, 'ceased':13227, 'unknown':533}
# Immutable projection of registry.bootstrap. Mutable enrichment is deliberately separate.
FIELDS = ('lei','uuid','name','namekey','city','postcode','state','status','registry_url',
          'part','form','street','registered','raw_city','raw_state','updated','reg_no')
EXTRA = ('ordinal','authority','court','register_type','register_number','euid','lei_status',
         'checksum_ok','successor','direct_parent','ultimate_parent','city_key','street_key')
SCHEMA = """
create table identity(
    lei text primary key not null, uuid text unique not null, name text, namekey text,
    city text, postcode text, state text, status text, registry_url text, part text,
    form text, street text, registered text, raw_city text, raw_state text, updated text,
    reg_no text, ordinal integer, authority text, court text, register_type text,
    register_number text, euid text, lei_status text, checksum_ok integer, successor text,
    direct_parent text, ultimate_parent text, city_key text, street_key text,
    unique(part,ordinal));
create view canonical as select lei as canonical_lei, * from identity
    where status='active' and checksum_ok=1 and lei_status in
    ('ISSUED','LAPSED','PENDING_ARCHIVAL','PENDING_TRANSFER');
create view history as select * from identity where status='ceased';
create view quarantine as select * from identity where status!='ceased'
    and lei not in (select canonical_lei from canonical);
"""


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def checksum_ok(lei):
    if not re.fullmatch('[A-Z0-9]{18}[0-9]{2}',lei):
        return False
    digits = ''.join(str(int(c,36)) for c in lei[:18])
    return int(lei[-2:]) == 98 - int(digits+'00') % 97


def project(a, part, ordinal):
    lei = a['lei']
    if not lei or not a['legal_name'].strip() or str(uuid.UUID(a['company_uuid'])) != a['company_uuid']:
        raise ValueError(f'Invalid identity in {part} record {ordinal}')
    basis = a['status_basis']
    status = re.search(r'(?:RegistrationStatus=|\bLEI )([A-Z_]+)\b',basis)
    successor = re.search(r'\bsuccessor LEI ([A-Z0-9]{20})\b',basis)
    city = city_name(a['reg_city'])
    street = re.sub(r'\b(\w*?)str(?= \d)',r'\1strasse',norm(a['reg_street']))
    return (lei,a['company_uuid'],a['legal_name'],norm(a['legal_name']),city,a['reg_postcode'],
            a['reg_bundesland'],a['status'],a['primary_source_url'],part,a['legal_form'] or 'Unknown',
            a['reg_street'],a['founding_date'],a['reg_city'],a['reg_bundesland'],a['source_updated_at'],
            a['register_type']+' '+a['register_number'],ordinal,a['register_ra_code'].strip().upper(),
            norm(a['register_court']),a['register_type'].strip().upper(),a['register_number'].strip().upper(),
            a['euid'].strip().upper(),status[1] if status else 'UNPARSED',int(checksum_ok(lei)),
            successor[1] if successor else '',a['direct_parent_lei'],a['ultimate_parent_lei'],norm(city),street)


def records(root, manifest):
    for name,info in sorted(manifest.items()):
        path = root/'input'/name
        # Decode the exact bytes that passed validation.
        raw = path.read_bytes()
        if len(raw)!=info['bytes'] or hashlib.sha256(raw).hexdigest()!=info['sha256']:
            raise ValueError('Snapshot bytes changed: '+name)
        with gzip.open(io.BytesIO(raw),'rt',encoding='utf-8-sig',newline='') as stream:
            rows = csv.DictReader(stream,strict=True)
            if fingerprint(rows.fieldnames)!=HEADER:
                raise ValueError('Unexpected snapshot header')
            count = 0
            for count,row in enumerate(rows,1):
                if None in row or None in row.values():
                    raise ValueError(f'Malformed input in {name} record {count}')
                yield project(row,name,count)
            if count!=info['rows']:
                raise ValueError('Snapshot part count mismatch: '+name)


def stage(db, rows):
    columns = ','.join(FIELDS+EXTRA)
    markers = ','.join('?' for _ in FIELDS+EXTRA)
    db.executescript(SCHEMA)
    db.executemany(f'insert into identity({columns}) values({markers})',rows)
    db.execute("""create temp table regions as select city,postcode,min(state) as region
        from identity where state!='' and postcode!='' group by city,postcode
        having count(distinct state)=1""")
    db.execute('create unique index temp.region_key on regions(city,postcode)')
    db.execute("""update identity set state=coalesce((select region from regions r
        where r.city=identity.city and r.postcode=identity.postcode),'Unknown') where state=''""")


def reconcile(db, expected):
    counts = dict(db.execute('select status,count(*) from identity group by status'))
    if counts != expected:
        raise ValueError('Snapshot status totals changed')
    if db.execute('select count(*) from live.company').fetchone()[0] != sum(counts.values()):
        raise ValueError('Unexpected company count')
    different = ' or '.join(f'i.{key} is not c.{key}' for key in FIELDS)
    bad = db.execute(f"""select i.part,i.ordinal from identity i left join live.company c
                         on i.lei=c.lei where {different} limit 1""").fetchone()
    if bad:
        raise ValueError(f'Local registry differs from {bad[0]} record {bad[1]}')
    # One row per LEI, even when both the source and local projection supply it.
    db.execute("""create table signals(lei text primary key references identity,
        brand text, parent_name text, website text, site_basis text, verified integer,
        board text, board_basis text)""")
    db.execute("""insert into signals select lei,brand,parent,website,site_basis,verified,
                  board,board_basis from live.company""")
    return counts


def run(out, root=ROOT):
    start = time.monotonic()
    manifest = json.loads((root/'manifest.json').read_bytes())
    if fingerprint(manifest)!=MANIFEST:
        raise ValueError('Expected the original four-part Atlas registry')
    uri = (root/'state/atlas.db').resolve().as_uri()+'?mode=ro'
    out.mkdir(parents=True,exist_ok=False)
    tmp = out/'building.sqlite'
    with closing(sqlite3.connect(tmp.resolve().as_uri(),
                                uri=True)) as db:
        db.execute('pragma foreign_keys=on')
        db.execute('pragma temp_store=file')
        db.execute('pragma cache_size=-32000')
        db.execute('attach database ? as live',(uri,))
        with db:
            stage(db,records(root,manifest))
            counts = reconcile(db,TOTALS)
            summary = analyse(db,out)
        if db.execute('pragma main.integrity_check').fetchone()!=('ok',) or db.execute(
                'pragma main.foreign_key_check').fetchone():
            raise ValueError('Audit database failed integrity checks')
    tmp.rename(out/'universe.sqlite')
    summary.update(version='4.4',manifest=MANIFEST,counts=counts,source_rows=sum(counts.values()),
                   reconciled=sum(counts.values()),production_writes=0,merged=0,requests=0,
                   audit_bytes=(out/'universe.sqlite').stat().st_size,
                   elapsed_seconds=round(time.monotonic()-start,3))
    render(summary,out)
    with (out/'summary.partial').open('x',encoding='utf8') as stream:
        json.dump(summary,stream,ensure_ascii=False,indent=2)
    (out/'summary.partial').rename(out/'summary.json')
    return summary


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=Path('output/v44'),help='fresh private folder')
    print(json.dumps(run(parser.parse_args().out),indent=2))
