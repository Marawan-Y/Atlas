"""WO-010. Plan public queries, screen captured responses or replay private signals."""
import argparse
import csv
import json
import sqlite3
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

import benchmark43 as base
from engine import lock
from registry import ROOT, norm
from resolution42 import digest, load
from search432 import OFFSET, SIZE, capture, make_plan, unpack
from sources43 import checksum


def collisions(root, rows, cohort):
    target = {norm(rows[k]['name']) for k in cohort}
    counts = Counter()
    uri = (root/'state/atlas.db').resolve().as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri,uri=True)) as db:
        for name, in db.execute('select name from company'):
            key = norm(name)
            if key in target:
                counts[key] += 1
    return {k for k in cohort if counts[norm(rows[k]['name'])]!=1}


def precision(pairs, labels):
    reviewed = [labels[p] for p in pairs if p in labels]
    return dict(eligible=len(pairs), reviewed=len(reviewed), correct=sum(reviewed),
                precision=sum(reviewed)/len(reviewed) if reviewed else None)


def evaluate(entities, veto, data, stats, labels):
    # Freeze the denominator before any new negative label removes its pair.
    initial = base.compare(entities,veto,data,{})[0]
    eligible = {(r['lei'],r['domain']) for r in initial if not r['holds']}
    results,metrics,overlap,total = base.compare(entities,veto,data,labels)
    for channel,links in data.items():
        standalone = base.compare(entities,veto,{channel:links},labels)[-1]
        pairs = {(l['lei'],l['domain']) for l in links}
        metrics[channel].update(stats[channel], standalone_candidates=standalone['candidates'],
                                query_failures=stats[channel]['error']+stats[channel]['unparsed'],
                                screened_review=precision(eligible & pairs,labels))
    for row in results:
        row['screened_before_labels'] = (row['lei'],row['domain']) in eligible
    reasons = Counter(h for row in results for h in row['holds'])
    kinds = {}
    for link in (l for group in data.values() for l in group):
        kinds.setdefault(link['kind'],set()).add((link['lei'],link['domain']))
    candidates = {r['lei'] for r in results if not r['holds']}
    return results,dict(channels=metrics,overlap=overlap,combined=total,
                        pairs_by_evidence_kind={k:len(v) for k,v in kinds.items()},
                        hold_reasons=reasons,screened_review=precision(eligible,labels),
                        eligible_missing_entities=len(candidates),
                        eligible_share_of_trial=len(candidates)/SIZE)


def save(path, data):
    with path.open('x',encoding='utf8') as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2)


def run(args, root=ROOT):
    start = time.monotonic()
    if args.out.exists():
        raise FileExistsError(args.out)
    with lock(root/'output/v42'):
        plan = load(root)
        report = (json.loads(args.diagnostics.read_text(encoding='utf-8-sig')) if args.diagnostics
                  else base.read_checkpoint(plan,root/'output/v42/progress.sqlite'))
        entities = base.baseline(plan,report)
        queries,owners = make_plan(plan.rows,entities)
        if args.plan:
            if args.reviews:
                raise ValueError('Reviews require captured evidence')
            args.out.mkdir(parents=True,exist_ok=False)
            save(args.out/'plan.json',queries)
            return dict(version='4.3.2',queries=len(owners),companies=len(set(owners.values())),
                        requests=0,plan_sha256=digest(queries))
        if args.responses:
            with args.responses.open(encoding='utf-8-sig') as source:
                bundle = capture(queries,owners,plan.rows,(json.loads(line) for line in source))
            bundle['capture_digest'] = digest(bundle)
        else:
            bundle = json.loads(args.replay.read_text(encoding='utf-8-sig'))
            expected = bundle.pop('capture_digest')
            if digest(bundle)!=expected:
                raise ValueError('Replay integrity mismatch')
            bundle['capture_digest'] = expected
        data,stats = unpack(queries,owners,bundle,collisions(root,plan.rows,set(owners.values())))
        pairs = {(l['lei'],l['domain']) for group in data.values() for l in group}
        labels = base.read_labels(args.reviews,pairs)
        veto = set(plan.veto) | {(r['lei'],r['domain']) for r in report['reviews']
                                 if r['action']=='reject match'}
        results,score = evaluate(entities,veto,data,stats,labels)
        failures = sum(s['error']+s['unparsed'] for s in stats.values())
        summary = dict(version='4.3.2',baseline_version=report['version'],digest=report['digest'],
                       fingerprint=plan.key,sample=len(entities),selected=sum(bool(e['selected'])
                       for e in entities.values()),missing=sum(e['status']=='missing' for e in entities.values()),
                       checked=len(report['records']),attempts=sum(r['attempts'] for r in report['records']),
                       missing_offset=OFFSET,trial_size=SIZE,capture_digest=bundle['capture_digest'],
                       labels_sha256=checksum(args.reviews) if args.reviews else None,
                       search_queries=len(owners),search_failures=failures,complete=failures==0,
                       search_ms=sum(s['ms'] for s in stats.values()),
                       hits_screened=sum(s['hits'] for s in stats.values()),
                       input_bytes=(args.responses or args.replay).stat().st_size,
                       requests=0,live_evaluation=False,promoted=0,**score)
        if failures:
            summary['eligible_share_of_trial'] = None
        args.out.mkdir(parents=True,exist_ok=False)
        save(args.out/'replay.json',bundle)
        with (args.out/'reviews.csv').open('x',encoding='utf8',newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(('lei','domain','correct'))
            for row in results:
                writer.writerow((row['lei'],row['domain'],row['correct']))
        summary['elapsed_seconds'] = round(time.monotonic()-start,4)
        return base.write(args.out,summary,results)


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True,help='fresh private output directory')
    parser.add_argument('--diagnostics',type=Path,help='full frozen diagnostics instead of SQLite')
    parser.add_argument('--reviews',type=Path,help='independent LEI/domain decisions')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--plan',action='store_true',help='write queries without running them')
    mode.add_argument('--responses',type=Path,help='private connected-search JSONL')
    mode.add_argument('--replay',type=Path,help='projected evidence from a prior capture')
    return parser.parse_args(argv)


if __name__=='__main__':
    print(json.dumps(run(arguments()),indent=2))
