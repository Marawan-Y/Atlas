"""WO-003. Resolve a fixed pilot without opening the production database for writing."""
import hashlib
import json
import os
import sqlite3
import threading
import time
from collections import Counter, defaultdict
from contextlib import closing
from urllib.parse import urlsplit

from quality42 import priority, recovery
from controls423 import MAX_RUN, REVIEW_ACTIONS, ReviewLog, candidate, ranked, select_pending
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
        self.decisions = {}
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

        # Do not reorder the frozen job list or change the resume key.
        uses = Counter(domain for _, domain in self.seen)
        self.quality = {pair:priority(self.rows[pair[0]],pair[1],uses[pair[1]]>1)
                        for pair,source in self.sources.items() if source=='acronym'}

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
            link = dict(origin=origin,url=clean(url),domain=target)
            if link not in self.redirects[lei]:
                self.redirects[lei].append(link)
            if follow:
                self.add('Redirects',lei,target,'redirect')

    def accept(self, batch, pair, result):
        self.results[pair] = result
        # A failed request cannot undo a prior positive match or a legal conflict.
        if result['verdict'] in ('verified','conflict','review'):
            self.decisions[pair] = result['verdict']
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
            elif self.decisions.get(pair)=='conflict':
                confidence = 'conflict'
            elif self.decisions.get(pair)=='review':
                confidence = 'review'
            elif check and check['verdict']=='verified':
                confidence = 'verified'
            elif self.decisions.get(pair)=='verified' or (previous and previous['verdict']=='verified'):
                confidence = 'retained'
            elif check:
                confidence = check['verdict']
            else:
                confidence = 'lead'
            o['confidence'] = confidence
            if pair in self.quality:
                signals = dict(self.quality[pair]['signals'])
                if check:
                    signals.update(check.get('context',{}))
                    if check.get('category') in ('parked','unrelated'):
                        signals[check['category']] = -15
                o['priority'] = dict(points=sum(signals.values()), signals=signals)
        order = ['verified','retained','review','lead','unproven','error','conflict','veto']
        ranked = sorted(options.values(),key=lambda o:(order.index(o['confidence']),-o['score'],
            -o.get('priority',{}).get('points',0),o['domain']))
        proven = [o for o in ranked if o['confidence'] in ('retained','verified')]
        state = ranked[0]['confidence'] if ranked else 'missing'
        issue = ''
        if len(proven)>1:
            state,issue = 'conflict','multiple proven domains'
        elif not proven:
            if any(o['confidence']=='conflict' for o in ranked):
                state,issue = 'conflict','legal conflict'
            elif state=='review':
                issue = ('court review' if any((o['current'] or {}).get('category')=='ambiguous_court'
                                               for o in ranked) else 'address review')
            elif graph['status']=='conflict':
                # Keep the legacy status for consumers. Report its actual cause separately.
                state,issue = 'conflict','discovery ambiguity'
        return dict(lei=lei,name=self.rows[lei]['name'],status=state,issue=issue,
                    proven_domains=[o['domain'] for o in proven],
                    selected=proven[0]['domain'] if len(proven)==1 else None,
                    prior_status=graph['status'],redirects=self.redirects[lei],ranked=ranked)


def failure(result):
    """Interpret old reports without rewriting the originating evidence."""
    if result['verdict'] != 'error':
        return '', ''
    category = result.get('category', 'other')
    trace = result.get('trace') or [{}]
    if category == 'other':
        category = v4.classify(result.get('reason',''))
    if category == 'robots_redirect':
        if result.get('redirects'):
            category = 'robots_external_redirect'
        elif 'outside' in result.get('reason',''):
            category = 'robots_invalid_redirect'
    stage = 'robots' if category.startswith('robots_') else trace[-1].get('stage', 'unknown')
    return category, stage


def backup_checkpoint(db, folder, version='421'):
    target = folder/f'before-{version}.sqlite'
    if target.exists():
        return
    temp = folder/f'before-{version}.tmp'
    temp.unlink(missing_ok=True)
    with closing(sqlite3.connect(temp)) as copy:
        db.backup(copy)
        if copy.execute('pragma integrity_check').fetchall() != [('ok',)]:
            raise ValueError('Checkpoint backup failed integrity check')
    os.replace(temp, target)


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
        self.batch_of = {}
        self.history = defaultdict(list)
        self.tokens = {}
        self.retrying = False
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('create table if not exists config (id integer primary key, fingerprint text)')
            db.execute('insert or ignore into config values (1,?)',(plan.key,))
            if db.execute('select fingerprint from config where id=1').fetchone()[0]!=plan.key:
                raise ValueError('Inputs or vetoes changed. Archive output/v42 before starting a fresh run.')
            db.execute('create table if not exists checks (batch,lei,domain,result,primary key(lei,domain))')
            # Keep V4.2 rows intact. Subsequent checks and retries share one ordered log,
            # including checks of destinations discovered by a retry.
            db.commit()
            if db.execute('select 1 from checks limit 1').fetchone():
                backup_checkpoint(db,folder)
            db.execute('create table if not exists attempts421 (batch,lei,domain,result)')
            if (db.execute('select 1 from checks limit 1').fetchone() or
                    db.execute('select 1 from attempts421 limit 1').fetchone()):
                backup_checkpoint(db,folder,'422')
                backup_checkpoint(db,folder,'423')
                backup_checkpoint(db,folder,'424')
            self.reviews = ReviewLog(db,self.path)
            self.run_total = self.run_done = 0
            for table in ('checks','attempts421'):
                for batch,lei,domain,payload in db.execute('select * from '+table+' order by rowid'):
                    pair = (lei,domain)
                    if pair not in plan.jobs[batch]:
                        raise ValueError('Unexpected saved pair')
                    self.record(batch,pair,json.loads(payload))

    def record(self,batch,pair,result):
        prior = self.plan.results.get(pair)
        history = self.history[pair]
        if prior:
            history.append(prior)
            self.elapsed[batch] -= prior['seconds']
        self.plan.accept(batch,pair,result)
        self.batch_of[pair] = batch
        self.tokens[pair] = digest([self.plan.key,pair,len(history),result['stamp']])
        self.elapsed[batch] += result['seconds']

    def eligible(self,pair):
        result = self.plan.results[pair]
        review = self.reviews.current(self.tokens[pair])
        if review and review['action']=='reject match':
            return False
        return (pair not in self.plan.veto and
                failure(result)[0] not in {'robots_denied','forbidden','unauthorized',
                    'rate_limit','cooldown','crawl_delay','non_public_address'})

    def retry(self,token):
        with self.guard:
            if self.active:
                raise ValueError('Another check is active')
            pair = next((p for p,t in self.tokens.items() if token==t),None)
            if not pair or not self.eligible(pair):
                raise ValueError('This selection is stale or ineligible')
            self.launch(self.batch_of[pair],[pair],True)

    def preview(self,batch):
        with self.guard:
            if batch not in BATCHES:
                raise ValueError('Unknown batch')
            locked = batch in BATCHES[:5] and any(
                p not in self.plan.results for b in BATCHES[:BATCHES.index(batch)]
                for p in self.plan.jobs[b])
            items = [candidate(self.plan,batch,p,n,digest)
                     for n,p in enumerate(ranked(self.plan,batch),1) if p not in self.plan.results]
            return dict(batch=batch,locked=locked,items=items,maximum=MAX_RUN)

    def start(self,batch,tokens=None,limit=MAX_RUN):
        with self.guard:
            if self.active:
                raise ValueError('Another check is active')
            view = self.preview(batch)
            if view['locked']:
                raise ValueError('Complete earlier priority batches first')
            items = view['items']
            if tokens is None:
                if batch=='Redirects' or len(items)>MAX_RUN:
                    raise ValueError('Preview and select candidates first')
                tokens = [i['token'] for i in items]
            self.launch(batch,select_pending(items,tokens,limit),False)

    def review_token(self,pair):
        result = self.plan.results[pair]
        if result.get('category') not in REVIEW_ACTIONS or result['verdict']!='review':
            return None
        attempt = self.tokens[pair]
        return digest(['review',attempt,len(self.reviews.entries)])

    def annotate(self,token,action):
        with self.guard:
            if self.active or not token:
                raise ValueError('Busy or missing review token')
            pair = next((p for p in self.tokens if self.review_token(p)==token),None)
            if not pair:
                raise ValueError('Stale or ineligible review')
            if action not in REVIEW_ACTIONS[self.plan.results[pair]['category']]:
                raise ValueError('Action does not apply to this review')
            self.reviews.save(pair,self.tokens[pair],action)
            self.note = 'Review recorded locally. No domain selected by review.'

    def launch(self,batch,pending,retry):
        self.run_total, self.run_done = len(pending), 0
        self.retrying = retry
        self.active, self.note = batch, 'Rechecking one pair' if retry else 'Running'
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
                    result.update(seconds=time.monotonic()-start,stamp=now(),version='4.2.4')
                    with db:
                        db.execute('insert into attempts421 values(?,?,?,?)',(batch,lei,domain,json.dumps(result)))
                    with self.guard:
                        self.record(batch,pair,result)
                        self.run_done += 1
            self.note = 'Paused' if self.stop.is_set() else (
                'Recheck saved' if self.retrying else (
                    'Batch complete' if all(p in self.plan.results for p in self.plan.jobs[batch])
                    else 'Selected checks complete'))
        except Exception as exc:
            self.note = 'Stopped. No automatic retry. '+str(exc)[:180]
        finally:
            with self.guard:
                self.active = self.current = ''
                self.retrying = False

    def status(self,full=False):
        with self.guard:
            plan = self.plan
            batches = {}
            pilot_pairs = ranked(plan,'P3')[:MAX_RUN]
            pilot_counts = Counter(plan.results[p]['verdict'] for p in pilot_pairs if p in plan.results)
            pilot_done = sum(pilot_counts.values())
            for name,jobs in plan.jobs.items():
                done = sum(pair in plan.results for pair in jobs)
                batches[name] = dict(companies=len({p[0] for p in jobs}), total=len(jobs), done=done,
                    eta=round(self.elapsed[name]*(len(jobs)-done)/done) if done else None)
                if name=='P3':
                    # ETA reflects the admitted cohort, not its permanently held remainder.
                    batches[name]['eta'] = (round(self.elapsed[name]*(len(pilot_pairs)-pilot_done)/pilot_done)
                                            if pilot_done else None)
            entities = [plan.resolve(lei) for lei in plan.rows]
            states = Counter(e['status'] for e in entities)
            sources = defaultdict(Counter)
            for pair,result in plan.results.items():
                sources[plan.sources[pair]][result['verdict']] += 1
            failed = {lei for (lei,_),x in plan.results.items() if x['verdict']=='error'}
            issues = {e['lei']:e['issue'] for e in entities if e['issue']}
            priorities = {(e['lei'],o['domain']):o['priority'] for e in entities
                          for o in e['ranked'] if 'priority' in o}
            records = []
            for pair,result in plan.results.items():
                lei,domain = pair
                category,stage = failure(result)
                review = None
                if self.review_token(pair):
                    row = plan.rows[lei]
                    kind = result['category']
                    registry_fields = ('court','reg_no') if kind=='ambiguous_court' else ('street','postcode','city')
                    review = dict(token=self.review_token(pair),proof=result.get('proof'),
                                  basis=result.get('basis'),decision=self.reviews.current(self.tokens[pair]),
                                  category=kind,actions=REVIEW_ACTIONS[kind],
                                  registry=' '.join(row.get(k) or '' for k in registry_fields),
                                  discrepancy_sources=list(dict.fromkeys(e['url'] for e in result.get('evidence',[])
                                        if e.get('url') and e.get('conflicts'))))
                relationship = ''
                if self.batch_of[pair]=='Redirects':
                    relationship = ('independently verified destination' if result['verdict']=='verified'
                                    else 'unconfirmed redirect')
                records.append(dict(relationship=relationship,review=review,name=plan.rows[lei]['name'],lei=lei,domain=domain,
                    batch=self.batch_of[pair],issue=issues.get(lei,''),
                    recovery=(recovery(category) if self.eligible(pair) else 'restricted'),
                    priority=priorities.get(pair),classification=result.get('category',''),
                    verdict=result['verdict'],category=category,
                    stage=stage,detail=result.get('reason') or result.get('basis',''),
                    attempts=1+len(self.history[pair]),version=result.get('version','4.2'),
                    token=self.tokens[pair] if self.eligible(pair) else None))
            checked_leis = {lei for lei,_ in plan.results}
            redirects = self.preview('Redirects')['items']
            summary = dict(run_total=self.run_total,run_done=self.run_done,
                redirect_screen=Counter(i['held'] or 'eligible' for i in redirects),
                pilot_done=pilot_done,
                pilot=dict(total=len(pilot_pairs),done=pilot_done,held=len(plan.jobs['P3'])-len(pilot_pairs),
                           complete=pilot_done==len(pilot_pairs),verdicts=pilot_counts),
                version='4.2.4',records=records,retrying=self.retrying,
                issues=Counter(issues.values()),
                yields={source:dict(verified=counts['verified'],checked=sum(counts.values()),
                        percent=round(100*counts['verified']/sum(counts.values()),2))
                        for source,counts in sources.items()},
                failures=Counter(r['category'] for r in records if r['category']),
                failure_stages=Counter(r['stage'] for r in records if r['stage']),
                checked_companies=len(checked_leis),
                unresolved_checked=sum(e['lei'] in checked_leis and not e['selected'] for e in entities),
                attempts=sum(r['attempts'] for r in records),
                active=self.active,current=self.current,note=self.note,batches=batches,
                confidence=states, sources=sources, failed_companies=len(failed),
                verified=states['verified']+states['retained'], checked=len(plan.results),
                sample=len(entities),promoted=0,digest=v4.DIGEST, fingerprint=plan.key,
                baseline=dict(v3=32,v4=60,v41_options=579,v41_single=148),
                verdicts=Counter(x['verdict'] for x in plan.results.values()))
            if full:
                for entity in entities:
                    for option in entity['ranked']:
                        option['history'] = list(self.history.get((entity['lei'],option['domain']),()))
                summary.update(reviews=list(self.reviews.entries),redirect_preview=redirects,entities=entities, live=list(plan.live.values()), exported=now())
            return summary
