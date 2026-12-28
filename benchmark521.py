"""Reopen a locked V5.2 run. Diagnose predictions on development only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from audit44 import fingerprint
from benchmark52 import locate, reopen
from cohort52 import annotations, load, require
from compare50 import scores
from diagnostics521 import (ENCODERS, QUOTAS, describe, flags, language, length, measures,
                            pairwise, sampling, sweep, verify)
from models52 import embeddings
from profile51 import digest, write
from report52 import editor
from report521 import dashboard, cases_page


def find_freeze(parent, lock):
    for file in sorted(parent.glob('v52-*/freeze.json'), reverse=True):
        if digest(file)==lock:
            return file.parent
    raise ValueError('Frozen V5.2 output not found. Supply --frozen with the original folder.')


def replay(rows, config, models):
    traces, runtime = {}, {}
    for method,folder in [('M05','minilm'),('M06','e5')]:
        print('Replaying '+method+' on development only...',file=sys.stderr,flush=True)
        traces[method] = {}
        _, info = embeddings(rows,models/folder,method,trace=traces[method])
        original = config['methods'][method]
        require(info['files']==original['files'] and info['model']==original['model'],
                'Model files differ from original freeze')
        runtime[method] = info
    return traces, runtime


def diagnose(rows, predictions, traces, sample, truth):
    random = {k for k,s in sample.items() if s=='random'}
    details = measures(rows,predictions)
    details['pairs'] = pairwise(predictions)
    details['models'] = {}
    for m,p in predictions.items():
        details['models'][m] = dict(calls=sum(y is not None for y in p.values()),
            labelled=scores((truth[k],p[k]) for k in truth),
            random=scores((truth[k],p[k]) for k in truth.keys() & random))
    for m in ENCODERS:
        t = traces[m]
        details['models'][m].update(
            distributions={s:describe([v[s] for v in t.values()]) for s in ('first','second','margin')},
            named_descriptions=dict(changed_top=sum(v['named_top']!=v['top'] for v in t.values()),
                                    calls=sum(v['named_margin']>=.03 for v in t.values())),
            at_limit=sum(v['at_limit'] for v in t.values()),grid=sweep(t,truth,random),
            top_before_gate=dict(Counter(v['top'] for v in t.values())))
    details['sample'] = dict(target=QUOTAS, actual=dict(Counter(sample.values())),
        unique_groups=len({rows[k]['group'] for k in sample}),size=len(sample),
        resolved=len(truth), random_resolved=len(truth.keys() & random),
        label_counts=dict(Counter(truth.values())),
        suggested_counts={m:dict(Counter(p[k] for k in sample if p[k])) for m,p in predictions.items()})
    return details


def compact(details):
    models = details['models']
    return dict(named_descriptions={m:models[m]['named_descriptions'] for m in ENCODERS},
                top_disputes=sorted([[s,v['disputed']] for s,v in details['sectors'].items()
                                     if v['disputed']],key=lambda pair:-pair[1])[:5],
                calls={m:s['calls'] for m,s in models.items()},
                pairs={k:{x:y for x,y in v.items() if x!='conflicts'}
                       for k,v in details['pairs'].items() if k in ('M01_M05','M02_M05','M02_M06','M05_M06')},
                thresholds={m:{v['threshold']:v['calls'] for v in models[m]['grid']} for m in ENCODERS},
                margins={m:models[m]['distributions']['margin'] for m in ENCODERS},
                sample={k:v for k,v in details['sample'].items() if k!='suggested_counts'})


def run(lock, out, source=None, frozen=None, models=None, cache=None, cache_lock=None,
        labels=None, parent=Path('output')):
    frozen = frozen or find_freeze(parent,lock)
    require(digest(frozen/'freeze.json')==lock, 'Wrong freeze lock')
    expected = json.loads((frozen/'freeze.json').read_bytes())['snapshot']
    source = source or locate(parent,expected)
    if cache is None and models is None:
        models = parent/'v52-models'
    require(not out.exists() and not out.is_symlink() and all(
        not out.resolve().is_relative_to(p.resolve()) for p in (source,frozen,cache,models) if p),
        'Use a fresh destination outside inputs')
    require((cache is None and cache_lock is None) or (cache and cache_lock and models is None),
            'Provide --cache and --cache-lock together instead of --models')
    seal, population, ledger = load(source,expected)
    active = {k:r for k,r in population.items() if r['split']!='hold'}
    config, _, guesses = reopen(frozen,lock,seal,active)
    require({'M01','M02','M05','M06'}<=guesses.keys(),'Need a V5.2 freeze with both encoders and rules')
    rows = {k:r for k,r in active.items() if r['split']=='development'}
    require(rows and all(r['text'] for r in rows.values()),'Need nonempty development text')
    predictions = {m:{k:p[k] for k in rows} for m,p in guesses.items()}
    if cache:
        file = cache/'traces.json'
        require(digest(file)==cache_lock,'Changed trace cache')
        saved = json.loads(file.read_bytes())
        require(saved['freeze']==lock and saved['snapshot']==seal,'Wrong trace source')
        traces, runtime = saved['traces'],saved['runtime']
    else:
        traces, runtime = replay(rows,config,models)
    verify(rows,predictions,traces)
    sample = sampling(rows,predictions,traces)
    require(len(sample)==len({rows[k]['group'] for k in sample}), 'Duplicate pilot group')
    if cache:
        require(saved['sample_digest']==fingerprint(sample),'Pilot allocation changed')
    ratings = annotations(labels,seal,sample,'development')
    truth = {k:v[0] for k,v in ratings.items()}
    details = diagnose(rows,predictions,traces,sample,truth)
    summary = dict(version='5.2.1',snapshot=seal,freeze=lock,development=len(rows),
                   excluded_evaluation=len(ledger),excluded_hold=len(population)-len(active),
                   token_limits={m:details['models'][m]['at_limit'] for m in ENCODERS},
                   slices={k:details[k] for k in ('language','length')},
                   replay_matches={m:len(rows) for m in ENCODERS},reused=bool(cache),
                   labels_sha256=digest(labels) if labels else None,
                   threshold_selected=None,model_selected=None,production_writes=0,requests=0,
                   **compact(details))
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        path = Path(tmp)/'result'
        path.mkdir()
        def save(name,data):
            (path/name).write_text(json.dumps(data,sort_keys=True,indent=2),encoding='utf8',newline='\n')
        save('traces.json',dict(freeze=lock,snapshot=seal,traces=traces,runtime=runtime,
                                sample_digest=fingerprint(sample)))
        summary['cache_lock'] = digest(path/'traces.json')
        save('diagnostics.json',details)
        write(path/'cases.jsonl',(dict(key=k,primary={m:p[k] for m,p in predictions.items()},
            language=language(r),length=length(r),quality=flags(r),pilot=sample.get(k))
            for k,r in sorted(rows.items())))
        editor(path/'review.html',seal,'development',{k:rows[k] for k in sample},version='5.2.1')
        cases_page(path/'cases.html',rows,predictions)
        dashboard(path/'report.html',summary,details)
        save('summary.json',summary)
        require(not out.exists(),'Destination exists')
        path.rename(out)
    return summary


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lock',required=True,help='original V5.2 freeze_sha256')
    parser.add_argument('--cache-lock',help='V5.2.1 cache_lock for offline rescoring')
    for name in ('out','source','frozen','models','labels','cache'):
        parser.add_argument('--'+name,type=Path,required=name=='out')
    print(json.dumps(run(**vars(parser.parse_args())),indent=2))
