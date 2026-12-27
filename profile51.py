"""WO-013. Prepare private company profiles and a blind benchmark from a frozen V5.0 run."""
import argparse
import hashlib
import json
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import assess50
from audit44 import MANIFEST, fingerprint
from evidence50 import board_key
from features51 import LANGS, REVIEW, TAXONOMY, build, text_key
from registry import ROOT, norm
from report51 import render


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def records(path):
    with path.open(encoding='utf8') as stream:
        for row in stream:
            yield json.loads(row)


def write(path, rows):
    with path.open('x', encoding='utf8', newline='\n') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True)+'\n')


def replay(db, baseline, tmp, expect, conflicts):
    data = json.loads((baseline/'summary.json').read_bytes())
    if data['version'] != '5.0' or data['labels_sha256'] is not None or data['predictions_sha256'] is not None:
        raise ValueError('Select the original unscored V5.0 assessment')
    stamp = datetime.fromisoformat(data['as_of'])
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError('Invalid baseline time')
    if expect is not None and data['classification']['company_text']['rows'] != expect:
        raise ValueError('Unexpected V5.0 text population')
    if conflicts is not None and data['readiness'].get('text with conflict',0) != conflicts:
        raise ValueError('Unexpected V5.0 conflict population')
    # Rebuild from a single snapshot. Never trust a case list or mix later observations into it.
    actual = assess50.assess(db, tmp, stamp, {})
    if any(data.get(k) != v for k,v in actual.items()):
        raise ValueError('Database or baseline changed since V5.0. Preserve both and assess separately.')
    for file in ('cases.jsonl','review.jsonl'):
        if digest(tmp/file) != digest(baseline/file):
            raise ValueError('V5.0 file differs from replay: '+file)
    return actual, stamp


def make_profiles(db, tmp, stamp):
    for case in records(tmp/'cases.jsonl'):
        if not case['text']:
            continue
        lei = case['lei']
        company = db.execute('select * from company where lei=?',(lei,)).fetchone()
        if not case['supported'] or company['status'] != 'active':
            raise ValueError('Unexpected identity')
        facts = db.execute('select * from fact where lei=? order by kind,url,value,basis',(lei,))
        sources = db.execute('select * from evidence where lei=? order by source,source_url,website,industry',(lei,))
        profile = build(case, company, facts, sources, stamp)
        yield profile, case, company


class Groups:
    """Group related examples for evaluation isolation only. Never merge legal identities."""
    def __init__(self):
        self.parents = {}
        self.first = {}

    def root(self, key):
        while self.parents[key] != key:
            self.parents[key] = self.parents[self.parents[key]]
            key = self.parents[key]
        return key

    def add(self, lei, keys):
        if lei in self.parents:
            raise ValueError('Duplicate profile')
        self.parents[lei] = lei
        for kind, value in keys:
            if value:
                prior = self.first.setdefault((kind,value),lei)
                a, b = self.root(lei), self.root(prior)
                self.parents[max(a,b)] = min(a,b)


def features(profile):
    parts = profile['segments']
    text = ' '.join(s['text'] for s in parts)
    channels = {k:' '.join(s['text'] for s in parts if s['language']==k) for k in LANGS}
    documents = Counter()
    for part in parts:
        documents.update(sorted({profile['references'][i]['origin'] for i in part['refs']}))
    return dict(text=text, languages=channels, segments_by_page_type=dict(documents),
                counts=dict(segments=len(parts), words=len(text.split()), characters=len(text)))


def prepare(db, tmp, out, baseline, stamp):
    trial = baseline['classification']['company_text']
    sample, name_review = {}, set()
    for r in records(tmp/'review.jsonl'):
        if r['frame'] == 'company_text':
            sample[r['lei']] = r['key']
        else:
            name_review.add(r['lei'])
    groups = Groups()
    conflicts, ids = set(), {}
    fields, languages, suggestions, excluded = Counter(), Counter(), Counter(), Counter()
    usable = boards = 0
    with (out/'profiles.jsonl').open('x',encoding='utf8',newline='\n') as stream:
        for p, case, company in make_profiles(db,tmp,stamp):
            lei = p['lei']
            x = features(p)
            ids[lei] = fingerprint([TAXONOMY['version'],lei,x])
            group_keys = [('name',company['namekey']), ('domain',case['domain']),
                          ('board',board_key(case['board'])), ('text',text_key(x['text']))]
            if (company['parent'] or '').strip().lower() not in ('','unknown'):
                group_keys.append(('name',norm(company['parent'])))
            group_keys.extend(('segment', text_key(s['text'])) for s in p['segments'] if len(s['text'])>=100)
            groups.add(lei, group_keys)
            if p['sector_conflict']:
                conflicts.add(lei)
            usable += bool(x['text'])
            boards += p['board_review']
            fields.update(k for k,v in p['evidence'].items() if v)
            languages.update(k for k,v in x['languages'].items() if v)
            suggestions.update(sorted({r['dimension'] for r in p['suggestions']}))
            excluded.update(p['exclusions'])
            stream.write(assess50.line(dict(p, key=ids[lei])))
    if (len(ids)!=trial['rows'] or len(sample)!=trial['review_sample'] or not sample.keys()<=ids.keys()
            or len(conflicts)!=baseline['readiness'].get('text with conflict',0)):
        raise ValueError('Cohort mismatch')
    reserved = set(sample) | conflicts
    held_groups = {groups.root(k) for k in reserved | (name_review & ids.keys())}
    blind, ledger, split = [], [], Counter()
    with (out/'dataset.jsonl').open('x',encoding='utf8',newline='\n') as dataset:
        for p in records(out/'profiles.jsonl'):
            lei, key = p['lei'], p['key']
            group = groups.root(lei)
            x = features(p)
            if lei in reserved:
                part = 'evaluation'
            elif group in held_groups or not x['text']:
                part = 'hold'
            else:
                part = 'development'
            split[part] += 1
            dataset.write(assess50.line(dict(key=key, group=fingerprint(group), split=part, features=x)))
            if lei in reserved:
                blind.append(dict(key=key, lei=lei, name=p['name'], text=x['text'],
                                  reference='', reviewer='', status='unresolved', labels=REVIEW))
                ledger.append(dict(key=key, v50_key=sample.get(lei), random=lei in sample,
                                   conflict=lei in conflicts))
    write(out/'review.jsonl',sorted(blind,key=lambda r:r['key']))
    write(out/'evaluation_index.jsonl',ledger)
    if sum(split.values())!=len(ids) or len(blind)!=len(reserved):
        raise ValueError('Split mismatch')
    return dict(profiles=len(ids), usable_text=usable, empty_after_cleaning=len(ids)-usable,
                board_review=boards, language_presence=dict(sorted(languages.items())),
                field_presence=dict(sorted(fields.items())), suggested_dimensions=dict(sorted(suggestions.items())),
                exclusions=dict(sorted(excluded.items())), groups=len({groups.root(k) for k in ids}),
                split=dict(split), review=dict(random=len(sample),conflicts=len(conflicts),
                    overlap=len(sample.keys() & conflicts), distinct=len(blind), labelled=0))


def run(baseline, out, root=ROOT, expect=None, conflicts=None):
    if fingerprint(json.loads((root/'manifest.json').read_bytes())) != MANIFEST:
        raise ValueError('Unexpected source manifest')
    out.mkdir(parents=True,exist_ok=False)
    uri = (root/'state/atlas.db').resolve().as_uri()+'?mode=ro'
    with tempfile.TemporaryDirectory(dir=out) as folder, closing(sqlite3.connect(uri,uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('pragma query_only=on')
        db.execute('begin')
        tmp = Path(folder)
        base, stamp = replay(db, baseline, tmp, expect, conflicts)
        summary = prepare(db,tmp,out,base,stamp)
        summary.update(version='5.1', baseline=base['version'], as_of=base['as_of'],
                       projection=base['projection'], inputs_sha256=base['inputs_sha256'],
                       requests=0, production_writes=0, promoted=0, model_selected=None)
    (out/'taxonomy.json').write_text(json.dumps(TAXONOMY,indent=2),encoding='utf8')
    render(summary,out,records)
    artifacts = {p.name:digest(p) for p in sorted(out.iterdir()) if p.is_file()}
    write(out/'checksums.jsonl', (dict(file=k, sha256=v) for k,v in artifacts.items()))
    summary['checksums_sha256'] = digest(out/'checksums.jsonl')
    (out/'summary.partial').write_text(json.dumps(summary, indent=2), encoding='utf8')
    (out/'summary.partial').rename(out/'summary.json')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',required=True,type=Path,help='original V5.0 output folder')
    parser.add_argument('--out',required=True,type=Path,help='fresh private output folder')
    parser.add_argument('--expect',type=int,help='expected number of profiles')
    parser.add_argument('--conflicts',type=int,help='expected number of sector conflicts')
    args = parser.parse_args()
    print(json.dumps(run(args.baseline,args.out,expect=args.expect,conflicts=args.conflicts),indent=2))
