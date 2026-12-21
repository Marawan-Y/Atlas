"""Additive V1 migration, failure taxonomy and field-level evidence metrics."""
import os
import sqlite3
import time
from email.utils import parsedate_to_datetime
from contextlib import closing

def migrate(path, version="v2"):
    if not path.exists():
        return
    with closing(sqlite3.connect(path,timeout=60)) as db:
        if not db.execute("select 1 from sqlite_master where name='task'").fetchone():
            return
        if db.execute("select 1 from meta where key=?",("atlas_"+version,)).fetchone():
            return
        target=path.with_name('before-'+version+'-'+str(time.time_ns())+'.sqlite')
        temp=target.with_suffix('.tmp')
        with closing(sqlite3.connect(temp)) as out:
            db.backup(out)
            if out.execute('pragma integrity_check').fetchone()[0]!='ok':
                raise RuntimeError('Backup integrity check failed')
        os.replace(temp,target)
        with db:
            db.execute("insert into meta values(?,?)",("atlas_"+version,target.name))
        print('Verified backup before '+version+':',target,flush=True)

def delay(header,default=300):
    try:return max(1,int(header))
    except (TypeError,ValueError,OverflowError):
        try:return max(1,round(parsedate_to_datetime(header).timestamp()-time.time()))
        except (TypeError,ValueError,OverflowError,AttributeError):return default

def category(reason):
    msg=reason.lower()
    for word,label in [('disallowed','robots denied'),('403','forbidden'),('429','rate limit'),
            ('cooldown','cooldown'),('certificate','certificate'),('ssl','TLS'),
            ('getaddrinfo','DNS'),('resolution','DNS'),('timed out','timeout'),
            ('refused','refused'),('robots','robots unavailable'),('http 5','server'),
            ('http 4','client'),('identity','identity'),('static','static / no openings')]:
        if word in msg:return label
    return 'other'

def grade(c,facts):
    fields={'identity':bool(c['verified']),'industry':bool(c['industry']),
            'careers':bool(c['readable']),'parent':bool(c['parent']),
            'operations':c['scope']!='Unknown'}
    kinds={f['kind'] for f in facts}
    for key in ['Project','Technology','Product','Team','Role']:
        fields[key]=key in kinds
    return dict(fields=fields,percent=10*sum(fields.values()),
                missing=[k for k,v in fields.items() if not v])
