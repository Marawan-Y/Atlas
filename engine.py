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
from research import Cached,inspect,DiscoveryDown,host

def settings():
    cfg=json.loads((ROOT/'settings.json').read_text(encoding='utf-8-sig'))
    for k,num in dict(workers=32,pages=10,attempts=8,retry_seconds=3600,cache_mb=8192,
                      cache_hours=720,refresh_days=365,bulk_refresh_days=365).items():
        if type(cfg[k])!=int or not (0 if k.startswith('cache') else 1)<=cfg[k]<=num:raise ValueError(k)
    if not isinstance(cfg['lookup'],bool) or not set(cfg['sources'])<={'wikidata','cordis'}:raise ValueError('sources/lookup')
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
    if not get(db,'seeded'):
        seeds(db)
        with db:put(db,'seeded',now())

def enqueue(db,kind,issues=()):
    """Resume existing run first. A refresh never overwrites an unfinished run."""
    with db:
        prior=db.execute("select id from runs where finished is null").fetchone()
        if prior:
            db.execute("update task set phase='queued',tries=max(tries-1,0) where phase='running'")
            return prior[0]
        if kind not in ('initial','due','retry','all'):raise ValueError('bad run')
        rid=db.execute('insert into runs(kind,started,issues) values(?,?,?)',(kind,now(),json.dumps(issues))).lastrowid
        clause={'initial':"result='pending'",'due':"due<=unixepoch()",'all':'1',
                'retry':"result in ('review','unresolved','failed','partial')"}[kind]
        clause=clause.replace('unixepoch()',str(int(time.time())))
        db.execute(f"""insert into task(lei,run,phase,priority)
            select lei,?,'queued',case when website!='' then 3 when board!='' then 2 when industry!='' then 1 else 0 end
            from company where status='active' and {clause}""",(rid,))
        db.execute('update runs set total=(select count(*) from task) where id=?',(rid,))
        return rid

def claim(db,n):
    with db:
        rows=[dict(x) for x in db.execute("""select c.*,t.run,t.tries+1 as attempt from
            (select * from task where phase='queued' and ready<=? order by ready,priority desc,lei limit ?) t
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
                   (int(time.time())+cfg['retry_seconds']*2**(c['attempt']-1),key))
        return
    if status=='paused':
        db.execute("update task set phase='queued',tries=tries-1 where lei=?",(key,))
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
    db.execute('delete from task where lei=?',(key,))

def process(db,rid,cfg,net,stop,worker=inspect):
    failures=0
    futures={}
    pause=''
    mark=time.monotonic()
    with ThreadPoolExecutor(max_workers=cfg['workers']) as pool:
        while True:
            if time.monotonic()-mark>=60:
                count=db.execute('select count(*) from task').fetchone()[0]
                print(now(), 'remaining', count, 'in flight', len(futures),flush=True)
                mark=time.monotonic()
            if not stop.is_set() and not pause:
                for c in claim(db,cfg['workers']-len(futures)):
                    futures[pool.submit(worker,c,net,cfg)]=c
            if not futures:
                if stop.is_set() or pause:break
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
                for f in done:
                    c=futures.pop(f)
                    try:
                        result=f.result()
                        if not c['website'] and not c['board']:failures=0
                    except Exception as e:
                        reason=(type(e).__name__+' '+str(e))[:400]
                        discovery=isinstance(e,DiscoveryDown)
                        denied=any(p in reason for p in ('403','429','Disallowed','cooldown','access denied'))
                        if discovery:failures+=1
                        if discovery and (failures>=3 or denied):
                            pause='Discovery unavailable. Resume later. '+reason
                            result=dict(result='paused',reason=reason)
                        else:
                            retry=c['attempt']<cfg['attempts'] and not denied
                            result=dict(result='retry' if retry else 'failed',reason=reason)
                    if result.get('retryable') and c['attempt']<cfg['attempts']:
                        result['result']='retry'
                    save(db,c,result,cfg)
    with db:log(db,'paused',rid,pause or 'Operator pause')
    return False

def run(kind,stop=None,folder=DATA):
    cfg=settings()
    stop=stop or threading.Event()
    with lock(folder):
        db=connect(folder/'atlas.db',True)
        net=None
        try:
            prepare(db)
            if kind=='init':return True
            if kind=='offline':
                return not run_sources(db,None,cfg)
            net=Cached(cfg,folder/'cache.db')
            existing=db.execute('select id from runs where finished is null').fetchone()
            issues=[] if existing else run_sources(db,net,cfg)
            rid=enqueue(db,kind,issues)
            print('Run',rid,'remaining',db.execute('select count(*) from task').fetchone()[0],flush=True)
            return process(db,rid,cfg,net,stop) and not issues
        finally:
            if net:net.disk.close()
            db.close()
