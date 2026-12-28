"""WO-017. Offline technical intelligence on the complete frozen development split."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit44 import fingerprint
from bias54 import audit_sample, diagnostics, registry_mix
from classify53 import inputs, summarize as summarize53
from cohort52 import indexed, require
from engine53 import FINANCE, profile as profile53
from evidence54 import extract
from profile51 import digest, records, write
from report54 import render
from technical54 import DOMAINS, LEVELS, SCOPED


def read(path):
    return json.loads(path.read_bytes())


def locate(parent, lock):
    for path in sorted(parent.glob('v53*/manifest.json'), reverse=True):
        data = read(path)
        if data.get('version') == '5.3' and data.get('cache_lock') == lock:
            return path.parent
    raise ValueError('Missing matching V5.3 export. Supply --baseline with the original folder.')


def verify_baseline(base, meta, rows):
    manifest = read(base / 'manifest.json')
    require(manifest['version'] == '5.3' and all(manifest[k] == v for k, v in meta.items()),
            'Wrong V5.3 inputs or partitions')
    hashes = manifest['artefacts']
    for name in ('profiles.jsonl', 'summary.json', 'taxonomy.json', 'report.html', 'review.html'):
        require(digest(base / name) == hashes[name], 'V5.3 file changed: ' + name)
    profiles = indexed(base / 'profiles.jsonl')
    require(profiles.keys() == rows.keys(), 'Development membership differs')
    summary = read(base / 'summary.json')
    expected = dict(**meta, **summarize53(profiles), version='5.3', requests=0,
                    production_writes=0, promoted=0, model_selected=None)
    require(all(summary[k] == v for k, v in expected.items()), 'V5.3 totals changed')
    return profiles


def sector_checks(old):
    sig = old['activity_evidence']
    finance = sig.get(FINANCE, {})
    gap = None
    if old['industry']['status'] == 'insufficient_evidence':
        if not old['quality']['kept']:
            gap = 'no retained industry clause'
        elif not sig:
            gap = 'retained text without industry terms'
        else:
            gap = 'terms below decision requirements'
    return dict(gap=gap, m02=old['comparisons']['m02'], finance_anchor=finance.get('anchor', False),
                finance_terms=sorted({t['term'].casefold() for t in finance.get('terms', [])}),
                industry_reason=old['industry']['reason'])


def combine(old, result, refs):
    levels = result['by_level']
    if result['capabilities']:
        status = 'attributed'
    elif result['historical_domains']:
        status = 'role_without_attribution'
    elif levels:
        status = 'weak_only'
    else:
        status = 'no_signal'
    return dict(version='5.4', key=old['key'], lei=old['lei'], name=old['name'],
                snapshot=old['snapshot'], split='development', group=old['group'],
                organization=old['organization']['type'] or 'unknown',
                industry=old['industry']['primary'], industry_status=old['industry']['status'],
                sector_checks=sector_checks(old), status=status, **result,
                references={rid: refs[rid] for e in result['evidence'] for rid in e['refs']},
                active_recruitment=None, production_eligible=False)


def coverage(items):
    def count(domain=None):
        def match(x, levels):
            return any(d for level in levels for d in x['by_level'].get(level, {})
                       if domain is None or d == domain)
        return dict(any_signal=sum(match(x, LEVELS) for x in items),
                    attributed=sum(match(x, SCOPED) for x in items),
                    **{l: sum(match(x, (l,)) for x in items) for l in LEVELS})
    counter = Counter()
    for x in items:
        counter.update(x['suppressed'])
    return dict(status=dict(Counter(x['status'] for x in items)), entities=count(),
                domains={d: count(d) for d in DOMAINS}, suppressed=dict(counter),
                unresolved_industry_with_attribution=sum(
                    not x['industry'] and bool(x['capabilities']) for x in items))


def audit_entry(x, old, source, category):
    # Include frozen activity context even for profiles without a technical hit.
    if category == 'Finance':
        indices = sorted({t['evidence'] for t in old['activity_evidence'][FINANCE]['terms']})
    else:
        indices = list(range(min(2, len(old['evidence']))))
    clips = [dict(excerpt=old['evidence'][i]['excerpt'],
                  sources=[old['references'][str(r)] for r in old['evidence'][i]['refs']]) for i in indices]
    if not clips:
        clips = [dict(excerpt=s['text'], sources=[source['references'][r] for r in s['refs']])
                 for s in source['segments'][:2]]
    return dict(key=x['key'], group=x['group'], category=category, industry=x['industry'],
                status=x['industry_status'], checks=x['sector_checks'], context=clips)


def run(out, cache_lock, baseline=None, cache=None, source=None, frozen=None,
        expect=None, parent=Path('output')):
    require(not out.exists() and not out.is_symlink(), 'Use a fresh destination')
    base = baseline or locate(parent, cache_lock)
    paths, meta, rows, m02, traces, _ = inputs(parent, cache_lock, cache, source, frozen)
    require(expect is None or expect == len(rows), 'Unexpected development count')
    require(not any(out.resolve().is_relative_to(p.resolve()) for p in (base, *paths)),
            'Output inside frozen inputs')
    meta_files = [base / 'manifest.json', base / 'profiles.jsonl', base / 'summary.json',
                  paths[0] / 'traces.json', paths[1] / 'checksums.jsonl', paths[1] / 'profiles.jsonl',
                  paths[2] / 'freeze.json', paths[2] / 'predictions.jsonl']
    pins = [digest(p) for p in meta_files]
    old = verify_baseline(base, meta, rows)
    checks = indexed(paths[1] / 'checksums.jsonl', 'file')
    require(pins[3:7] == [cache_lock, meta['snapshot'], checks['profiles.jsonl']['sha256'], meta['freeze']],
            'Unexpected input hashes')
    profiles = {}
    for p in records(paths[1] / 'profiles.jsonl'):
        k = p['key']
        if k not in rows:
            continue
        replay = profile53(p, m02[k], traces[k])
        replay.update(version='5.3', snapshot=meta['snapshot'], split='development', group=rows[k]['group'])
        require(replay == old[k], 'V5.3 development profile differs from frozen replay')
        # Industry and organization are attached only after technical extraction.
        profiles[k] = combine(replay, extract(p), p['references'])
    require(profiles.keys() == rows.keys(), 'Incomplete technical cohort')
    items = [profiles[k] for k in sorted(profiles)]
    selected = audit_sample(items)
    sample = {p['key']: audit_entry(profiles[p['key']], old[p['key']], p, selected[p['key']])
              for p in records(paths[1] / 'profiles.jsonl') if p['key'] in selected}
    require(sample.keys() == selected.keys(), 'Missing diagnostic rows')
    bias = diagnostics(items, registry_mix())
    summary = dict(version='5.4', **meta, baseline_manifest=pins[0], **coverage(items),
                   finance=bias['finance'], by_industry=bias['by_industry'],
                   insufficient=bias['insufficient'], review=dict(Counter(selected.values())),
                   active_recruitment=None, independent_precision=None, model_selected=None,
                   production_writes=0, promoted=0, requests=0)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        dest = Path(temp) / 'complete'
        dest.mkdir()

        def save(name, value):
            (dest / name).write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2),
                                     encoding='utf8', newline='\n')
        write(dest / 'profiles.jsonl', items)
        write(dest / 'audit.jsonl', (sample[k] for k in selected))
        save('taxonomy.json', dict(domains=DOMAINS, levels=LEVELS, attributed=SCOPED,
                                   active_recruitment='Not evaluated offline'))
        save('bias.json', bias)
        save('summary.json', summary)
        render(dest / 'report.html', items, summary, bias, sample)
        save('manifest.json', dict(version='5.4', **meta, baseline_manifest=pins[0],
             baseline_profiles=pins[1], source_profiles=pins[5], registry=bias['active_registry']['manifest'],
             audit_fingerprint=fingerprint(selected),
             artefacts={p.name: digest(p) for p in dest.iterdir()},
             code={n: digest(Path(__file__).with_name(n)) for n in
                   ('capabilities54.py', 'technical54.py', 'evidence54.py', 'bias54.py', 'report54.py',
                    'classify53.py', 'engine53.py', 'taxonomy53.py', 'cohort52.py', 'audit44.py')}))
        require([digest(p) for p in meta_files] == pins, 'Input changed during export')
        require(not out.exists() and not out.is_symlink(), 'Output already in use')
        dest.rename(out)
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache-lock', required=True, help='Original V5.2.1 cache_lock')
    parser.add_argument('--expect', type=int, help='Expected number of development profiles')
    for arg in ('out', 'baseline', 'source', 'frozen', 'cache'):
        parser.add_argument('--' + arg, type=Path, required=arg == 'out')
    print(json.dumps(run(**vars(parser.parse_args())), indent=2))
