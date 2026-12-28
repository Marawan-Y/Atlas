"""Synthetic, disposable V5.1–V5.4 run. No encoder runtime or database access."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from audit44 import fingerprint
import benchmark52
import benchmark521
import capabilities54
import classify53
from features51 import TAXONOMY, build
from profile51 import features, digest, write
from tests.test_521 import fake

STAMP = '2026-12-01T10:00:00+00:00'
TEXT = (
    'Wir bieten Girokonten für Firmenkunden an.',
    'We develop software for hospitals.',
    'We operate in several regions across Europe.',
    'We design sensors and embedded systems for agriculture.',
    'Ordinary information on our organization.',
    'Wir liefern Strom und Energie aus Windkraft.',
    'Für Mitglieder unserer regionalen Initiative.',
    'We provide support to local businesses.',
)


def fixture(i, facts, challenge=False):
    site = f'https://mock{i}.example/'
    name = f'Mock </script><img src=x> {i} GmbH'
    case = dict(lei='synthetic'+str(i), site=site, domain=f'mock{i}.example', checked=STAMP, site_basis='mock',
                board=site+'jobs', board_review=True, board_status='supported for review',
                board_basis='official link', conflict=challenge)
    company = dict(name=name, form='GmbH', uuid='mock', city='Berlin', registry_url='mock', updated=STAMP)
    data = [('Identity', name, 'matched', 'legal name + registration'), *facts]
    rows = [dict(kind=kind, value=value, url=site+kind, last_seen=STAMP,
                 confidence=conf, basis=basis) for kind, value, conf, basis in data]
    return build(case, company, rows, [], None)


def generate(root, sizes=(1741, 300, 14, 10)):
    src, frozen, cache, base = [root / n for n in ('v51-mock', 'v52-mock', 'v521-mock', 'v53-mock')]
    src.mkdir()
    profiles, rows, blind, ledger = [], [], [], []
    dev, random, conflicts, hold = sizes
    for i in range(sum(sizes)):
        part = 'development' if i < dev else 'evaluation' if i < dev+random+conflicts else 'hold'
        challenge = part == 'evaluation' and i >= dev+random
        facts = [('Overview', f'{TEXT[i%8]} Entity sample number {i}.', 'observed', 'excerpt')]
        if i % 3 == 0:
            facts.append(('Team', 'Unser Robotik-Team setzt auf Computer Vision.', 'observed', 'excerpt'))
        if i % 5 == 0:
            facts.append(('Role', 'Cloud Engineer Python', 'observed', 'ATS listing'))
        if i % 6 == 0:
            facts.append(('Product', 'We offer data engineering services.', 'observed', 'excerpt'))
        if i % 11 == 0:
            facts.append(('About', 'Wir nutzen SPS und SCADA im Werk.', 'observed', 'excerpt'))
        if i % 13 == 0:
            facts.append(('Role', 'Embedded Systems Developer', 'signal', 'career link'))
        if i % 7 == 0:
            facts.append(('Technology', 'MQTT', 'signal', 'mention'))
        if part != 'development':
            facts.append(('Team', 'WithheldMarker We develop firmware.', 'observed', 'excerpt'))
        p = fixture(i, facts, challenge)
        x = features(p)
        k = p['key'] = fingerprint(['5.1', p['lei'], x])
        group = fingerprint(i-1 if i%2 and i < min(dev, 34) else i)
        rows.append(dict(key=k, features=x, split=part, group=group))
        profiles.append(p)
        if part == 'evaluation':
            blind.append(dict(key=k, name=p['name'], lei=p['lei'], text=x['text']))
            ledger.append(dict(key=k, random=not challenge, conflict=challenge, v50_key=None if challenge else k))
    for name, data in [('dataset', rows), ('profiles', profiles), ('evaluation_index', ledger), ('review', blind)]:
        write(src / (name+'.jsonl'), data)
    (src / 'taxonomy.json').write_text(json.dumps(TAXONOMY))
    write(src / 'checksums.jsonl', [dict(file=f.name, sha256=digest(f)) for f in sorted(src.iterdir())])
    seal = digest(src / 'checksums.jsonl')
    (src / 'summary.json').write_text(json.dumps(dict(version='5.1', profiles=len(rows),
        groups=len({r['group'] for r in rows}), split=Counter(x['split'] for x in rows), checksums_sha256=seal,
        review=dict(random=random, conflicts=conflicts, overlap=0, distinct=len(ledger)))))
    with patch('models52.embeddings', fake), patch('benchmark521.embeddings', fake):
        lock = benchmark52.run(src, frozen, seal, minilm=root, e5=root)['freeze_sha256']
        pin = benchmark521.run(lock, cache, parent=root)['cache_lock']
    classify53.run(base, pin, parent=root)
    return pin


if __name__ == '__main__':
    with TemporaryDirectory() as tmp, patch('socket.socket', side_effect=AssertionError('Network prohibited')):
        path = Path(tmp)
        key = generate(path)
        out = path / 'result'
        s = capabilities54.run(out, key, parent=path, expect=1741)
        assert s['excluded_evaluation'] == 314 and s['excluded_hold'] == 10
        assert s['entities']['historical_role'] == 349
        assert sum(s['status'].values()) == 1741
        for file, pin in json.loads((out / 'manifest.json').read_bytes())['artefacts'].items():
            assert pin == digest(out / file) and b'WithheldMarker' not in (out / file).read_bytes()
        print(json.dumps(s, indent=2))
