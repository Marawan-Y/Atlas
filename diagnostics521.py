"""Development-only paired sector diagnostics. Never infer a label from agreement."""
from collections import Counter
from itertools import combinations
from math import isfinite

from audit44 import fingerprint
from cohort52 import quality, require
from compare50 import scores, ratio
from taxonomy import SECTORS

GRID = (0., .005, .01, .02, .03, .05, .1)
ENCODERS = ('M05','M06')
QUOTAS = dict(random=40, disagreement=25, low_margin=15, unclassified=10, quality=10)


def decide(t, floor):
    return t['top'] if t['margin']>=floor else None


def verify(rows, predictions, traces):
    for method in ENCODERS:
        values = traces[method]
        require(values.keys()==rows.keys(), 'Incomplete development replay')
        for k,t in values.items():
            a,b = t['first'],t['second']
            require(isfinite(a) and isfinite(b) and -1.000001<=b<=a<=1.000001
                    and a-b==t['margin'] and t['top'] in SECTORS and t['runner'] in SECTORS
                    and t['top']!=t['runner'], 'Invalid encoder trace')
            require(decide(t,.03)==predictions[method][k],
                    'Encoder replay differs from frozen decisions for '+method+
                    '. Check the original runtime, model files and source.')


def describe(values):
    seq = sorted(values)
    return {f'p{q}':round(seq[round((len(seq)-1)*q/100)],6) for q in (0,10,25,50,75,90,100)}


def language(row):
    langs = row['features']['languages']
    if langs['mixed'] or (langs['de'] and langs['en']):
        return 'mixed'
    return 'de' if langs['de'] else 'en' if langs['en'] else 'und'


def length(row):
    n = len(row['text'].split())
    return 'under20' if n<20 else '20-99' if n<100 else '100-199' if n<200 else '200+'


def flags(row):
    q = quality([row])
    return [f for f in ('under_20_words','possible_boilerplate','undetermined_only') if q[f]]


def pairwise(predictions):
    result = {}
    for a,b in combinations(sorted(predictions),2):
        left,right = predictions[a],predictions[b]
        counts = dict(same=0,different=0,left_only=0,right_only=0,neither=0)
        conflicts = Counter()
        for k,x in left.items():
            y = right[k]
            if x and y:
                counts['same' if x==y else 'different'] += 1
                if x!=y:
                    conflicts[(x,y)] += 1
            else:
                counts['left_only' if x else 'right_only' if y else 'neither'] += 1
        result[a+'_'+b] = dict(**counts, agreement=ratio(counts['same'],counts['same']+counts['different']),
                              conflicts=[dict(left=x,right=y,n=n) for (x,y),n in sorted(
                                  conflicts.items(),key=lambda item:(-item[1],item[0]))])
    return result


def measures(rows, predictions):
    result = {}
    for field,fn in [('language',language),('length',length)]:
        bins = {}
        for k,row in rows.items():
            bins.setdefault(fn(row),[]).append(k)
        result[field] = {s:dict(n=len(keys),coverage={m:ratio(sum(p[k] is not None for k in keys),len(keys))
                           for m,p in predictions.items()}) for s,keys in sorted(bins.items())}
    result['sectors'] = {}
    labels = [{p[k] for p in predictions.values() if p[k]} for k in rows]
    for sector in SECTORS:
        involved = [s for s in labels if sector in s]
        result['sectors'][sector] = dict(involved=len(involved),disputed=sum(len(s)>1 for s in involved),
                                        calls={m:sum(y==sector for y in p.values()) for m,p in predictions.items()})
    return result


def sampling(rows, predictions, traces):
    """Lock random groups first. Use augmenting paths for overlapping targeted slots."""
    ranked = sorted(rows,key=lambda k:fingerprint(['atlas521',k]))
    groups = {k:rows[k]['group'] for k in ranked}
    representatives = {}
    for k in ranked:
        representatives.setdefault(groups[k],k)
    order = sorted(representatives,key=lambda g:fingerprint(['atlas521-random',g]))
    chosen = {g:(representatives[g],'random') for g in order[:QUOTAS['random']]}
    remaining = [k for k in ranked if groups[k] not in chosen]
    labels = {k:{p[k] for p in predictions.values() if p[k]} for k in remaining}
    candidates = dict(
        unclassified=[k for k in remaining if not labels[k]],
        quality=[k for k in remaining if flags(rows[k])],
        disagreement=[k for k in remaining if len(labels[k])>1],
        low_margin=sorted([k for k in remaining if 0<=traces['M05'][k]['margin']<.03],
                          key=lambda k:traces['M05'][k]['margin']))
    assigned = {}

    def place(reason, seen):
        for k in candidates[reason]:
            g = groups[k]
            if g in seen:
                continue
            seen.add(g)
            if g not in assigned or place(assigned[g][1],seen):
                assigned[g] = (k,reason)
                return True
        return False

    for reason in sorted(candidates,key=lambda s:len(candidates[s])):
        for _ in range(QUOTAS[reason]):
            if not place(reason,set()):
                break
    chosen.update(assigned)
    for g in order:
        if len(chosen)>=sum(QUOTAS.values()):
            break
        chosen.setdefault(g,(representatives[g],'reserve'))
    return {k:reason for k,reason in chosen.values()}


def sweep(trace,truth,random):
    result = []
    for threshold in GRID:
        predictions = {k:decide(t,threshold) for k,t in trace.items()}
        calls = sum(v is not None for v in predictions.values())
        def score(keys):
            return scores((truth[k],predictions[k]) for k in sorted(keys))
        result.append(dict(threshold=threshold,calls=calls,coverage=ratio(calls,len(trace)),
                           labelled=score(truth),random=score(truth.keys() & random)))
    return result
