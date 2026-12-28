"""Descriptive checks on representation and on the frozen V5.3 decisions."""
from collections import Counter, defaultdict
import json
import re

import audit44
from cohort52 import require
from compare50 import ratio
from engine53 import FINANCE, organization
from registry import ROOT

# A shared, deliberately narrow proxy. Never used to infer activity or capability.
NAME = re.compile(r'\b(?:[\w-]*bank(?:en)?|[\w-]*sparkasse\w*|[\w-]*versicherung\w*|'
                  r'[\w-]*pensionskasse\w*|insurance|banking)\b', re.I)


def registry_mix(root=ROOT):
    manifest = json.loads((root / 'manifest.json').read_bytes())
    require(audit44.fingerprint(manifest) == audit44.MANIFEST, 'Wrong registry manifest')
    counts, mix, cues = Counter(), Counter(), 0
    for row in audit44.records(root, manifest):
        item = dict(zip(audit44.FIELDS, row))
        counts[item['status']] += 1
        if item['status'] != 'active':
            continue
        name = item['name']
        form = organization(dict(name=name, registry=dict(form=item['form'])))
        mix[form['type'] or 'unknown'] += 1
        cues += bool(NAME.search(name))
    require(counts == audit44.TOTALS, 'Registry totals changed')
    return dict(n=counts['active'], organization=dict(mix), finance_name_cues=cues,
                manifest=audit44.MANIFEST)


def band(industry):
    return 'finance' if industry == FINANCE else 'other' if industry else 'unresolved'


def describe(items):
    n = len(items)
    scoped = sum(bool(x['capabilities']) for x in items)
    return dict(n=n, any_signal=sum(bool(x['evidence']) for x in items),
                scoped=scoped, scoped_share=ratio(scoped, n),
                role_history=sum(bool(x['historical_domains']) for x in items),
                finance_name_cues=sum(bool(NAME.search(x['name'])) for x in items))


def diagnostics(items, registry):
    segments, forms, reasons = defaultdict(list), defaultdict(list), defaultdict(list)
    cues = Counter()
    for x in items:
        segments[band(x['industry'])].append(x)
        forms[x['organization']].append(x)
        if x['industry'] == FINANCE:
            cues.update(set(x['sector_checks']['finance_terms']))
        if x['industry_status'] == 'insufficient_evidence':
            reasons[x['sector_checks']['gap']].append(x)
    n = len(items)
    finance = segments['finance']
    classified = len(finance) + len(segments['other'])
    composition = {}
    for kind in sorted(set(forms) | set(registry['organization'])):
        subset = forms[kind]
        a = registry['organization'].get(kind, 0)
        f = sum(x['industry'] == FINANCE for x in subset)
        c = sum(x['industry'] is not None for x in subset)
        composition[kind] = dict(active=a, active_share=ratio(a, registry['n']),
                                 development_share=ratio(len(subset), n), classified=c,
                                 finance=f, finance_of_classified=ratio(f, c), **describe(subset))
    return dict(active_registry=registry, by_organization=composition,
                by_industry={k: describe(segments[k]) for k in ('finance', 'other', 'unresolved')},
                insufficient={k: describe(v) for k, v in sorted(reasons.items())},
                finance=dict(proposed=len(finance), classified=classified, share_of_all=ratio(len(finance), n),
                             share_of_classified=ratio(len(finance), classified),
                             m02_also_finance=sum(x['sector_checks']['m02'] == FINANCE for x in finance),
                             m02_total=sum(x['sector_checks']['m02'] == FINANCE for x in items),
                             without_anchor=sum(not x['sector_checks']['finance_anchor'] for x in finance),
                             name_cue_active_share=ratio(registry['finance_name_cues'], registry['n']),
                             name_cue_development_share=ratio(sum(bool(NAME.search(x['name'])) for x in items), n),
                             top_terms=dict(sorted(cues.items(), key=lambda p: (-p[1], p[0]))[:10])))


def audit_sample(items, per_slice=10):
    """Small, reproducible diagnostic review, never an accuracy estimate."""
    seen, selected = set(), {}
    for category, eligible in (
            ('Finance', lambda x: x['industry'] == FINANCE),
            ('Insufficient with signal', lambda x: x['industry_status'] == 'insufficient_evidence' and x['evidence']),
            ('Insufficient without signal', lambda x: x['industry_status'] == 'insufficient_evidence' and not x['evidence']),
            ('Other classified', lambda x: band(x['industry']) == 'other')):
        ordered = sorted((x for x in items if eligible(x)),
                         key=lambda x: audit44.fingerprint(['atlas54', category, x['key']]))
        count = 0
        for x in ordered:
            if x['group'] in seen:
                continue
            seen.add(x['group'])
            selected[x['key']] = category
            count += 1
            if count == per_slice:
                break
    return selected
