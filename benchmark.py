"""Measure source yield, independently label site identity, promote only proven matches."""
import csv
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

import research
from registry import get, log, now, put, OUT, ROOT
from warehouse import SIZE, freeze, refresh
from api import safe

MODES=('v3','v3-full','benchmark','acquire','graph','pilot','verify','score','targeted')
SAMPLE = """select s.ordinal,c.lei,c.name,c.state,c.form,c.city,c.postcode,s.baseline,
 case when q.alternatives then 'conflict' when q.domain is null then 'missing' else 'candidate' end as decision,
 q.source,q.website,q.domain,q.proof,q.basis,p.verdict,p.reason,p.proof as identity_url,l.correct
 from v3_sample s join company c using(lei) left join v3_choice q using(lei)
 left join v3_probe p on p.id=(select max(id) from v3_probe where lei=q.lei and domain=q.domain)
 left join v3_label l on l.lei=q.lei and l.domain=q.domain order by s.ordinal"""


def labels(db,path):
    with path.open(encoding='utf-8-sig',newline='') as stream, db:
        seen=set()
        for row in csv.DictReader(stream):
            lei,domain,value=row['lei'],row['domain'],row['correct']
            if value=='':
                continue
            if (value not in ('0','1') or lei in seen or not db.execute("""select 1 from v3_sample
                 join v3_choice using(lei) where lei=? and domain=? and alternatives=0""",(lei,domain)).fetchone()):
                raise ValueError('Invalid, duplicate or stale review for '+lei)
            seen.add(lei)
            db.execute('insert or replace into v3_label values(?,?,?,?)',(lei,domain,int(value),now()))
        if not seen:
            raise ValueError('No completed reviews')
        log(db,'review','labels',len(seen))


def metrics(rows):
    n=len(rows)
    choices=[r for r in rows if r['decision']=='candidate']
    verified=[r for r in choices if r['verdict']=='verified']
    reviewed=[r for r in verified if r['correct'] is not None]
    good=sum(r['correct'] for r in reviewed)
    precision=good/len(reviewed) if reviewed else None
    return dict(sample=n,candidates=len(choices),conflicts=sum(r['decision']=='conflict' for r in rows),
                missing=n-len(choices)-sum(r['decision']=='conflict' for r in rows),
                checked=sum(bool(r['verdict']) for r in choices),verified=len(verified),
                errors=sum(r['verdict']=='error' for r in choices),
                unproven=sum(r['verdict']=='unproven' for r in choices),
                reviewed=len(reviewed),wrong=len(reviewed)-good,precision=precision,
                false_match_share=1-precision if reviewed else None,
                discovery=len(choices)/n if n else None,verified_share=len(verified)/n if n else None)


def report(db):
    frame=json.loads(get(db,'v3_frame') or '{}')
    rows=list(db.execute(SAMPLE))
    scores=metrics(rows)
    sources=[dict(r) for r in db.execute("""select b.*,g.stamp as usable_since,g.linked as usable_links,
            g.version as usable_version from v3_batch b left join v3_batch g on g.id=
            (select max(id) from v3_batch where source=b.source and error='')
            where b.id in (select max(id) from v3_batch group by source) order by b.source""")]
    yield_by_source={r['source']:dict(r) for r in db.execute("""with hits as
        (select distinct l.source,l.lei from v3_current l join v3_sample s using(lei)),
        counts as (select lei,count(*) n from hits group by lei)
        select source,count(*) as sample_hits,sum(n=1) as exclusive_hits
        from hits join counts using(lei) group by source""")}
    for r in sources:
        r.update(yield_by_source.get(r['source'],dict(sample_hits=0,exclusive_hits=0)))
        r['selected_verified']=sum(x['source']==r['source'] and x['verdict']=='verified'
                                   and x['decision']=='candidate' for x in rows)
    # Manual files are not assumed independent; mirrors cannot inflate this count.
    independent=sum(r['source'] in ('cordis','datenanfragen','ror','wikidata','commoncrawl')
                    and not r['error'] and bool(r['linked']) for r in sources)
    gates={'population':scores['sample']==SIZE,'discovery':(scores['discovery'] or 0)>=.60,
           'sources':independent>=3,
           'review':scores['reviewed']==scores['verified'] and scores['verified']>=100,
           'precision':(scores['precision'] or 0)>=.95,
           'checks':scores['checked']==scores['candidates'] and scores['checked']>0}
    pool=dict(db.execute("""select count(*) leads,coalesce(sum(q.alternatives),0) conflicts,
            count(case when q.alternatives=0 and c.verified=0 and c.website='' and c.board=''
             and coalesce(l.correct,1)=1 and p.id is null then 1 end) untested
            from v3_choice q join company c using(lei)
            left join v3_label l on l.lei=q.lei and l.domain=q.domain
            left join v3_probe p on p.id=(select max(id) from v3_probe where lei=q.lei and domain=q.domain)""").fetchone())
    return dict(frame=frame,metrics=scores,sources=sources,independent=independent,pool=pool,
                preservation=json.loads(get(db,'v3_preservation') or '{}'),
                gates=gates,accepted=all(gates.values()),
                promoted=db.execute('select count(distinct lei) from v3_probe where promoted=1').fetchone()[0],
                last=json.loads(get(db,'v3_last') or '{}'))


def export(db,folder=OUT/'benchmark'):
    folder.mkdir(exist_ok=True,parents=True)
    for name,query in [('sample',SAMPLE),('sources','select * from v3_batch'),
                       ('checks','select * from v3_probe'),('leads','select * from v3_current')]:
        tmp=folder/(name+'.tmp')
        cur=db.execute(query)
        with tmp.open('w',encoding='utf-8-sig',newline='') as stream:
            out=csv.writer(stream)
            out.writerow([c[0] for c in cur.description])
            out.writerows([safe(x) for x in r] for r in cur)
        os.replace(tmp,folder/(name+'.csv'))
    data=report(db)
    tmp=folder/'summary.tmp'
    tmp.write_text(json.dumps(data,indent=2),encoding='utf-8')
    os.replace(tmp,folder/'summary.json')
    print(json.dumps(dict(metrics=data['metrics'],pool=data['pool'],accepted=data['accepted'])),flush=True)


def check(c,net,cfg):
    start=time.monotonic()
    try:
        result=research.inspect(c,net,dict(cfg,lookup=False))
        proof=next((f[2] for f in result['facts'] if f[0]=='Identity'),'')
        if result.get('verified') and proof:
            return 'verified',proof,result,time.monotonic()-start
        return 'unproven','',result,time.monotonic()-start
    except Exception as exc:
        return 'error','',dict(reason=type(exc).__name__+' '+str(exc)[:350]),time.monotonic()-start


def candidates(db,mode):
    # Snapshot work IDs only. Worker completions cannot invalidate a live SQLite cursor.
    scope='and s.lei is not null' if mode=='pilot' else ''
    return [r[0] for r in db.execute(f"""select q.lei from v3_choice q join company c using(lei)
        left join v3_sample s using(lei)
        left join v3_label l on l.lei=q.lei and l.domain=q.domain
        left join v3_probe p on p.id=(select max(id) from v3_probe where lei=q.lei and domain=q.domain)
        where c.status='active' and c.website='' and c.board='' and c.verified=0
        and q.alternatives=0 and coalesce(l.correct,1)=1 {scope}
        and (p.id is null or (p.mode='pilot' and p.verdict='verified' and ?='verify')
        or (p.verdict='error' and datetime(p.stamp)<datetime('now','-1 day'))
        or datetime(p.stamp)<datetime('now','-30 days'))
        order by q.weight desc,q.lei""",(mode,))]


def probe(db,mode,cfg,net,stop):
    from engine import save
    from warehouse import reconcile
    reconcile(db)
    todo=candidates(db,mode)
    tasks=iter(todo)
    start=time.monotonic()
    finished=verified=promoted=0
    futures={}
    with db:
        put(db,'v3_last',json.dumps(dict(mode=mode,total=len(todo),checked=0,
            verified=0,promoted=0,seconds=0,verified_per_hour=0)))
    print(mode,'eligible',len(todo),flush=True)
    with ThreadPoolExecutor(max_workers=cfg['workers']) as pool:
        while True:
            while not stop.is_set() and len(futures)<cfg['workers']:
                key=next(tasks,None)
                if key is None:
                    break
                c=dict(db.execute('select * from company where lei=?',(key,)).fetchone())
                lead=db.execute('select * from v3_choice where lei=?',(key,)).fetchone()
                c.update(website=lead['website'],site_basis='V3 / '+lead['source'])
                futures[pool.submit(check,c,net,cfg)]=(c,lead)
            if not futures:
                break
            done,_=wait(futures,return_when=FIRST_COMPLETED)
            with db:
                if hasattr(net,'flush'):
                    net.flush(db)
                for f in done:
                    c,lead=futures.pop(f)
                    key=c['lei']
                    verdict,proof,res,elapsed=f.result()
                    ok=verdict=='verified'
                    publish=ok and mode=='verify'
                    if publish:
                        task=db.execute('select run,tries from task where lei=?',(key,)).fetchone()
                        c.update(run=task[0] if task else None,attempt=task[1]+1 if task else 1)
                        db.execute("""insert or ignore into evidence
                          select lei,source,proof,website,'',basis,? from v3_current
                          where lei=? and domain=?""",(now(),key,lead['domain']))
                        save(db,c,res,cfg)
                    db.execute('insert into v3_probe values(NULL,?,?,?,?,?,?,?,?,?)',
                        (key,lead['domain'],now(),mode,verdict,res.get('reason',''),proof,elapsed,int(publish)))
                    finished+=1
                    verified+=int(ok)
                    promoted+=int(publish)
                secs=max(time.monotonic()-start,.001)
                put(db,'v3_last',json.dumps(dict(mode=mode,total=len(todo),checked=finished,
                    verified=verified,promoted=promoted,seconds=round(secs,2),
                    verified_per_hour=round(3600*verified/secs,1))))
            if finished%100==0:
                print(mode,finished,'verified',verified,flush=True)
    with db:
        if not db.execute('select 1 from task limit 1').fetchone():
            if promoted:
                db.execute('update runs set finished=? where finished is null',(now(),))
        log(db,mode,'paused' if stop.is_set() else 'finished',
            f'{finished} checked, {verified} verified, {promoted} promoted')
    return True


def census(db):
    result=dict(db.execute("select result,count(*) from company group by result"))
    remaining=dict(db.execute("select phase,count(*) from task group by phase"))
    counts={tbl:db.execute('select count(*) from '+tbl).fetchone()[0]
            for tbl in ('runs','attempt','fact','evidence','archive')}
    return dict(outcomes=result,remaining=remaining,counts=counts)


def execute(db,kind,cfg,net,stop,folder):
    before=census(db) if kind!='verify' else None
    freeze(db)
    issues=[]
    csv.field_size_limit(2_000_000)
    if kind in ('benchmark','acquire','graph','v3','v3-full'):
        issues=refresh(db,kind,cfg,net,stop,folder)
        if kind in ('v3','v3-full') and not stop.is_set():
            probe(db,'pilot',cfg,net,stop)
    elif kind=='score':
        labels(db,ROOT/'warehouse'/'reviews.csv')
    elif kind=='targeted':
        issues=targeted(db,cfg,net,stop)
    else:
        probe(db,kind,cfg,net,stop)
    if before is not None:
        after=census(db)
        with db:
            put(db,'v3_preservation',json.dumps(dict(mode=kind,stamp=now(),before=before,
                                                     after=after,unchanged=after==before)))
        if after!=before:
            raise RuntimeError('Unexpected production counts change. Inspect state before continuing.')
    export(db,folder.parent/'output'/'benchmark')
    if issues:
        print('Incomplete sources:',', '.join(issues),flush=True)
    print('Benchmark report:',folder.parent/'output'/'benchmark'/'summary.json',flush=True)
    return not issues and not stop.is_set()


def targeted(db,cfg,net,stop):
    """Explicit, limited name search. Persist misses without consuming production tasks."""
    import enrich
    import warehouse
    warehouse.reconcile(db)
    if not cfg['lookup']:
        raise ValueError('Individual lookup disabled in settings')
    limit=cfg.get('target_limit',25)
    rows=list(db.execute("""select c.* from v3_sample s join company c using(lei)
        left join v3_choice q using(lei) left join v3_lookup t using(lei)
        where c.website='' and c.board='' and q.lei is null and t.lei is null
        order by s.ordinal limit ?""",(limit,)))
    issues=[]
    for c in rows:
        if stop.is_set():
            break
        try:
            found=enrich.discover(net,dict(c))
        except Exception as exc:
            with db:
                log(db,'targeted stopped','wikidata',exc)
            issues.append('wikidata')
            break
        with db:
            db.execute('insert into v3_lookup values(?,?,?)',(c['lei'],now(),len(found)))
            if found:
                # Single growing batch, independent of the bulk source's replacement cycle.
                b=db.execute("select id from v3_batch where source='wikidata-name'").fetchone()
                bid=b[0] if b else db.execute("""insert into v3_batch values
                    (NULL,'wikidata-name',?,'',0,0,0,'')""",(now(),)).lastrowid
                for site,url,exact in found:
                    db.execute('insert or ignore into v3_lead values(?,?,?,?,?,?,?)',
                        (bid,c['lei'],research.host(site),site,url,'LEI' if exact else 'name only',4 if exact else 2))
            db.execute("""update v3_batch set stamp=?,rows_seen=(select count(*) from v3_lookup),
                    linked=(select count(*) from v3_lookup where hits>0) where source='wikidata-name'""",(now(),))
    with db:
        if hasattr(net,'flush'):
            net.flush(db)
        log(db,'targeted','total',db.execute('select count(*) from v3_lookup').fetchone()[0])
    warehouse.reconcile(db)
    return issues
