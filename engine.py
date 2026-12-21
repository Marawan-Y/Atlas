"""One coordinator owns all writes. Worker leases survive a process crash."""
import json
import os
import threading
import time
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from registry import ROOT,DATA,bootstrap,seeds,now,get,put,log,connect,norm
from taxonomy import classify
from enrich import run_sources
from resilience import migrate,category
from research import Cached,inspect,DiscoveryDown,host

def settings():
    cfg=json.loads((ROOT/'settings.json').read_text(encoding='utf-8-sig'))
    for k,num in dict(workers=32,pages=10,attempts=8,retry_seconds=3600,cache_mb=8192,
                      cache_hours=720,refresh_days=365,bulk_refresh_days=365).items():
        if type(cfg[k])!=int or not (0 if k.startswith('cache') else 1)<=cfg[k]<=num:raise ValueError(k)
    if not isinstance(cfg['lookup'],bool) or not set(cfg['sources'])<={'wikidata','cordis'}:raise ValueError('sources/lookup')
    if type(cfg.get('target_limit',25))!=int or not 1<=cfg.get('target_limit',25)<=25:
        raise ValueError('target_limit')
    return cfg

@contextmanager
def lock(folder):
    folder.mkdir(exist_ok=True,parents=True)
    with (folder/'run.lock').open('a+b') as f:
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:raise RuntimeError('Another writer is active') from e
        yield

def prepare(db):
    bootstrap(db)
    with db:db.execute("insert or ignore into meta values('atlas_v2','fresh')")
    with db:db.execute("insert or ignore into meta values('atlas_v3','fresh')")
    if not get(db,'seeded'):
        seeds(db)
        with db:put(db,'seeded',now())

def enqueue(db,kind,issues=()):
    """Resume existing run first. A refresh never overwrites an unfinished run."""
    with db:
        prior=db.execute("select id from runs where finished is null").fetchone()
        if prior:
            db.execute("update task set phase='queued',tries=max(tries-1,0) where phase='running'")
            db.execute("update task set priority=3 where priority<3 and lei in (select lei from company where website!='')")
            return prior[0]
        if kind not in ('initial','due','retry','all','gaps'):raise ValueError('bad run')
        rid=db.execute('insert into runs(kind,started,issues) values(?,?,?)',(kind,now(),json.dumps(issues))).lastrowid
        clause={'gaps':'''result!='pending' and (verified=0 or readable=0 or industry='' or parent='' or scope='Unknown'
              or (select count(distinct kind) from fact f where f.lei=company.lei and
              f.kind in ('Product','Project','Role','Technology','Team'))<5)''','initial':"result='pending'",'due':"due<=unixepoch()",'all':'1',
                'retry':"result in ('review','unresolved','failed','partial')"}[kind]
        clause=clause.replace('unixepoch()',str(int(time.time())))
        db.execute(f"""insert into task(lei,run,phase,priority)
            select lei,?,'queued',case when website!='' then 3 when board!='' then 2 when industry!='' then 1 else 0 end
            from company where status='active' and {clause}""",(rid,))
        db.execute('update runs set total=(select count(*) from task) where id=?',(rid,))
        return rid

def claim(db,n,sites=False):
    restriction='and priority>=2' if sites else ''
    order='priority desc,ready,lei' if sites else 'ready,priority desc,lei'
    index='indexed by lane' if sites else 'indexed by dispatch'
    with db:
        rows=[dict(x) for x in db.execute(f"""select c.*,t.priority,t.run,t.tries+1 as attempt from
            (select * from task {index} where phase='queued' {restriction} and ready<=? order by {order} limit ?) t
            join company c on c.lei=t.lei""",(int(time.time()),n))]
        for c in rows:
            domains={host(r[0]) for r in db.execute("select website from evidence where lei=? and website!=''",(c['lei'],))}
            c['conflict']=len(domains)>1
        db.executemany("update task set phase='running',tries=tries+1 where lei=?",[(c['lei'],) for c in rows])
    return rows

def save(db,c,res,cfg):
    stamp=now()
    key=c['lei']
    reason=res.get('reason','')[:500]
    status=res['result']
    db.execute('insert into attempt values(?,?,?,?,?,?)',(c['run'],key,c['attempt'],status,reason,stamp))
    if status=='retry':
        db.execute("update task set phase='queued',ready=? where lei=?",
                   (max(res.get('until',0),int(time.time())+cfg['retry_seconds']*2**(c['attempt']-1)),key))
        return
    if status=='paused':
        db.execute("update task set phase='queued',priority=0,tries=tries-1 where lei=?",(key,))
        return
    if c['checked'] and c['detail']!='{}':
        db.execute('insert into archive values(?,?,?)',(key,c['checked'],c['detail']))
    facts=res.get('facts',[])
    db.executemany("""insert into fact values(?,?,?,?,?,?,?,?)
        on conflict(lei,kind,value,url,basis) do update set last_seen=excluded.last_seen,confidence=excluded.confidence""",
        [(key,*r,stamp,stamp) for r in facts])
    delay=cfg['refresh_days'] if status=='complete' else 7 if status=='failed' else 30
    db.execute("update company set checked=?,due=?,result=?,reason=? where lei=?",
               (stamp,int(time.time())+delay*86400,status,reason,key))
    if status=='failed':
        db.execute("update company set readable=0,verified=0 where lei=?",(key,))
    else:
        sector=classify(res['industry']) if res['industry'] else c['sector']
        search=norm(c['name']+' '+res['industry']+' '+' '.join(f[1] for f in facts))[:16000]
        detail={k:res[k] for k in ('website','board','verified','readable','industry','scope','provider')}
        db.execute("""update company set website=:website,board=:board,site_basis=:site_basis,board_basis=:board_basis,
            verified=:verified,readable=:readable,provider=:provider,industry=:industry,scope=:scope,
            sector=:sector,search=:search,detail=:detail where lei=:lei""",
            dict(res,lei=key,sector=sector,search=search,detail=json.dumps(detail) if any(detail.values()) and (res['website'] or facts or res['board']) else '{}'))
    if res.get('parent'):
        db.execute('update company set parent=?,parent_country=coalesce(?,parent_country) where lei=?',
                   (res['parent'],res.get('parent_country'),key))
    db.execute('delete from task where lei=?',(key,))

def process(db,rid,cfg,net,stop,worker=inspect):
    failures=0
    futures={}
    pause=''
    until=0
    if hasattr(net,'health'):
        wd=net.health.get('www.wikidata.org')
        if wd and cfg.get('lookup'):
            until=wd[3]
    cycles=0
    mark=time.monotonic()
    with ThreadPoolExecutor(max_workers=cfg['workers']) as pool:
        while True:
            if time.monotonic()-mark>=60:
                count=db.execute('select count(*) from task').fetchone()[0]
                print(now(), 'remaining', count, 'in flight', len(futures),flush=True)
                mark=time.monotonic()
            if not stop.is_set():
                blocked=bool(pause or until>time.time())
                # Keep independent site work eligible even when discovery is suspended.
                available=cfg['workers']-len(futures)
                # Discovery shares one host, so leave capacity for site retries.
                busy=sum(not c['website'] and c['priority']<2 for c in futures.values())
                limit=min(2,max(1,cfg['workers']//2))
                guarded=cfg.get('sites_only',False)
                sites_only=guarded or blocked or (cfg['lookup'] and busy>=limit)
                batch=claim(db,available,True) if available and (guarded or cfg['lookup']) else []
                if not sites_only and len(batch)<available:
                    room=available-len(batch)
                    batch+=claim(db,min(room,limit-busy) if cfg['lookup'] else room)
                for c in batch:
                    futures[pool.submit(worker,c,net,cfg)]=c
            if not futures:
                if stop.is_set():break
                if cfg.get('sites_only') and db.execute('select 1 from task limit 1').fetchone():
                    if not db.execute("select 1 from task where priority>=2 limit 1").fetchone():
                        pause='Waiting for new domain evidence. Run benchmark / acquire, then pilot or verify.'
                        break
                    stop.wait(1)
                    continue
                if (pause or until>time.time()) and db.execute('select 1 from task limit 1').fetchone():
                    if db.execute("select 1 from task where priority>=2 limit 1").fetchone():
                        stop.wait(1)
                        continue
                    if pause:break
                    stop.wait(min(5,max(0,until-time.time())))
                    continue
                row=db.execute('select min(ready),count(*) from task').fetchone()
                if not row[1]:
                    with db:
                        db.execute('update runs set finished=? where id=?',(now(),rid))
                        log(db,'complete',rid,'No tasks remaining')
                    return True
                if row[0]<=time.time():
                    if not db.execute("select 1 from task where phase='queued' limit 1").fetchone():
                        raise RuntimeError('Orphan lease. Restart to recover.')
                stop.wait(min(3,max(.1,row[0]-time.time())))
                continue
            done,_=wait(futures,return_when=FIRST_COMPLETED)
            with db:
                if hasattr(net,'flush'):net.flush(db)
                for f in done:
                    c=futures.pop(f)
                    try:
                        result=f.result()
                        if not c['website'] and not c['board']:failures=cycles=0
                    except Exception as e:
                        reason=(type(e).__name__+' '+str(e))[:400]
                        discovery=isinstance(e,DiscoveryDown)
                        denied=any(p in reason for p in ('403','Disallowed','access denied')) or (discovery and category(reason) in ('rate limit','cooldown'))
                        if discovery:failures+=1
                        if discovery and (failures>=3 or denied):
                            if '403' in reason or cycles>=3 or not cfg['retry_seconds']:
                                pause='Discovery suspended. '+reason
                            elif until<=time.time():
                                cycles+=1
                                until=max(time.time()+cfg['retry_seconds']*2**cycles,
                                          getattr(e.__cause__,'until',0))
                                log(db,'cooldown','discovery',f'{reason} until {int(until)}')
                            result=dict(result='paused',reason=reason)
                        else:
                            retry=c['attempt']<cfg['attempts'] and not denied
                            result=dict(result='retry' if retry else 'failed',reason=category(reason)+' | '+reason,
                                        until=getattr(e,'until',0))
                    if result.get('retryable') and c['attempt']<cfg['attempts']:
                        result['result']='retry'
                    save(db,c,result,cfg)
    with db:log(db,'paused',rid,pause or 'Operator pause')
    return False

def run(kind,stop=None,folder=DATA):
    cfg=settings()
    stop=stop or threading.Event()
    with lock(folder):
        migrate(folder/'atlas.db','v3')
        db=connect(folder/'atlas.db',True)
        net=None
        try:
            prepare(db)
            if kind=='init':return True
            import benchmark
            if kind in ('benchmark','score'):
                return benchmark.execute(db,kind,cfg,None,stop,folder)
            if kind=='offline':
                return not run_sources(db,None,cfg)
            net=Cached(cfg,folder/'cache.db')
            net.health={r[0]:list(r)[1:] for r in db.execute('select * from health')}
            if kind in benchmark.MODES:
                return benchmark.execute(db,kind,cfg,net,stop,folder)
            # Do not let a resume drain the unknown population into name lookups.
            cfg=dict(cfg,sites_only=True,lookup=False)
            existing=db.execute('select id from runs where finished is null').fetchone()
            issues=run_sources(db,None if existing else net,cfg)
            with db:
                net.flush(db)
            rid=enqueue(db,kind,issues)
            with db:
                db.execute("update task set priority=1 where priority=2 and lei in (select lei from company where board_basis='brand lead' and (board like '%ashbyhq.com/%' or board like '%greenhouse.io/%' or board like '%personio.de/%'))")
            print('Run',rid,'remaining',db.execute('select count(*) from task').fetchone()[0],flush=True)
            return process(db,rid,cfg,net,stop) and not issues
        finally:
            if net:net.disk.close()
            db.close()
