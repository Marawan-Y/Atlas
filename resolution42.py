"""WO-003. Resolve a fixed pilot without opening the production database for writing."""
import hashlib
import json
import sqlite3
import threading
import time
from collections import Counter, defaultdict
from contextlib import closing
from urllib.parse import urlsplit

import discovery
import v4
from network import clean
from registry import ROOT, now

# Pin the operator's reviewed inputs, including outbound destinations, across restarts.
LIVE = 'df6d6606beb727f712899254a5db159db9cda96c94a1c01d81527a514737cbb6'
GRAPH = '34e0d9994dadb96075dafe56e2a0efeeff9c5a2446ea9d3b3f9596d8b5dd9ad8'
BATCHES = ('P0', 'P1', 'P2', 'P3', 'Aliases', 'Redirects', 'Recheck')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def read_rows(path, expected):
    with path.open(encoding='utf-8-sig') as f:
        rows = [json.loads(line) for line in f]
    if digest(rows) != expected:
        raise ValueError(f'{path.name} differs from the accepted December pilot. Restore the original export.')
    return rows


def host(url):
    return (urlsplit(clean(url)).hostname or '').removeprefix('www.')


def load(root=ROOT):
    output = root/'output'
    db = root/'state'/'atlas.db'
    rows = v4.frozen(output/'benchmark', db)
    live = read_rows(output/'v4-live/live.jsonl', LIVE)
    graph = read_rows(output/'v41-graph/ranked.jsonl', GRAPH)
    for row, item in zip(rows, graph, strict=True):
        if (row['lei'],row['decision']) != (item['lei'],item['baseline']):
            raise ValueError('Sample mismatch')
    for row, item in zip((r for r in rows if r['decision']=='candidate'), live, strict=True):
        if (row['lei'],row['domain'],row['verdict']) != (item['lei'],item['domain'],item['v3']['verdict']):
            raise ValueError('Live pair mismatch')
    discovery.supplement(rows, root)
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True)) as conn:
        veto = set(conn.execute('select lei,domain from v3_label where correct=0'))
        for row in rows:
            address = conn.execute('select postcode,city from company where lei=?',(row['lei'],)).fetchone()
            if address != (row['postcode'],row['city']):
                raise ValueError('Registry locality mismatch')
    veto.update((r['lei'],r['domain']) for r in rows if r['correct']=='0')
    reviews = root/'warehouse/reviews.csv'
    if reviews.exists():
        for r in v4.read_csv(reviews):
            if r['correct'].strip()=='0':
                veto.add((r['lei'].strip(),r['domain'].strip().lower().removeprefix('www.')))
    return Plan(rows, live, graph, veto)


class Plan:
    def __init__(self, rows, live, graph, veto):
        self.rows = {r['lei']:r for r in rows}
        self.live = {r['lei']:r for r in live}
        self.graph = {r['lei']:r for r in graph}
        self.veto = set(veto)
        self.jobs = {k:[] for k in BATCHES}
        self.results = {}
        self.sources = {}
        self.redirects = defaultdict(list)
        self.seen = set()
        for item in graph:
            lei = item['lei']
            options = item['ranked']
            for o in options:
                if o['blocked'] or o['veto']:
                    self.veto.add((lei,o['domain']))
            if item['baseline'] != 'missing':
                continue
            eligible = [o for o in options if o['score']>0 and (lei,o['domain']) not in self.veto]
            if not eligible:
                continue
            # A company's highest signal sets the cohort. Check weaker aliases only as a separate final batch.
            best = max(o['score'] for o in eligible)
            group = (0 if best >= 30 else 2) + int(len(options)>1)
            for o in eligible:
                if o['score']==best:
                    self.add(BATCHES[group], lei, o['domain'], 'stem' if group<2 else 'acronym')
                else:
                    self.add('Aliases', lei, o['domain'], 'acronym')
        for r in live:
            result = r['v4']
            if result['verdict']=='verified':
                self.add('Recheck',r['lei'],r['domain'],'V4')
            if result.get('category') in ('robots_redirect','redirect'):
                self.observe(r['lei'], r['domain'], [t.get('location','') for t in result['trace']])
        self.key = digest([LIVE,GRAPH,sorted(self.veto),self.jobs,'wo003-1'])

    def add(self, batch, lei, domain, source):
        pair = (lei,domain)
        if pair not in self.seen and pair not in self.veto:
            self.jobs[batch].append(pair)
            self.seen.add(pair)
            self.sources[pair] = source

    def observe(self, lei, origin, urls, follow=True):
        for url in urls:
            target = host(url)
            if not target or target == origin:
                continue
            self.redirects[lei].append(dict(origin=origin,url=clean(url),domain=target))
            if follow:
                self.add('Redirects',lei,target,'redirect')

    def accept(self, batch, pair, result):
        self.results[pair] = result
        self.observe(*pair, result.get('redirects',[]), follow=batch!='Redirects')

    def resolve(self, lei):
        old = self.live.get(lei,{})
        graph = self.graph[lei]
        options = {o['domain']:dict(o) for o in graph['ranked']}
        for link in self.redirects[lei]:
            options.setdefault(link['domain'],dict(domain=link['domain'], score=0, evidence=[]))
        for domain, o in options.items():
            pair = (lei,domain)
            previous = old.get('v4') if old.get('domain')==domain else None
            check = self.results.get(pair)
            o.update(previous=previous, current=check, source=self.sources.get(pair))
            if pair in self.veto:
                confidence = 'veto'
            elif check and check['verdict']=='conflict':
                confidence = 'conflict'
            elif check and check['verdict']=='verified':
                confidence = 'verified'
            elif previous and previous['verdict']=='verified':
                confidence = 'retained'
            elif check:
                confidence = check['verdict']
            else:
                confidence = 'lead'
            o['confidence'] = confidence
        order = ['verified','retained','lead','unproven','error','conflict','veto']
        ranked = sorted(options.values(),key=lambda o:(order.index(o['confidence']),-o['score'],o['domain']))
        proven = [o for o in ranked if o['confidence'] in ('retained','verified')]
        state = ranked[0]['confidence'] if ranked else 'missing'
        if len(proven)>1 or (not proven and (graph['status']=='conflict' or
                any(o['confidence']=='conflict' for o in ranked))):
            state = 'conflict'
        return dict(lei=lei,name=self.rows[lei]['name'],status=state,
                    selected=proven[0]['domain'] if len(proven)==1 else None,
                    prior_status=graph['status'],redirects=self.redirects[lei],ranked=ranked)


class Runner:
    """Single worker. Commit a complete domain result before exposing it to readers."""
    def __init__(self, plan, folder, verifier):
        self.plan, self.folder, self.verifier = plan, folder, verifier
        folder.mkdir(parents=True,exist_ok=True)
        self.path = folder/'progress.sqlite'
        self.guard = threading.RLock()
        self.stop = threading.Event()
        self.active = self.current = ''
        self.note = 'Ready'
        self.thread = None
        self.elapsed = defaultdict(float)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('create table if not exists config (id integer primary key, fingerprint text)')
            db.execute('insert or ignore into config values (1,?)',(plan.key,))
            if db.execute('select fingerprint from config where id=1').fetchone()[0]!=plan.key:
                raise ValueError('Inputs or vetoes changed. Archive output/v42 before starting a fresh run.')
            db.execute('create table if not exists checks (batch,lei,domain,result,primary key(lei,domain))')
            for batch,lei,domain,payload in db.execute('select * from checks order by rowid'):
                pair = (lei,domain)
                if pair not in plan.jobs[batch]:
                    raise ValueError('Unexpected saved pair')
                self.record(batch,pair,json.loads(payload))

    def record(self,batch,pair,result):
        self.plan.accept(batch,pair,result)
        self.elapsed[batch] += result['seconds']

    def start(self,batch):
        with self.guard:
            if self.active or batch not in BATCHES:
                raise ValueError('Busy or unknown batch')
            if batch in BATCHES[:5] and any(p not in self.plan.results for b in BATCHES[:BATCHES.index(batch)]
                                              for p in self.plan.jobs[b]):
                raise ValueError('Complete earlier priority batches first')
            pending = [p for p in self.plan.jobs[batch] if p not in self.plan.results]
            if not pending:
                raise ValueError('No pending checks')
            self.active, self.note = batch, 'Running'
            self.stop.clear()
            self.thread = threading.Thread(target=self.worker,args=(batch,pending))
            self.thread.start()

    def worker(self,batch,pending):
        try:
            with closing(sqlite3.connect(self.path)) as db:
                for pair in pending:
                    if self.stop.is_set():
                        break
                    lei, domain = pair
                    self.current = domain
                    start = time.monotonic()
                    result = self.verifier.verify(self.plan.rows[lei],domain)
                    result.update(seconds=time.monotonic()-start,stamp=now())
                    with db:
                        db.execute('insert into checks values(?,?,?,?)',(batch,lei,domain,json.dumps(result)))
                    with self.guard:
                        self.record(batch,pair,result)
            self.note = 'Paused' if self.stop.is_set() else 'Batch complete'
        except Exception as exc:
            self.note = 'Stopped. Resume retries the unfinished pair. '+str(exc)[:180]
        finally:
            with self.guard:
                self.active = self.current = ''

    def status(self,full=False):
        with self.guard:
            plan = self.plan
            batches = {}
            for name,jobs in plan.jobs.items():
                done = sum(pair in plan.results for pair in jobs)
                batches[name] = dict(companies=len({p[0] for p in jobs}), total=len(jobs), done=done,
                    eta=round(self.elapsed[name]*(len(jobs)-done)/done) if done else None)
            entities = [plan.resolve(lei) for lei in plan.rows]
            states = Counter(e['status'] for e in entities)
            sources = defaultdict(Counter)
            for pair,result in plan.results.items():
                sources[plan.sources[pair]][result['verdict']] += 1
            failed = {lei for (lei,_),x in plan.results.items() if x['verdict']=='error'}
            summary = dict(active=self.active,current=self.current,note=self.note,batches=batches,
                confidence=states, sources=sources, failed_companies=len(failed),
                verified=states['verified']+states['retained'], checked=len(plan.results),
                sample=len(entities),promoted=0,digest=v4.DIGEST, fingerprint=plan.key,
                baseline=dict(v3=32,v4=60,v41_options=579,v41_single=148),
                verdicts=Counter(x['verdict'] for x in plan.results.values()))
            if full:
                summary.update(entities=entities, live=list(plan.live.values()), exported=now())
            return summary
