"""Atlas V4.3. Compare local discovery evidence against the closed P3 pilot."""
import argparse
import json
import math
import sqlite3
import tempfile
import time
from collections import Counter, defaultdict
from contextlib import closing
from itertools import combinations
from pathlib import Path

from registry import ROOT
from resolution42 import Runner, digest, load
from sources43 import Index, checksum, observations, table
from v4 import DIGEST

EVIDENCE = 'c2706ca1cb04f44e9af937169c229ca8442ec5ae9bb5c366cedce27f785abb40'
CHECKS = '69e0455214f82ee8358eea1d07efb1f25831104ea52b9391e0cbba90322648e1'
KINDS = ('osm','notice','directory')


def baseline(plan, report):
    entities = report['entities']
    snapshot = [(e['lei'],e['selected'],e['status'],sorted(
        (o['domain'],o['confidence'],o.get('current'),o.get('history')) for o in e['ranked']))
        for e in entities]
    checks = sorted((r['lei'],r['domain'],r['batch'],r['verdict'],r['attempts'])
                    for r in report['records'])
    if (report['version'] not in ('4.2.3','4.2.4') or report['fingerprint']!=plan.key
            or report['digest']!=DIGEST or [e['lei'] for e in entities]!=list(plan.rows)
            or digest(snapshot)!=EVIDENCE or digest(checks)!=CHECKS
            or report['promoted'] or report['active'] or report['pilot_done']!=50):
        raise ValueError('Expected the frozen post-P3 checkpoint. Preserve changed evidence separately.')
    if any(e['name']!=plan.rows[e['lei']]['name'] for e in entities):
        raise ValueError('Company name mismatch')
    return {e['lei']:e for e in entities}


def read_checkpoint(plan, path):
    # Runner may upgrade a checkpoint. Only ever give it a disposable SQLite copy.
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as src, \
                closing(sqlite3.connect(folder/'progress.sqlite')) as dest:
            src.backup(dest)
        return Runner(plan,folder,None).status(full=True)


def import_source(index, kind, path, *, operators=False):
    start = time.monotonic()
    evidence, skipped, seen = [], Counter(), set()
    count = 0
    before = path.stat()
    for count,item in enumerate(observations(kind,path,operators=operators),1):
        links,reason = index.link(kind,item)
        if reason:
            skipped[reason]+=1
        for link in links:
            key = digest(link)
            if key not in seen:
                seen.add(key)
                evidence.append(link)
            else:
                skipped['duplicate']+=1
    if not count:
        raise ValueError('Empty source: '+kind)
    key = checksum(path)
    after = path.stat()
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
        raise ValueError('Source changed during processing')
    return evidence,dict(status='measured',sha256=key,rows=count,skipped=skipped,
                         processing_seconds=round(time.monotonic()-start,4),
                         requests=0,acquisition_cost_eur=None)


def read_labels(path, pairs):
    labels = {}
    if path:
        for row in table(path,('lei','domain','correct')):
            if not row['correct']:
                continue
            pair = row['lei'],row['domain']
            if pair not in pairs or pair in labels or row['correct'] not in ('0','1'):
                raise ValueError('Unknown, duplicate or invalid independent review')
            labels[pair] = int(row['correct'])
    return labels


def account(meta, path):
    """Optional operator measurements. Unreported effort stays unknown."""
    if not path:
        return
    seen = set()
    for row in table(path,('source','requests','policy_failures','seconds','cost_eur')):
        kind = row['source']
        if kind in seen or kind not in meta or meta[kind]['status']!='measured':
            raise ValueError('Unknown or duplicate acquisition source')
        seen.add(kind)
        requests,failures = int(row['requests']),int(row['policy_failures'])
        seconds,cost = float(row['seconds']),float(row['cost_eur'])
        if (not 0<=failures<=requests or not math.isfinite(seconds) or not math.isfinite(cost)
                or min(seconds,cost)<0):
            raise ValueError('Invalid acquisition measurements')
        meta[kind].update(acquisition_requests=requests,acquisition_seconds=seconds,
                          acquisition_cost_eur=cost,acquisition_policy_failures=failures)


def compare(entities, veto, observations_by_source, labels):
    selected = {k:e['selected'] for k,e in entities.items() if e['selected']}
    history = {(k,o['domain']):o for k,e in entities.items() for o in e['ranked']}
    grouped, by_domain, by_entity = defaultdict(list),defaultdict(set),defaultdict(set)
    sources = {}
    for pair in history:
        by_domain[pair[1]].add(pair[0])
    for kind,links in observations_by_source.items():
        pairs = sources[kind] = set()
        for link in links:
            pair = link['lei'],link['domain']
            pairs.add(pair)
            by_domain[pair[1]].add(pair[0])
            by_entity[pair[0]].add(pair[1])
            grouped[pair].append(link)
    results, eligible = [], set()
    for pair,links in sorted(grouped.items()):
        lei,domain = pair
        old = history.get(pair,{})
        holds = {h for link in links for h in link['holds']}
        if pair in veto or labels.get(pair)==0:
            holds.add('rejected match')
        if len(by_domain[domain])>1:
            holds.add('shared domain')
        if len(by_entity[lei])>1:
            holds.add('multiple proposed domains')
        if lei in selected:
            holds.add('already selected' if selected[lei]==domain else 'alternative to selection')
        if old:
            holds.add('already observed in baseline')
        if entities[lei]['status']=='review' or any(o['confidence']=='conflict'
                                                   for o in entities[lei]['ranked']):
            holds.add('prior legal conflict or review')
        if not holds:
            eligible.add(pair)
        results.append(dict(lei=lei,name=entities[lei]['name'],domain=domain,
                            prior=old.get('confidence'),selection=selected.get(lei),
                            holds=sorted(holds),evidence=links,correct=labels.get(pair),
                            disposition='held' if holds else 'candidate'))
    def counts(pairs):
        ids = {p[0] for p in pairs}
        reviewed = [labels[p] for p in pairs if p in labels]
        return dict(pairs=len(pairs),entities=len(ids),new_pairs=len(pairs-history.keys()),
                    previously_missing=sum(entities[k]['status']=='missing' for k in ids),
                    selected_overlap=sum(selected.get(k)==d for k,d in pairs),
                    candidates=len(pairs & eligible),held=len(pairs-eligible),
                    reviewed=len(reviewed),correct=sum(reviewed),
                    reviewed_precision=sum(reviewed)/len(reviewed) if reviewed else None,
                    new_verified=None,policy_failures=None)
    summary = {}
    for kind,pairs in sources.items():
        others = {p[0] for k,items in sources.items() if k!=kind for p in items}
        summary[kind] = dict(counts(pairs),exclusive_entities=len({p[0] for p in pairs}-others))
    overlaps = [dict(a=a,b=b,pairs=len(sources[a]&sources[b]),
                     entities=len({p[0] for p in sources[a]} & {p[0] for p in sources[b]}))
                for a,b in combinations(sorted(sources),2)]
    return results,summary,overlaps,counts(set(grouped))


def run(args,root=ROOT):
    plan = load(root)
    report = (json.loads(args.diagnostics.read_text(encoding='utf-8-sig')) if args.diagnostics
              else read_checkpoint(plan,root/'output/v42/progress.sqlite'))
    entities = baseline(plan,report)
    summary,results = screen(args,root,plan,report,entities)
    args.out.mkdir(parents=True,exist_ok=False)
    return write(args.out,summary,results)


def screen(args,root,plan,report,entities,*,operators=False):
    with closing(sqlite3.connect((root/'state/atlas.db').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        index = Index(plan.rows,db.execute('select lei,name,city,postcode from company'))
    data,meta = {},{}
    for kind in KINDS:
        path = getattr(args,kind)
        if path:
            data[kind],meta[kind] = import_source(index,kind,path,operators=operators)
        else:
            meta[kind] = dict(status='not supplied')
    account(meta,args.effort)
    pairs = {(r['lei'],r['domain']) for group in data.values() for r in group}
    labels = read_labels(args.reviews,pairs)
    veto = set(plan.veto)
    for entry in report['reviews']:
        if entry['action']=='reject match':
            veto.add((entry['lei'],entry['domain']))
    results,metrics,overlap,total = compare(entities,veto,data,labels)
    for kind,stats in metrics.items():
        # A competing source can change which candidates survive reconciliation.
        standalone = compare(entities,veto,{kind:data[kind]},labels)[-1]
        meta[kind].update(stats,standalone_candidates=standalone['candidates'],
                          standalone_held=standalone['held'])
    original = json.loads((root/'output/benchmark/summary.json').read_text(encoding='utf-8-sig'))
    historical = {r['source']:{k:r.get(k) for k in ('sample_hits','exclusive_hits','seconds','error')}
                  for r in original['sources']}
    history = Counter()
    for r in report['records']:
        history[r['batch'],r['verdict']] += 1
    historical_checks = {b:{v:history[b,v] for v in ('verified','error','conflict','unproven','review')}
                         for b in sorted({k[0] for k in history})}
    summary = dict(version='4.3',digest=DIGEST,fingerprint=plan.key,baseline_version=report['version'],
                   sample=len(entities),selected=sum(bool(e['selected']) for e in entities.values()),
                   missing=sum(e['status']=='missing' for e in entities.values()),
                   checked=len(report['records']),attempts=sum(r['attempts'] for r in report['records']),
                   historical_v3=historical,historical_checks=historical_checks,sources=meta,overlap=overlap,combined=total,
                   labels_sha256=checksum(args.reviews) if args.reviews else None,
                   attribution='© OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright'
                               if args.osm else None,
                   requests=0,promoted=0,live_evaluation=False)
    return summary,results


def write(out,summary,results):
    with (out/'candidates.jsonl').open('x',encoding='utf8') as stream:
        for row in results:
            print(json.dumps(row,ensure_ascii=False),file=stream)
    with (out/'summary.json').open('x',encoding='utf8') as stream:
        json.dump(summary,stream,indent=2,ensure_ascii=False)
    return summary


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--diagnostics',type=Path,help='full frozen post-P3 diagnostics JSON')
    parser.add_argument('--out',type=Path,default=Path('output/v43'))
    for arg in (*KINDS,'reviews','effort'):
        parser.add_argument('--'+arg,type=Path)
    args = parser.parse_args()
    if not any(getattr(args,k) for k in KINDS):
        parser.error('Supply at least one of --osm, --notice or --directory')
    return args


if __name__=='__main__':
    print(json.dumps(run(arguments()),indent=2))
