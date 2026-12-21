"""Append-only source snapshots and reproducible, source-blind sampling."""
import collections
import hashlib
import json
import time
from datetime import datetime, timezone

import feeds
from enrich import match, website
from network import clean
from registry import get, log, now, put, norm, ROOT
from research import host

SIZE = 1000
SEED = 'atlas-missing-v3-01'


def freeze(db):
    """Proportional state × legal-form quotas, largest remainders, stable hash order."""
    if get(db,'v3_frame'):
        return
    groups = collections.defaultdict(list)
    for lei,state,form,result in db.execute("""select lei,state,form,result from company
                where status='active' and website='' and board='' and verified=0"""):
        rank = hashlib.sha256((SEED+lei).encode()).digest()
        groups[json.dumps([state,form],ensure_ascii=False)].append((rank,lei,result))
    n = sum(map(len,groups.values()))
    size = min(SIZE,n)
    quotas = {k:len(v)*size//n for k,v in groups.items()}
    for k in sorted(groups,key=lambda k:(-(len(groups[k])*size%n),k))[:size-sum(quotas.values())]:
        quotas[k]+=1
    sample = sorted((rank,lei,k,result) for k,v in groups.items()
                    for rank,lei,result in sorted(v)[:quotas[k]])
    digest = hashlib.sha256('\n'.join(x[1] for x in sample).encode()).hexdigest()
    with db:
        db.executemany('insert into v3_sample values(?,?,?,?)',
                       [(lei,k,result,i) for i,(_,lei,k,result) in enumerate(sample,1)])
        put(db,'v3_frame',json.dumps(dict(size=size,eligible=n,seed=SEED,digest=digest,
                                           strata=sum(q>0 for q in quotas.values()),stamp=now())))
        log(db,'benchmark','frozen',f'{size} / {n} eligible, {digest[:12]}')


def resolve(db,row):
    """Return one attributable proposal. Never convert weak graph hits into LEI evidence."""
    raw = (row.get('website') or row.get('organisationurl') or row.get('organizationurl')
           or row.get('contactwebsite') or row.get('url') or '')
    site = website(raw)
    if not site:
        return
    c = match(db,row)
    if c is None or c['status']!='active':
        return
    if row.get('lei') and row.get('name') and norm(row['name'])!=c['namekey']:
        return
    if row.get('lei') and any(row.get(k) and norm(row[k])!=norm(c[k]) for k in ('postcode','city')):
        return
    if row.get('graph') is True:
        basis,weight = 'graph stem only',1
    elif row.get('lei'):
        basis,weight = 'LEI',4
    else:
        basis,weight = 'legal name + location',3
    proof = clean(row.get('source') or '')
    if not proof and row.get('projectid','').isdigit():
        proof = 'https://cordis.europa.eu/project/id/'+row['projectid']
    return c['lei'],host(site),site,proof,basis,weight


def stage(db,source,reader,stop,version='',ttl=0):
    """One transaction per source, including its cursor. Keep last good batch on failure."""
    last=db.execute("""select * from v3_batch where source=? and error=''
                       order by id desc limit 1""",(source,)).fetchone()
    if last:
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(last['stamp'])).total_seconds()
        if (version and version==last['version']) or (ttl and 0<=age<ttl*86400):
            return True
    meta={'version':version}
    start=time.monotonic()
    count=0
    print('Staging',source,flush=True)
    try:
        with db:
            bid=db.execute("insert into v3_batch(source,stamp,error) values(?,?,'')",
                           (source,now())).lastrowid
            for count,row in enumerate(reader(meta),1):
                if stop.is_set():
                    raise InterruptedError('Paused')
                lead=resolve(db,row)
                if lead:
                    db.execute('insert or ignore into v3_lead values(?,?,?,?,?,?,?)',(bid,*lead))
            if stop.is_set():
                raise InterruptedError('Paused')
            count=meta.get('nodes',count)
            if not count:
                raise ValueError('No usable source records')
            linked=db.execute('select count(distinct lei) from v3_lead where batch=?',(bid,)).fetchone()[0]
            if not linked and ((last and last['linked']) or source in feeds.SOURCES or source=='commoncrawl'):
                raise ValueError('No joins. Check source format.')
            db.execute('update v3_batch set version=?,rows_seen=?,linked=?,seconds=? where id=?',
                       (meta['version'],count,linked,round(time.monotonic()-start,3),bid))
            log(db,'staged',source,f'{count} records, {linked} linked companies')
        return True
    except Exception as exc:
        with db:
            db.execute('insert into v3_batch(source,stamp,version,rows_seen,linked,seconds,error) values(?,?,?,?,?,?,?)',
                       (source,now(),version,count,0,round(time.monotonic()-start,3),str(exc)[:300] or type(exc).__name__))
            log(db,'source error',source,exc)
        return False


def reconcile(db):
    # Independent candidates are never resolved by first-row wins. Prefer stronger
    # attribution on a shared domain. Even one competing domain blocks dispatch.
    db.create_function('atlas_host',1,host)
    with db:
        db.execute('delete from v3_choice')
        db.execute("""insert into v3_choice
          with ranked as (
            select *,row_number() over(partition by lei order by weight desc,source,website,proof) as pos,
                   min(domain) over(partition by lei) as lo,max(domain) over(partition by lei) as hi
            from v3_current
          )
          select lei,domain,website,source,proof,basis,weight,lo<>hi from ranked where pos=1""")
        db.execute("""update v3_choice set alternatives=1 where exists
            (select 1 from evidence e where e.lei=v3_choice.lei and e.website!=''
             and atlas_host(e.website)<>v3_choice.domain)""")


def refresh(db,kind,cfg,net,stop,folder,imports=ROOT/'warehouse'):
    freeze(db)
    issues=[]
    files=sorted(p for p in imports.glob('*') if p.name!='reviews.csv' and p.is_file() and not p.is_symlink() and
                 p.name.endswith(('.csv','.csv.gz','.ror.jsonl','.zip','-domain-vertices.txt.gz',
                                   '.wikidata.json.gz','.wikidata.json.bz2')))
    for p in files:
        if stop.is_set():
            break
        if not stage(db,'local/'+p.name,lambda m:feeds.local(db,p,stop,m),stop,
                     f'{p.stat().st_size}/{p.stat().st_mtime_ns}'):
            issues.append(p.name)
    if kind in ('acquire','v3','v3-full'):
        for src in cfg['sources']+['datenanfragen','ror']:
            if stop.is_set():
                break
            if not stage(db,src,lambda m:feeds.online(net,src,m),stop,ttl=cfg['bulk_refresh_days']):
                issues.append(src)
            with db:
                if hasattr(net,'flush'):
                    net.flush(db)
    if kind in ('graph','v3-full') and not stop.is_set():
        def graph(meta):
            path=feeds.download_graph(folder,cfg,stop)
            yield from feeds.vertices(db,path,stop,meta)
        if not stage(db,'commoncrawl',graph,stop,feeds.RELEASE):
            issues.append('commoncrawl')
    reconcile(db)
    return issues
