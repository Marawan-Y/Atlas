"""Private Atlas V5.3 profile export. Offline, pinned, development only."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit44 import fingerprint
from benchmark52 import locate, reopen
from benchmark521 import find_freeze
from cohort52 import annotations, load, require, indexed
from diagnostics521 import sampling, verify
from engine53 import profile
from profile51 import digest, records, write
from report53 import dashboard, editor
from taxonomy53 import ACTIVITIES, DIMENSIONS, FORMS, ROLES, STATUSES, OUTSIDE
from validation53 import compare, evaluate, queue


def pinned(parent, lock, name, pattern):
    for file in sorted(parent.glob(pattern+'/'+name),reverse=True):
        if digest(file)==lock:
            return file.parent
    raise ValueError('Missing pinned '+name+'. Supply the original folder explicitly.')


def inputs(parent,cache_lock,cache=None,source=None,frozen=None):
    cache = cache or pinned(parent,cache_lock,'traces.json','v52*')
    file = cache/'traces.json'
    require(digest(file)==cache_lock,'Wrong V5.2.1 cache lock')
    saved = json.loads(file.read_bytes())
    source = source or locate(parent,saved['snapshot'])
    frozen = frozen or find_freeze(parent,saved['freeze'])
    seal, population, ledger = load(source,saved['snapshot'])
    active = {k:r for k,r in population.items() if r['split']!='hold'}
    _,lock,all_predictions = reopen(frozen,saved['freeze'],seal,active)
    rows = {k:r for k,r in active.items() if r['split']=='development'}
    require(rows and {'M02','M05','M06'}<=all_predictions.keys(),'Missing development comparison')
    guesses = {m:{k:p[k] for k in rows} for m,p in all_predictions.items()}
    verify(rows,guesses,saved['traces'])
    pilot = sampling(rows,guesses,saved['traces'])
    require(fingerprint(pilot)==saved['sample_digest'],'Pilot membership changed')
    return (cache,source,frozen),dict(snapshot=seal,freeze=lock,cache_lock=cache_lock,
        development=len(rows),excluded_evaluation=len(ledger),excluded_hold=len(population)-len(active)),rows,guesses['M02'],saved['traces']['M06'],pilot


def summarize(profiles):
    items = list(profiles.values())
    def breakdown(fn):
        return dict(Counter(fn(p) or 'unknown' for p in items))
    issues = Counter()
    for p in items:
        issues.update(p['quality']['excluded'].keys())
    return dict(status=breakdown(lambda p:p['industry']['status']),
                organization=breakdown(lambda p:p['organization']['type']),
                industries=breakdown(lambda p:p['industry']['primary']),
                confidence=breakdown(lambda p:p['industry']['confidence']),
                companies_with_quality_flags=dict(issues),
                no_retained_clause=sum(not p['quality']['kept'] for p in items),
                threshold_sensitive=sum(p['industry']['reason']=='sensitive to semantic threshold' for p in items),
                e5_agreement=breakdown(lambda p:p['industry']['semantic_relation']))


def run(out,cache_lock,cache=None,source=None,frozen=None,pilot_labels=None,
        first=None,second=None,parent=Path('output')):
    require(not out.exists() and not out.is_symlink(),'Use a new folder')
    paths,meta,rows,baseline,traces,pilot = inputs(parent,cache_lock,cache,source,frozen)
    require(not any(out.resolve().is_relative_to(root.resolve()) for root in paths),'Output inside inputs')
    seal = meta['snapshot']
    profiles = {}
    for p in records(paths[1]/'profiles.jsonl'):
        k = p['key']
        if k not in rows:
            continue
        obj = profile(p,baseline[k],traces[k])
        obj.update(version='5.3',snapshot=seal,split='development',group=rows[k]['group'])
        profiles[k] = obj
    checks = paths[1]/'checksums.jsonl'
    require(profiles.keys()==rows.keys() and digest(checks)==seal and
            digest(paths[1]/'profiles.jsonl')==indexed(checks,'file')['profiles.jsonl']['sha256'],
            'Development cohort changed')
    selected = queue(rows,pilot)
    provisional = {k:y for k,(y,_) in annotations(pilot_labels,seal,pilot,'development').items()}
    random_labels = {k:y for k,y in provisional.items() if pilot[k]=='random'}
    reference = evaluate(rows,profiles,seal,selected,first,second)
    summary = dict(version='5.3',**meta,**summarize(profiles),review_groups=len(selected),
                   pilot_size=len(pilot),provisional_count=len(provisional),
                   provisional=compare(profiles,provisional) if provisional else None,
                   provisional_random=compare(profiles,random_labels) if random_labels else None,
                   pilot_without_labels=len(pilot)-len(provisional),
                   proposed_without_labels=sum(profiles[k]['industry']['primary'] is not None
                                               for k in pilot.keys()-provisional.keys()),
                   independent_development=reference,model_selected=None,production_writes=0,
                   promoted=0,requests=0)
    taxonomy = dict(version='5.3',organization_types=FORMS,role_signals=ROLES,
                    activity_phrases=ACTIVITIES,explicit_outside=OUTSIDE,mentions=DIMENSIONS,
                    statuses=STATUSES,official_codes=False)
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        path = Path(tmp)/'result'
        path.mkdir()
        def save(name,data):
            (path/name).write_text(json.dumps(data,indent=2,sort_keys=True,ensure_ascii=False),
                                   encoding='utf8',newline='\n')
        write(path/'profiles.jsonl',(profiles[k] for k in sorted(profiles)))
        save('taxonomy.json',taxonomy)
        editor(path/'review.html',seal,selected,rows)
        dashboard(path/'report.html',summary,profiles,provisional=provisional)
        save('summary.json',summary)
        manifest = dict(**meta,version='5.3',review_keys=fingerprint(sorted(selected)),
                        artefacts={f.name:digest(f) for f in path.iterdir()},
                        labels=[digest(f) for f in (pilot_labels,first,second) if f],
                        code={n:digest(Path(__file__).with_name(n)) for n in
                              ('engine53.py','taxonomy53.py','report53.py','validation53.py','classify53.py')})
        save('manifest.json',manifest)
        require(not out.exists(),'Destination already in use')
        path.rename(out)
    return summary


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache-lock',required=True,help='Saved V5.2.1 cache_lock')
    for name in ('out','cache','source','frozen','pilot-labels','first','second'):
        parser.add_argument('--'+name,type=Path,required=name=='out')
    print(json.dumps(run(**vars(parser.parse_args())),indent=2))
