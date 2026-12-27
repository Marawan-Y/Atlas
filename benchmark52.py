"""Private offline industry experiment. Freeze comparisons before independent evaluation."""
import argparse
import json
import platform
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from cohort52 import annotations, consensus, indexed, load, quality, require
from compare50 import scores, ratio
from decision52 import nomination, paired
from models52 import run_models
from profile51 import digest, write
from report52 import dashboard, editor
from taxonomy import SECTORS


def metrics(truth, predictions, rows):
    keys = sorted(truth)
    def score(subset):
        return scores((truth[k],predictions[k]) for k in subset)
    total = score(keys)
    total['by_language_presence'] = {lang:score([k for k in keys if rows[k]['features']['languages'][lang]])
                                     for lang in ('de','en','mixed','und')}
    total['classes'] = {}
    for sector in sorted(set(truth.values()) | {predictions[k] for k in keys if predictions[k]}):
        support = sum(truth[k]==sector for k in keys)
        calls = sum(predictions[k]==sector for k in keys)
        hits = sum(predictions[k]==truth[k]==sector for k in keys)
        total['classes'][sector] = dict(support=support, calls=calls, correct=hits,
                                        precision=ratio(hits,calls), recall=ratio(hits,support),
                                        f1=ratio(2*hits,support+calls))
    return total


def freeze(path, rows, seal, train, minilm, e5, llm, precision, coverage):
    labels = annotations(train,seal,{k for k,r in rows.items() if r['split']=='development'},'development')
    truth = {k:v[0] for k,v in labels.items()}
    predictions, status, signals = run_models(rows, seal, truth, minilm, e5, llm)
    write(path/'predictions.jsonl', (dict(key=k,primary={m:p[k] for m,p in predictions.items()},
                                         weights=signals[k]) for k in sorted(rows)))
    dev = {m:metrics(truth,p,rows) for m,p in predictions.items()}
    # A descriptive development ranking only. Keep external predictions out of selection.
    plan = nomination(dev,precision,coverage)
    target = Path(__file__).parent
    config = dict(snapshot=seal, python=platform.python_version(), methods=status, development=dev,
                  plan=plan, training_sha256=digest(train) if train else None,
                  training_classes=dict(Counter(truth.values())), training_records=len(truth),
                  predictions_sha256=digest(path/'predictions.jsonl'),
                  code={n:digest(target/n) for n in ('models52.py','benchmark52.py','cohort52.py',
                                                      'decision52.py','weights52.py','taxonomy.py','language.py','compare50.py')})
    file = path/'freeze.json'
    file.write_text(json.dumps(config,sort_keys=True,indent=2),encoding='utf8')
    return config, digest(file), predictions


def reopen(folder, lock, seal, rows):
    require(digest(folder/'freeze.json')==lock, 'Changed freeze')
    config = json.loads((folder/'freeze.json').read_bytes())
    require(config['snapshot']==seal and config['predictions_sha256']==digest(folder/'predictions.jsonl'),
            'Changed predictions or cohort')
    data = indexed(folder/'predictions.jsonl')
    methods = config['development'].keys()
    require(data.keys()==rows.keys() and all(v['primary'].keys()==methods and
            all(p is None or p in SECTORS for p in v['primary'].values()) for v in data.values()),
            'Wrong prediction keys or labels')
    return config, lock, {m:{k:r['primary'][m] for k,r in data.items()} for m in methods}


def run(source, out, expect=None, train=None, minilm=None, e5=None, llm=None,
        frozen=None, lock=None, first=None, second=None, adjudicated=None, precision=None, coverage=None):
    require(not out.exists() and not out.resolve().is_relative_to(source.resolve()),
            'Use a fresh output directory outside V5.1')
    require(not frozen or not out.resolve().is_relative_to(frozen.resolve()),
            'Choose an output outside the frozen comparison')
    seal, population, ledger = load(source,expect)
    parts = {s:{k:r for k,r in population.items() if r['split']==s}
             for s in ('development','evaluation','hold')}
    rows = {**parts['development'],**parts['evaluation']}
    require((frozen and lock and first and second and not any((train,minilm,e5,llm)))
            or not any((frozen,lock,first,second,adjudicated)),
            'Score using --frozen --lock --first --second only, optionally --adjudicated')
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        path = Path(temp)/'result'
        path.mkdir()
        truth, review = {}, {}
        if frozen:
            require(precision is None and coverage is None, "Floors must be frozen before scoring")
            config, lock, predictions = reopen(frozen,lock,seal,rows)
            a,b,c = [annotations(p,seal,ledger,'evaluation') for p in (first,second,adjudicated)]
            truth, conflicts = consensus(a,b,c)
            overlap = a.keys() & b.keys()
            review = dict(paired=len(overlap), disagreed=conflicts, adjudicated=len(c),
                          agreement=ratio(len(overlap)-conflicts,len(overlap)),
                          files=[digest(p) for p in (first,second,adjudicated) if p])
            unresolved = {k:rows[k] for k in overlap if a[k][0]!=b[k][0] and k not in c}
            if unresolved:
                editor(path/'adjudicate.html',seal,'evaluation',unresolved)
        else:
            config, lock, predictions = freeze(path,rows,seal,train,minilm,e5,llm,precision,coverage)
            for part in ('development','evaluation'):
                editor(path/(part+'.html'),seal,part,parts[part])
        review.update(resolved=len(truth), remaining=len(ledger)-len(truth))
        populations = {s:{k for k,r in ledger.items() if r[s]} for s in ('random','conflict')}
        methods, detailed = {}, {}
        for m,status in config['methods'].items():
            methods[m] = dict(status)
            if m not in predictions:
                continue
            p = predictions[m]
            methods[m]['coverage'] = ratio(status['calls'],len(rows))
            detailed[m] = {'development':config['development'][m]}
            for s,keys in populations.items():
                measured = metrics({k:truth[k] for k in keys if k in truth},p,rows)
                detailed[m][s] = measured
                methods[m][s] = dict(total=len(keys), calls_all=sum(p[k] is not None for k in keys),
                                      **{k:v for k,v in measured.items() if k not in ('classes','by_language_presence')})
        summary = dict(version='5.2', snapshot=seal, freeze_sha256=lock,
                       phase='evaluation' if frozen else 'predictions', profiles=len(population),
                       compared=len(rows), quality={s:quality(list(v.values())) for s,v in parts.items()},
                       training_records=config['training_records'], plan=config['plan'],
                       paired=paired(populations['random'],truth,rows,predictions,config['plan']),
                       review=review, methods=methods, requests=0, production_writes=0, promoted=0,
                       model_selected=None)
        (path/'metrics.json').write_text(json.dumps(detailed,indent=2),encoding='utf8')
        dashboard(path/'report.html',summary,detailed)
        (path/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
        require(not out.exists(),'Output path already in use')
        path.rename(out)
    return summary


def locate(parent, expect):
    require(expect, 'Supply --source or a pinned V5.1 hash via --expect')
    for candidate in sorted(parent.glob('v51-*/checksums.jsonl'),reverse=True):
        if (candidate.parent/'summary.json').is_file() and digest(candidate)==expect:
            return candidate.parent
    raise ValueError('Matching V5.1 output not found. Use --source with the original folder.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','out','train','minilm','e5','llm','frozen','first','second','adjudicated'):
        parser.add_argument('--'+name, type=Path,required=name=='out')
    parser.add_argument('--precision',type=float,help='predeclared minimum precision')
    parser.add_argument('--coverage',type=float,help='predeclared minimum coverage')
    parser.add_argument('--expect',help='V5.1 checksums SHA-256')
    parser.add_argument('--lock',help='previously recorded freeze SHA-256')
    args = parser.parse_args()
    if args.source is None:
        args.source = locate(Path('output'),args.expect)
    print(json.dumps(run(**vars(args)),indent=2))
