"""Optional synthetic V5.1-shaped input for an offline V5.2 and V5.2.1 rehearsal."""
from collections import Counter
import json
from pathlib import Path
import sys

from audit44 import fingerprint
from features51 import TAXONOMY
from profile51 import features, digest, write

EXAMPLES = (
    ('de','Wir entwickeln Software und Datenbanken für Logistik und Maschinenbau'),
    ('en','Cloud software for hospital networks and medical research'),
    ('de','Wir liefern Strom und Energie aus Photovoltaik und Windkraft'),
    ('en','We design sensors and robotics for industrial automation and agriculture'),
    ('de','Immobilien und Grundstücke zur Vermietung in der Region'),
    ('en','Please read the privacy policy and cookie settings before continuing'),
    ('und','Novum plus alpha beta gamma delta'),
    ('mixed','Our technology partners und unsere Kunden arbeiten mit uns'),
)


def make(root, sizes=(1741,300,14,10)):
    root.mkdir()
    profiles, rows, blind, ledger = [], [], [], []
    dev, random, conflicts, hold = sizes
    for i in range(sum(sizes)):
        part = 'development' if i<dev else 'evaluation' if i<dev+random+conflicts else 'hold'
        challenge = part=='evaluation' and i>=dev+random
        language, text = EXAMPLES[i%len(EXAMPLES)]
        text = (text+' ')*(1 if i%7 else 5)+str(i)
        lei = f'synthetic{i}'
        p = dict(name='Mock </script><img src=x> '+str(i),lei=lei,sector_conflict=challenge,
                 segments=[dict(text=text,language=language,refs=[0])],references=[dict(origin='about')])
        x = features(p)
        k = p['key'] = fingerprint(['5.1',lei,x])
        group = fingerprint(i-1 if i%2 and i<min(dev,34) else i)
        rows.append(dict(key=k,features=x,split=part,group=group))
        profiles.append(p)
        if part=='evaluation':
            blind.append(dict(key=k,name=p['name'],lei=lei,text=text))
            ledger.append(dict(key=k,random=not challenge,conflict=challenge,v50_key=None if challenge else k))
    for name,data in [('dataset',rows),('profiles',profiles),('evaluation_index',ledger),('review',blind)]:
        write(root/(name+'.jsonl'),data)
    (root/'taxonomy.json').write_text(json.dumps(TAXONOMY))
    write(root/'checksums.jsonl',[dict(file=p.name,sha256=digest(p)) for p in sorted(root.iterdir())])
    seal = digest(root/'checksums.jsonl')
    (root/'summary.json').write_text(json.dumps(dict(version='5.1',profiles=len(rows),
        groups=len({r['group'] for r in rows}), split=Counter(x['split'] for x in rows),checksums_sha256=seal,
        review=dict(random=random,conflicts=conflicts,overlap=0,distinct=len(ledger)))))
    return seal


if __name__=='__main__':
    print(make(Path(sys.argv[1])))
