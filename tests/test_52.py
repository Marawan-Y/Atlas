"""Small synthetic comparison. No business records, network or fitted reference labels."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from audit44 import fingerprint
from benchmark52 import run
from cohort52 import load
from features51 import TAXONOMY
from models52 import folds, weighted
from profile51 import features, write, digest

IT, ENERGY = 'Software & IT','Energy & utilities'


def fixture(root, leak=False):
    root.mkdir()
    profiles, rows, blind, ledger, truth = [], [], [], [], {}
    for i in range(19):
        split = 'development' if i<14 else 'evaluation' if i<18 else 'hold'
        lei = f'sim{i}'
        text = (['We develop cloud software applications and data analytics',
                 'Wir liefern Energie mit Solar und Windkraft',
                 'Wir entwickeln Software und Datenbanken für Cloud Anwendungen',
                 'We supply renewable energy and electricity from solar power'][i%4]+f' product {i}')
        p = dict(name='</script><img src=x>',lei=lei,sector_conflict=i==17,
                 segments=[dict(text=text,language='en' if i%4 in (0,3) else 'de',refs=[0])],
                 references=[dict(origin='about')])
        x = features(p)
        k = p['key'] = fingerprint(['5.1',lei,x])
        group = fingerprint(0 if (leak and i==14) else i//2)
        rows.append(dict(key=k,features=x,split=split,group=group))
        profiles.append(p)
        if split=='evaluation':
            blind.append(dict(key=k,name=p['name'],lei=lei,text=text))
            ledger.append(dict(key=k,random=i!=17,conflict=i==17,v50_key=k if i!=17 else None))
        truth[k] = (split,ENERGY if i%2 else IT)
    for name,data in [('dataset',rows),('profiles',profiles),('evaluation_index',ledger),('review',blind)]:
        write(root/(name+'.jsonl'),data)
    (root/'taxonomy.json').write_text(json.dumps(TAXONOMY))
    write(root/'checksums.jsonl',[dict(file=p.name,sha256=digest(p)) for p in sorted(root.iterdir())])
    seal = digest(root/'checksums.jsonl')
    (root/'summary.json').write_text(json.dumps(dict(version='5.1',profiles=len(rows),groups=10,
        split=Counter(x['split'] for x in rows),checksums_sha256=seal,
        review=dict(random=3,conflicts=1,overlap=0,distinct=4))))
    return seal, truth


class Benchmark(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src, self.out = self.root/'src', self.root/'out'
        self.seal,self.truth = fixture(self.src)

    def labels(self, code, part='evaluation', flip=False, last=False):
        file = self.root/code
        labels = [dict(key=k,snapshot=self.seal,split=s,reviewer=code,
                       reference='simulated reference',primary=y)
                  for k,(s,y) in self.truth.items() if s==part]
        if flip:
            labels[-1]['primary']=IT
        write(file,labels[-1:] if last else labels)
        return file

    def test_blind(self):
        report = run(self.src,self.out,self.seal)
        self.assertEqual(report['compared'],18)
        self.assertIsNone(report['methods']['M01']['random']['precision'])
        self.assertNotEqual(report['methods']['M03']['state'],'ran')
        self.assertIsNone(report['plan']['candidate'])
        self.assertIsNone(report['model_selected'])
        page = (self.out/'evaluation.html').read_text(encoding='utf8')
        for s in ('</script><img','M01','sector_conflict','"random"'):
            self.assertNotIn(s,page)
        self.assertNotIn(list(self.truth)[-1],(self.out/'predictions.jsonl').read_text())
        with self.assertRaises(ValueError):
            run(self.src,self.out)

    def test_integrity(self):
        with self.assertRaises(ValueError):
            run(self.src,self.out,'wrong')
        (self.src/'profiles.jsonl').write_text('')
        with self.assertRaisesRegex(ValueError,'Changed profiles'):
            run(self.src,self.out)
        self.assertFalse(self.out.exists())

    def test_groups(self):
        src=self.root/'leak'
        fixture(src,True)
        with self.assertRaisesRegex(ValueError,'Group leaked'):
            run(src,self.out)
        rows = load(self.src)[1]
        for valid in folds(rows,rows):
            self.assertFalse({rows[k]['group'] for k in valid} &
                             {rows[k]['group'] for k in rows.keys()-set(valid)})

    def test_review_boundaries(self):
        a,b = self.labels('a'),self.labels('b')
        with self.assertRaises(ValueError):
            run(self.src,self.out,train=a)
        with self.assertRaises(ValueError):
            run(self.src,self.out,first=a,second=b)
        with self.assertRaises(ValueError):
            run(self.src,self.out,precision=.9)
        s=run(self.src,self.out)
        dest=self.root/'evaluation'
        opts=dict(frozen=self.out,lock=s['freeze_sha256'],first=a)
        with self.assertRaisesRegex(ValueError,'independent'):
            run(self.src,dest,second=a,**opts)
        (self.out/'predictions.jsonl').write_text('')
        with self.assertRaisesRegex(ValueError,'Changed predictions'):
            run(self.src,dest,second=b,**opts)
        self.assertFalse(dest.exists())

    def test_paired(self):
        s=run(self.src,self.out,train=self.labels('train','development'),precision=.6,coverage=.5)
        self.assertEqual(s['training_records'],14)
        if importlib.util.find_spec('sklearn'):
            for method in ('M03','M04'):
                self.assertEqual(s['methods'][method]['folds'],5)
        opts=dict(first=self.labels('alice'),second=self.labels('bob',flip=True),
                  frozen=self.out,lock=s['freeze_sha256'])
        result=run(self.src,self.root/'partial',**opts)
        self.assertEqual(result['review']['disagreed'],1)
        self.assertEqual(result['methods']['M01']['conflict']['reviewed'],0)
        self.assertEqual(result['methods']['M01']['random']['reviewed'],3)
        self.assertTrue((self.root/'partial'/'adjudicate.html').exists())
        result=run(self.src,self.root/'done',adjudicated=self.labels('third',last=True),**opts)
        self.assertEqual(result['review']['remaining'],0)
        self.assertEqual(result['methods']['M01']['conflict']['reviewed'],1)
        self.assertEqual(result['paired']['groups'],2)
        self.assertIsNone(result['model_selected'])

    def test_abstain_external(self):
        self.assertIsNone(weighted('software energy')[0])
        self.assertIsNone(weighted('not available')[0])
        f=self.root/'external'
        write(f,[dict(key=k,snapshot=self.seal,primary=None) for k,(s,y) in self.truth.items() if s!='hold'])
        result=run(self.src,self.out,llm=f)
        self.assertEqual(result['methods']['M08']['coverage'],0)
        with self.assertRaises(ValueError):
            run(self.src,self.root/'wrong',llm=self.labels('short'))

    def test_auto_location(self):
        from benchmark52 import locate
        with self.assertRaises(ValueError):
            locate(self.root,None)
        self.src.rename(self.root/'v51-sim')
        self.assertEqual(locate(self.root,self.seal),self.root/'v51-sim')

    def test_weight_validation(self):
        from io import BytesIO
        from unittest.mock import patch
        from weights52 import prepare
        dest=self.root/'models'
        with patch('weights52.urlopen',return_value=BytesIO(b'invalid')):
            with self.assertRaisesRegex(ValueError,'digest'):
                prepare(dest)
        self.assertFalse(dest.exists())
