"""Private development-only comparison. Never fit the V5.2.2 provisional labels."""
from collections import Counter, defaultdict

from audit44 import fingerprint
from cohort52 import indexed, require
from compare50 import scores, ratio
from models52 import folds, sparse
from taxonomy53 import ACTIVITIES, FORMS, STATUSES


def queue(rows, pilot):
    """Keep the original pilot, then add a deterministic group-disjoint extension."""
    groups = {rows[k]['group'] for k in pilot}
    require(len(groups)==len(pilot),'Repeated pilot group')
    selected = set(pilot)
    for k in sorted(rows,key=lambda k:fingerprint(['53-extension',k])):
        if len(selected)>=len(pilot)+100:
            break
        if rows[k]['group'] not in groups:
            selected.add(k)
            groups.add(rows[k]['group'])
    return selected


def review(path, seal, allowed):
    answers = indexed(path)
    for k,r in answers.items():
        require(k in allowed and r['snapshot']==seal and r['split']=='development' and
                r['version']=='5.3', 'Review cohort mismatch')
        require(r['status'] in STATUSES and (r['organization'] is None or r['organization'] in FORMS),
                'Unknown organization or status')
        require(r['primary'] in ACTIVITIES if r['status']=='classified' else r['primary'] is None,
                'Only classified rows can have an activity')
        require(all(isinstance(r[field],str) and r[field].strip() for field in ('reviewer','reference')),
                'Reviewer and independent evidence required')
    return answers


def compare(profiles,truth):
    predictions = {
        'M02':lambda p:p['comparisons']['m02'],
        'E5_005':lambda p:p['comparisons']['e5']['e5_005'],
        'E5_010':lambda p:p['comparisons']['e5']['e5_010'],
        'rules53':lambda p:p['comparisons']['variants']['rules'],
        'combined_005':lambda p:p['comparisons']['variants']['e5_005'],
        'combined_010':lambda p:p['comparisons']['variants']['e5_010'],
        'profile53':lambda p:p['industry']['primary']}
    result = {}
    for method,fn in predictions.items():
        pairs = [(truth[k],fn(profiles[k])) for k in sorted(truth)]
        stats = scores(pairs)
        stats['changes_from_m02'] = dict(
            recovered=sum(fn(profiles[k])==y!=predictions['M02'](profiles[k]) for k,y in truth.items()),
            lost=sum(fn(profiles[k])!=y==predictions['M02'](profiles[k]) for k,y in truth.items()))
        result[method] = stats
    return result


def supervised(rows,truth):
    groups = defaultdict(set)
    for k,y in truth.items():
        groups[y].add(rows[k]['group'])
    # Operational floor for an exploratory run, not statistical qualification.
    if len(groups)<2 or min(map(len,groups.values()))<5 or len(rows)==len(truth):
        return dict(state='need two or more classes and at least five agreed groups per observed class')
    if any({truth[k] for k in truth.keys()-set(valid)}!=set(groups) for valid in folds(rows,truth)):
        return dict(state='insufficient fold diversity')
    result = {}
    for method in ('M03','M04'):
        try:
            predictions,info = sparse(rows,truth,method)
        except ImportError:
            return dict(state='optional scikit-learn unavailable')
        result[method] = dict(**info,**scores((y,predictions[k]) for k,y in truth.items()))
    return dict(state='exploratory grouped out-of-fold only',methods=result)


def evaluate(rows,profiles,seal,allowed,first,second):
    if not first and not second:
        return dict(paired=0,agreed=0,supervised=dict(state='awaiting independent development review'))
    require(first and second,'Both independent review files required')
    a,b = [review(path,seal,allowed) for path in (first,second)]
    ids = [{r['reviewer'].strip().casefold() for r in answers.values()} for answers in (a,b)]
    require(not ids[0]&ids[1],'Reviewer codes must be disjoint')
    common = a.keys() & b.keys()
    agreed,orgs,truth = {},{},{}
    for k in sorted(common):
        x,y = a[k],b[k]
        if x['organization'] and x['organization']==y['organization']:
            orgs[k]=x['organization']
        if (x['primary'],x['status'])==(y['primary'],y['status']):
            agreed[k]=x['status']
            if x['primary']:
                truth[k]=x['primary']
    unclassified = agreed.keys()-truth.keys()
    return dict(paired=len(common),agreed=len(agreed),agreement=ratio(len(agreed),len(common)),
                organization=scores((y,profiles[k]['organization']['type']) for k,y in orgs.items()),
                status_counts=dict(Counter(agreed.values())),
                exact_status=sum(profiles[k]['industry']['status']==s for k,s in agreed.items()),
                forced_calls=sum(profiles[k]['industry']['primary'] is not None for k in unclassified),
                nonclassified_references=len(unclassified),industry=compare(profiles,truth),
                supervised=supervised(rows,truth))
