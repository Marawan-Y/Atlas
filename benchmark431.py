"""WO-009. Offline comparison, optional regional OSM and previewed legal checks."""
import argparse
import csv
import json
import time
from collections import Counter
from pathlib import Path

import benchmark43 as base
from acquire431 import REGIONS, acquire
from engine import lock, settings
from identity42 import Verifier
from registry import ROOT
from resolution42 import digest, failure, load

CAP = 5


def reconcile(row):
    """Explain holds without changing proof thresholds or resolving competing claims."""
    reasons = set(row['holds'])
    if 'multiple proposed domains' in reasons:
        return 'competing domains'
    if 'OSM operator only' in reasons:
        return 'operator review'
    for link in row['evidence']:
        if (link['source'] == 'notice' and {'name','reg_no','court'} <= set(link['matches'])
                and any(h.startswith('conflicting ') and
                        set(h[12:].split(', ')) <= {'street','postcode','city'}
                        for h in link['holds'])):
            return 'possible address change'
    return 'other hold' if reasons else 'candidate'


def regional(rows, entities, results, region):
    state = REGIONS[region][1]
    ids = {k for k, row in rows.items() if row['state'] == state}
    missing = {k for k in ids if entities[k]['status'] == 'missing'}
    found = {r['lei'] for r in results if any(x['source']=='osm' for x in r['evidence'])}
    return dict(state=state, sample=len(ids), missing=len(missing), matched=len(ids & found),
                missing_matched=len(missing & found), outside_region=len(found - ids))


def preview(plan, entities, results, summary, folder):
    occupied = {p.stem for p in folder.glob('*.claim')}
    pending = []
    order = {lei:i for i,lei in enumerate(plan.rows)}
    for row in sorted(results, key=lambda x: order[x['lei']]):
        if (row['disposition']=='candidate' and entities[row['lei']]['status']=='missing'
                and digest(row['domain']) not in occupied):
            pending.append((row['lei'],row['domain']))
    queue = pending[:max(0,CAP-len(occupied))]
    token = digest([plan.key, summary['labels_sha256'], results, queue, sorted(occupied),
                    {k:v.get('sha256') for k,v in summary['sources'].items()}])
    return dict(queue=queue, confirm=token if queue else None, reserved=len(occupied), cap=CAP)


def collect(folder, plan, batch, limit, confirm):
    """Called under the console lock. Claim before network, never automatically retry."""
    if not 1 <= limit <= len(batch['queue']) or confirm != batch['confirm']:
        raise ValueError('Check the current preview, limit and confirmation before requesting sites')
    folder.mkdir(parents=True, exist_ok=True)
    client = Verifier(settings())
    checks = []
    for lei, domain in batch['queue'][:limit]:
        if len(list(folder.glob('*.claim'))) >= CAP:
            raise ValueError('Legal check budget exhausted')
        key = digest(domain)
        with (folder/(key+'.claim')).open('x',encoding='utf8') as stream:
            json.dump(dict(lei=lei,domain=domain,confirm=confirm,started=time.time()),stream)
        start, before = time.monotonic(), client.calls
        result = client.verify(plan.rows[lei],domain)
        category, stage = failure(result)
        policy = stage == 'robots' or category in {'forbidden','rate_limit','unauthorized','crawl_delay'}
        record = dict(lei=lei,domain=domain,result=result,requests=client.calls-before,
                      seconds=round(time.monotonic()-start,4),policy_failure=policy)
        with (folder/(key+'.json')).open('x',encoding='utf8') as stream:
            json.dump(record,stream)
        checks.append(record)
    return checks


def outcomes(folder, results, kind=None):
    """Review previous verifications even when a new negative label now holds the pair."""
    records, reviewed = [], []
    for row in results:
        if kind and not any(l['source']==kind for l in row['evidence']):
            continue
        path = folder/(digest(row['domain'])+'.json')
        if not path.exists():
            continue
        check = json.loads(path.read_text(encoding='utf8'))
        if (check['lei'],check['domain']) != (row['lei'],row['domain']):
            continue
        records.append(check)
        if check['result']['verdict']=='verified' and row['correct'] is not None:
            reviewed.append(row['correct'])
    counts = Counter(c['result']['verdict'] for c in records)
    return dict(checked=len(records), verdicts=counts, new_verified=counts['verified'] if records else None,
                requests=sum(c['requests'] for c in records),
                policy_failures=sum(c['policy_failure'] for c in records) if records else None,
                seconds=round(sum(c['seconds'] for c in records),4),
                reviewed_verified=len(reviewed), correct_verified=sum(reviewed),
                verified_precision=sum(reviewed)/len(reviewed) if reviewed else None)


def run(args, root=ROOT):
    if args.live_limit or args.confirm is not None:
        if args.diagnostics or args.fetch or not args.confirm or not 1 <= args.live_limit <= CAP:
            raise ValueError('Use a local checkpoint, local sources, limit and preview token')
    if args.fetch and (args.osm or args.effort or not args.region):
        raise ValueError('Use --fetch with --region alone for OSM acquisition')
    if not (args.fetch or any(getattr(args,k) for k in base.KINDS)) or (
            args.region and not (args.osm or args.fetch)):
        raise ValueError('Supply source inputs. A region requires an OSM source.')
    if args.out.exists():
        raise FileExistsError(args.out)
    start = time.monotonic()
    work = root/'output/v431'
    with lock(root/'output/v42'):
        plan = load(root)
        report = (json.loads(args.diagnostics.read_text(encoding='utf-8-sig')) if args.diagnostics
                  else base.read_checkpoint(plan,root/'output/v42/progress.sqlite'))
        entities = base.baseline(plan,report)
        receipt = None
        if args.fetch:
            args.osm, receipt = acquire(work/'osm',args.region)
        summary, results = base.screen(args,root,plan,report,entities,operators=True)
        if receipt:
            osm = summary['sources']['osm']
            if osm['sha256'] != receipt['sha256']:
                raise ValueError('Extract changed after acquisition')
            osm.update(acquisition_requests=receipt['requests'], acquisition_seconds=receipt['seconds'],
                       acquisition_cost_eur=receipt['cost_eur'], acquisition_policy_failures=0)
        if args.region:
            summary['region'] = regional(plan.rows,entities,results,args.region)
        for row in results:
            row['review_reason'] = reconcile(row)
        folder = work/'legal'
        batch = preview(plan,entities,results,summary,folder)
        args.out.mkdir(parents=True,exist_ok=False)
        checks = collect(folder,plan,batch,args.live_limit,args.confirm) if args.live_limit else []
        for kind,stats in summary['sources'].items():
            if stats['status']=='measured':
                stats['input_bytes'] = getattr(args,kind).stat().st_size
                stats['legal'] = outcomes(folder,results,kind)
                for key in ('new_verified','policy_failures'):
                    stats[key] = stats['legal'][key]
        legal = outcomes(folder,results)
        for key in ('new_verified','policy_failures'):
            summary['combined'][key] = legal[key]
        summary.update(version='4.3.1', acquisition=receipt,
                       preview=preview(plan,entities,results,summary,folder),
                       review_reasons=Counter(row['review_reason'] for row in results),
                       live_evaluation=bool(checks), legal=legal, checks_this_run=len(checks),
                       requests=sum(r['requests'] for r in checks)+(receipt or {}).get('requests',0))
        with (args.out/'reviews.csv').open('x',newline='',encoding='utf8') as stream:
            writer = csv.writer(stream)
            writer.writerow(('lei','domain','correct'))
            for row in results:
                writer.writerow((row['lei'],row['domain'],row['correct']))
        with (args.out/'checks.jsonl').open('x',encoding='utf8') as stream:
            for check in checks:
                print(json.dumps(check),file=stream)
        summary['elapsed_seconds'] = round(time.monotonic()-start,4)
        return base.write(args.out,summary,results)


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True,help='fresh private result folder')
    for key in (*base.KINDS,'reviews','effort','diagnostics'):
        parser.add_argument('--'+key,type=Path)
    parser.add_argument('--region',choices=REGIONS)
    parser.add_argument('--fetch',action='store_true',help='acquire or reuse a regional OSM extract')
    parser.add_argument('--live-limit',type=int,default=0,help='explicit legal checks, maximum five')
    parser.add_argument('--confirm',help='exact preview digest required for company traffic')
    return parser.parse_args(argv)


if __name__ == '__main__':
    print(json.dumps(run(arguments()),indent=2))
