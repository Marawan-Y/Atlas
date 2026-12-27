"""Frozen V5.1 inputs. Read only the fields needed for blind company-sector work."""
import json
import re
from statistics import median
from collections import Counter
from pathlib import Path

from audit44 import fingerprint
from features51 import TAXONOMY, text_key
from profile51 import digest, features, records
from taxonomy import SECTORS


def require(ok, message):
    if not ok:
        raise ValueError(message)


def indexed(path, column='key'):
    result = {}
    for item in records(path):
        key = item[column]
        require(key not in result, 'Duplicate '+column+' in '+path.name)
        result[key] = item
    return result


def load(root, expected=None):
    s = json.loads((root/'summary.json').read_bytes())
    seal = digest(root/'checksums.jsonl')
    require(s['version']=='5.1' and seal==s['checksums_sha256'] and
            (expected is None or expected==seal), 'Wrong V5.1 snapshot')
    checks = indexed(root/'checksums.jsonl','file')
    for file in ('dataset.jsonl','profiles.jsonl','evaluation_index.jsonl','review.jsonl','taxonomy.json'):
        require(file in checks and digest(root/file)==checks[file]['sha256'], 'Changed '+file)
    require(json.loads((root/'taxonomy.json').read_bytes())==TAXONOMY, 'Taxonomy mismatch')
    rows = indexed(root/'dataset.jsonl')
    ledger = indexed(root/'evaluation_index.jsonl')
    blind = indexed(root/'review.jsonl')
    require(rows and len(rows)==s['profiles'], 'No V5.1 profiles or wrong count')
    require(Counter(r['split'] for r in rows.values())==s['split'], 'Split totals differ')
    evaluation = {k for k,r in rows.items() if r['split']=='evaluation'}
    require(evaluation and evaluation==ledger.keys()==blind.keys(), 'Review membership changed')
    seen, groups, texts, entities = set(), {}, {}, set()
    for p in records(root/'profiles.jsonl'):
        k = p['key']
        require(k in rows and k not in seen and p['lei'] not in entities, 'Duplicate or unknown profile')
        seen.add(k)
        entities.add(p['lei'])
        r = rows[k]
        x = features(p)
        require(x==r['features'] and k==fingerprint(['5.1',p['lei'],x]), 'Feature key mismatch')
        group, part = r['group'], r['split']
        require(re.fullmatch('[a-f0-9]{64}',group) and part in ('evaluation','development','hold'),
                'Invalid split or group')
        if part!='hold':
            require(groups.setdefault(group,part)==part, 'Group leaked between splits')
            if x['text']:
                require(texts.setdefault(text_key(x['text']),part)==part,'Text leaked between splits')
        if p['sector_conflict']:
            require(k in evaluation,'Missing challenge record')
        if k in evaluation:
            flag, original = ledger[k], blind[k]
            require(type(flag['random']) is bool and type(flag['conflict']) is bool and
                    (flag['random'] or flag['conflict']) and flag['conflict']==p['sector_conflict']
                    and flag['random']==bool(flag['v50_key']), 'Invalid review flags')
            require(original['text']==x['text'] and original['lei']==p['lei']
                    and original['name']==p['name'], 'Review example mismatch')
        r.update(name=p['name'],lei=p['lei'],text=x['text'])
    require(seen==rows.keys(), 'Missing profiles')
    require(len({r['group'] for r in rows.values()})==s['groups'],'Group count mismatch')
    for field, value in [('random',sum(r['random'] for r in ledger.values())),
                         ('conflicts',sum(r['conflict'] for r in ledger.values())),
                         ('overlap',sum(r['random'] and r['conflict'] for r in ledger.values())),
                         ('distinct',len(ledger))]:
        require(s['review'][field]==value, 'Evaluation totals differ')
    return seal, rows, ledger


def quality(rows):
    sizes = sorted(len(r['text'].split()) for r in rows)
    langs = Counter()
    for row in rows:
        channels = row['features']['languages']
        langs.update(k for k,v in channels.items() if v)
    return dict(records=len(sizes), empty=sizes.count(0), under_20_words=sum(n<20 for n in sizes),
                median_words=median(sizes) if sizes else None,
                language_presence=dict(sorted(langs.items())),
                undetermined_only=sum(bool(r['features']['languages']['und']) and not any(
                    r['features']['languages'][k] for k in ('de','en','mixed')) for r in rows),
                possible_boilerplate=sum(bool(re.search(r'\b(cookie\w*|datenschutz\w*|privacy policy|'
                                                        r'javascript|consent)\b',r['text'],re.I)) for r in rows))


def annotations(path, seal, allowed, part):
    if path is None:
        return {}
    result = {}
    for key, r in indexed(Path(path)).items():
        require(key in allowed and r['snapshot']==seal and r['split']==part,
                'Wrong snapshot, split or annotation key')
        require(r['primary'] in SECTORS and all(isinstance(r[k],str) and r[k].strip()
                                                for k in ('reviewer','reference')), 'Invalid label or missing evidence')
        result[key] = (r['primary'], r['reviewer'].strip().casefold())
    return result


def consensus(first, second, adjudicated):
    agreed, disputed = {}, set()
    for k in first.keys() & second.keys():
        a, b = first[k], second[k]
        require(a[1]!=b[1], 'Two independent reviewer codes required')
        if a[0]==b[0]:
            agreed[k]=a[0]
        else:
            disputed.add(k)
    for k,(label,reviewer) in adjudicated.items():
        require(k in disputed and reviewer not in (first[k][1],second[k][1]),
                'Adjudication needs a disagreement and a third reviewer')
        agreed[k]=label
    return agreed, len(disputed)
