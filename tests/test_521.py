"""Offline diagnostic invariants. Encoder tests inject controlled scores."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmark52 import run as freeze
from benchmark521 import run
from cohort52 import indexed, load
from diagnostics521 import GRID, ENCODERS, QUOTAS, pairwise, sampling, sweep
from profile51 import digest, write
from tests.rehearsal521 import make

IT, ENERGY = 'Software & IT','Energy & utilities'


def fake(rows, root, method, trace=None):
    predictions = {}
    for k,row in rows.items():
        i = int(row['lei'][9:])
        margin = .0625 if (i%4==0 or i%4==1 and method=='M05') else .015625
        predictions[k] = IT if margin>=.03 else None
        if trace is not None:
            assert row['split']=='development'
            trace[k] = dict(first=.5,second=.5-margin,margin=margin,top=IT,runner=ENERGY,
                            at_limit=False,named_top=ENERGY,named_margin=.015625)
    return predictions,dict(files={},model=method)


class Diagnostics(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src, self.frozen, self.out = [self.root/n for n in ('v51-example','v52-example','pilot')]
        self.seal = make(self.src,(300,10,3,4))
        with patch('models52.embeddings',fake):
            self.lock = freeze(self.src,self.frozen,self.seal,minilm=self.root,e5=self.root)['freeze_sha256']
        self.opts = dict(lock=self.lock,parent=self.root)

    def first(self):
        with patch('benchmark521.embeddings',fake):
            return run(out=self.out,**self.opts)

    def test_blind_and_protected(self):
        before = digest(self.frozen/'predictions.jsonl')
        s = self.first()
        self.assertEqual(s['excluded_evaluation'],13)
        self.assertEqual(s['excluded_hold'],4)
        self.assertEqual(s['sample']['unique_groups'],100)
        self.assertEqual(s['sample']['actual'],QUOTAS)
        self.assertEqual(s['replay_matches'],dict(M05=300,M06=300))
        self.assertEqual(s['thresholds']['M05'][.03],s['calls']['M05'])
        self.assertEqual(s['thresholds']['M05'][0.],300)
        self.assertIsNone(s['threshold_selected'])
        page = (self.out/'review.html').read_text(encoding='utf8')
        for field in ('M05','disagreement','low_margin','</script><img','named_top'):
            self.assertNotIn(field,page)
        data = indexed(self.out/'cases.jsonl')
        _,rows,_ = load(self.src)
        for k,r in rows.items():
            self.assertEqual(k in data,r['split']=='development')
            self.assertEqual(k in page,bool(data.get(k,{}).get('pilot')))
        self.assertEqual(digest(self.frozen/'predictions.jsonl'),before)
        with self.assertRaises(ValueError):
            self.first()

    def test_reuse_and_labels(self):
        s = self.first()
        cache = dict(cache=self.out,cache_lock=s['cache_lock'])
        data = indexed(self.out/'cases.jsonl')
        def label(k):
            return dict(key=k,primary=IT,snapshot=self.seal,split='development',reference='mock',reviewer='A')
        labels = self.root/'labels.jsonl'
        write(labels,[label(k) for k,r in data.items() if r['pilot']=='random'])
        with patch('benchmark521.embeddings',side_effect=AssertionError):
            result = run(out=self.root/'next',labels=labels,**cache,**self.opts)
        self.assertEqual(result['sample']['random_resolved'],40)
        self.assertEqual(result['cache_lock'],s['cache_lock'])
        metrics = json.loads((self.root/'next'/'diagnostics.json').read_bytes())
        self.assertEqual(metrics['models']['M05']['grid'][0]['random']['precision'],1)
        for key in (next(k for k,r in data.items() if not r['pilot']),next(iter(load(self.src)[2]))):
            wrong = self.root/key
            write(wrong,[label(key)])
            with self.assertRaisesRegex(ValueError,'annotation key'):
                run(out=self.root/'wrong',labels=wrong,**cache,**self.opts)
        (self.out/'traces.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'trace cache'):
            run(out=self.root/'wrong',**cache,**self.opts)

    def test_integrity(self):
        with self.assertRaises(ValueError):
            run('wrong',self.out,frozen=self.frozen,parent=self.root)
        with self.assertRaises(ValueError):
            run(out=self.frozen/'inside',**self.opts)
        (self.frozen/'predictions.jsonl').write_text('')
        with self.assertRaisesRegex(ValueError,'Changed predictions'):
            self.first()
        self.assertFalse(self.out.exists())

    def test_mismatch_and_interruption(self):
        def changed(*args,**kwargs):
            result = fake(*args,**kwargs)
            for item in kwargs['trace'].values():
                item['top'],item['runner'] = ENERGY,IT
            return result
        with patch('benchmark521.embeddings',changed),self.assertRaisesRegex(ValueError,'replay differs'):
            run(out=self.out,**self.opts)
        with patch('benchmark521.dashboard',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            self.first()
        self.assertFalse(self.out.exists())

    def test_grid(self):
        trace = {i:dict(top=IT,margin=v) for i,v in enumerate(GRID)}
        values = sweep(trace,{},set())
        self.assertEqual([x['calls'] for x in values],list(range(7,0,-1)))
        self.assertTrue(all(x['random']['precision'] is None for x in values))

    def test_partition(self):
        cases = {i:v for i,v in enumerate([IT,IT,IT,None,None])}
        right = dict(enumerate([IT,ENERGY,None,IT,None]))
        counts = pairwise(dict(x=cases,y=right))['x_y']
        for field in ['same','different','left_only','right_only','neither']:
            self.assertEqual(counts[field],1)
        self.assertEqual(counts['agreement'],.5)

    def test_reserve_and_order(self):
        rows = {k:r for k,r in load(self.src)[1].items() if r['split']=='development'}
        p = {'M01':{k:IT for k in rows}}
        t = {m:{k:dict(margin=.1) for k in rows} for m in ENCODERS}
        sample = sampling(rows,p,t)
        self.assertEqual(len(sample),100)
        self.assertIn('reserve',sample.values())
        self.assertEqual(sample,sampling(dict(reversed(list(rows.items()))),p,t))
        tiny = dict(list(rows.items())[:12])
        self.assertEqual(len(sampling(tiny,p,t)),len({r['group'] for r in tiny.values()}))

    def test_operator_only(self):
        self.first()
        page = (self.out/'cases.html').read_text(encoding='utf8')
        self.assertIn('MiniLM only',page)
        self.assertNotIn('</script><img',page)
        self.assertIn('synthetic299',page)
        self.assertNotIn('synthetic300',page)
        self.assertNotIn('synthetic313',page)
        self.assertNotIn('cases.html',(self.out/'review.html').read_text(encoding='utf8'))
