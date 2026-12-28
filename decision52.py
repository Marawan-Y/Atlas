"""Exploratory development ranking and paired, group-resampled random-sample checks."""
from collections import defaultdict
from random import Random

from cohort52 import require
from compare50 import scores

SIMPLE = ('M01','M02','B00')


def nomination(dev, precision, coverage):
    require((precision is None and coverage is None) or
            (precision is not None and coverage is not None and 0<precision<=1 and 0<coverage<=1),
            'Set both minimum precision and coverage in (0,1] before evaluation')
    eligible = [m for m in dev if m!='M08' and dev[m]['reviewed']]
    order = sorted(eligible,key=lambda m:(-dev[m]['macro_f1'],-(dev[m]['precision'] or 0),m))
    passing = [m for m in order if precision and (dev[m]['precision'] or 0)>=precision
               and dev[m]['coverage']>=coverage]
    reference = next((m for m in passing if m in SIMPLE),None)
    return dict(order=order, precision_floor=precision,coverage_floor=coverage,
                candidate=passing[0] if passing else None, reference=reference)


def paired(keys, truth, rows, predictions, plan):
    candidate, ref = plan['candidate'],plan['reference']
    if not candidate or not ref or not keys or not keys<=truth.keys():
        return dict(state='requires locked candidate, baseline and complete random review')
    groups = defaultdict(list)
    for k in sorted(keys):
        groups[rows[k]['group']].append(k)
    clusters = list(groups.values())
    if len(clusters)<2:
        return dict(state='insufficient groups')
    def assess(sample, method):
        return scores((truth[k],predictions[method][k]) for group in sample for k in group)
    observed = assess(clusters,candidate)
    reference = assess(clusters,ref)
    passed = ((observed['precision'] or 0)>=plan['precision_floor']
              and observed['coverage']>=plan['coverage_floor'])
    rng = Random(52)
    diff = []
    for _ in range(1000):
        sample = rng.choices(clusters,k=len(clusters))
        diff.append(assess(sample,candidate)['macro_f1']-assess(sample,ref)['macro_f1'])
    diff.sort()
    return dict(state='diagnostic only', groups=len(clusters), floors_met=passed,
                macro_f1_delta=round(observed['macro_f1']-reference['macro_f1'],6),
                paired_interval_95=[round(diff[24],6),round(diff[974],6)])
