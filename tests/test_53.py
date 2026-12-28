"""Private development checks. Only invented entities and cached test scores."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmark52 import run as freeze
from benchmark521 import run as diagnose
from classify53 import run
from cohort52 import indexed
from engine53 import profile
from profile51 import digest, write
from tests.rehearsal521 import make
from tests.test_521 import fake
from validation53 import supervised

IT, POWER = 'Software & IT','Energy & utilities'


def company(*texts,name='Example GmbH',form='GmbH',origin='About',top=IT,margin=.012):
    p = dict(key='mock',name=name,lei='example',registry=dict(form=form),
             segments=[dict(text=t,refs=['2']) for t in texts],
             references={'2':dict(origin=origin,source='https://example.invalid/',date='2026-12-10')})
    return profile(p,IT,dict(top=top,margin=margin))


class Decisions(unittest.TestCase):
    def test_type_and_market(self):
        x = company('We develop software for hospitals and medical research.',
                    'We offer B2B SaaS with machine learning.',origin='Product')
        self.assertEqual(x['organization']['type'],'Company')
        self.assertEqual(x['industry']['primary'],IT)
        self.assertEqual(x['industry']['confidence'],'corroborated')
        self.assertIn('AI & ML',x['technical_mentions'])
        self.assertIn('B2B',x['business_model_mentions'])
        self.assertEqual(x['product_service_excerpts'],[0,1])
        self.assertEqual(x['references']['2']['date'],'2026-12-10')
        self.assertFalse(x['production_eligible'])
        self.assertIsNone(x['hiring_status'])

    def test_association(self):
        x = company('Wir vertreten Banken und Versicherungen mit Online-Banking.',
                    name='Bundesverband der Banken e.V.',form='e.V.')
        self.assertEqual(x['organization']['type'],'Association')
        self.assertEqual(x['industry']['primary'],'Professional representation')
        self.assertNotIn('Finance & insurance',x['activity_evidence'])
        x = company('Freight forwarding and logistics',name='Trade Association',form='e.V.')
        self.assertIsNone(x['industry']['primary'])

    def test_form_does_not_determine_activity(self):
        a = company('Wir bieten Girokonten für Firmenkunden an.',form='eG',name='Muster eG',top=POWER)
        self.assertEqual(a['organization']['type'],'Cooperative')
        self.assertEqual(a['industry']['primary'],'Finance & insurance')
        b = company('We award grants for research.',name='University Foundation',form='Stiftung des privaten Rechts')
        self.assertEqual(b['industry']['primary'],'Philanthropy & grants')
        self.assertNotIn('Educational institution',b['organization']['roles'])
        self.assertEqual(company('Bürgeramt und Gemeinderat',name='Gemeinde A',
                         form='Körperschaft des öffentlichen Rechts')['industry']['primary'],'Public administration')

    def test_insufficient_evidence(self):
        for text in ['Menu Home Login Software Contact', 'Privacy policy and online banking',
                     'Investment agreement for our new software development subsidiary',
                     'Investor relations and industrial manufacturing',
                     'We do not offer cloud software.', 'About us', 'We run a new operation']:
            with self.subTest(text=text):
                self.assertEqual(company(text)['industry']['status'],'insufficient_evidence')

    def test_new_industry_not_vetoed_by_old_taxonomy(self):
        x=company('Faustball Bundesliga Turniere',name='Mock e.V.',form='e.V.')
        self.assertEqual(x['industry']['primary'],'Sports & recreation')
        self.assertEqual(x['industry']['semantic_relation'],'unavailable')

    def test_registered_source_and_context(self):
        x=company('We develop software for hospitals.',name='Muster GmbH')
        self.assertEqual(x['organization']['basis'],'registry form')
        self.assertEqual(x['activity_evidence'][IT]['terms'][0]['evidence'],0)
        self.assertNotIn('Health & life sciences', x['activity_evidence'])
        self.assertEqual(x['evidence'][0]['refs'],['2'])

    def test_outside_and_conflict(self):
        self.assertEqual(company('We conduct worship every week.')['industry']['status'],'outside_taxonomy')
        for x in [company('We develop software. We supply electricity tariffs.'),
                  company('We conduct worship. We develop software.'),
                  company('We develop software.',name='Mock e.V.')]:
            self.assertEqual(x['industry']['status'],'ambiguous')
            self.assertIsNone(x['industry']['primary'])

    def test_dedup_and_threshold(self):
        text = 'We offer cloud software services.'
        a,b = company(text),company(text,text)
        self.assertEqual(a['activity_evidence'],b['activity_evidence'])
        self.assertEqual(b['quality']['excluded']['duplicate'],1)
        x = company('Strom Gas Wasser',margin=.005)
        self.assertEqual(x['comparisons']['variants']['e5_010'],POWER)
        self.assertIsNone(x['comparisons']['variants']['e5_005'])
        self.assertEqual(x['industry']['status'],'ambiguous')
        self.assertIsNone(company('No matching evidence here',margin=.99)['industry']['primary'])


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src,self.frozen,self.cache,self.out = [self.root/n for n in ('v51-test','v52-test','v521-test','out')]
        self.seal = make(self.src,(260,15,4,5))
        with patch('models52.embeddings',fake),patch('benchmark521.embeddings',fake):
            lock = freeze(self.src,self.frozen,self.seal,e5=self.root,minilm=self.root)['freeze_sha256']
            self.cache_lock = diagnose(lock,self.cache,parent=self.root)['cache_lock']
        self.cases = indexed(self.cache/'cases.jsonl')
        self.pilot = {k for k,r in self.cases.items() if r['pilot']}
        self.opts = dict(parent=self.root,cache_lock=self.cache_lock)

    def test_offline_export(self):
        before = digest(self.cache/'traces.json')
        with patch('socket.socket',side_effect=AssertionError),patch('models52.embeddings',side_effect=AssertionError):
            result = run(self.out,**self.opts)
        self.assertEqual(result['review_groups'],200)
        self.assertEqual(result['excluded_evaluation'],19)
        self.assertEqual(result['excluded_hold'],5)
        self.assertEqual(sum(result['status'].values()),260)
        self.assertEqual(result['production_writes'],0)
        self.assertIsNone(result['model_selected'])
        self.assertEqual(digest(self.cache/'traces.json'),before)
        profiles = indexed(self.out/'profiles.jsonl')
        self.assertEqual(profiles.keys(),self.cases.keys())
        for name in ['report.html','review.html']:
            page = (self.out/name).read_text(encoding='utf8')
            self.assertNotIn('</script><img',page)
            for k in indexed(self.src/'evaluation_index.jsonl'):
                self.assertNotIn(k,page)
        self.assertNotIn('comparisons',page)
        self.assertNotIn('activity_evidence',page)
        manifest=json.loads((self.out/'manifest.json').read_bytes())
        for name,value in manifest['artefacts'].items():
            self.assertEqual(digest(self.out/name),value)
        with self.assertRaises(ValueError):
            run(self.out,**self.opts)

    def test_pins_and_interrupted(self):
        with self.assertRaises(ValueError):
            run(self.cache/'inside',**self.opts)
        with patch('classify53.dashboard',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            run(self.out,**self.opts)
        self.assertFalse(self.out.exists())
        for file in [self.cache/'traces.json',self.src/'profiles.jsonl',self.frozen/'predictions.jsonl']:
            original = file.read_bytes()
            file.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                run(self.out,cache=self.cache,source=self.src,frozen=self.frozen,**self.opts)
            file.write_bytes(original)

    def answer(self,k,code):
        return dict(key=k,snapshot=self.seal,split='development',version='5.3',reviewer=code,
                    reference='simulated reference',organization='Company',status='classified',primary=IT)

    def test_legacy_is_not_training(self):
        f = self.root/'pilot'
        write(f,[self.answer(k,'AI') for k in sorted(self.pilot)[:20]])
        result = run(self.out,pilot_labels=f,**self.opts)
        self.assertEqual(result['provisional_count'],20)
        self.assertEqual(result['independent_development']['paired'],0)
        run(self.root/'empty',**self.opts)
        self.assertEqual(digest(self.out/'profiles.jsonl'),digest(self.root/'empty'/'profiles.jsonl'))
        f2 = self.root/'invalid'
        write(f2,[self.answer(next(iter(self.cases.keys()-self.pilot)),'AI')])
        with self.assertRaises(ValueError):
            run(self.root/'wrong',pilot_labels=f2,**self.opts)

    def test_independent_reviews(self):
        a,b = self.root/'a',self.root/'b'
        x,y,z = sorted(self.pilot)[:3]
        write(a,[self.answer(x,'A'),self.answer(y,'A'),dict(self.answer(z,'A'),status='ambiguous',primary=None)])
        write(b,[self.answer(x,'B'),dict(self.answer(y,'B'),primary=POWER),
                 dict(self.answer(z,'B'),status='ambiguous',primary=None)])
        with self.assertRaises(ValueError):
            run(self.out,first=a,second=a,**self.opts)
        result = run(self.out,first=a,second=b,**self.opts)['independent_development']
        self.assertEqual((result['paired'],result['agreed'],result['nonclassified_references']),(3,2,1))
        self.assertEqual(result['industry']['profile53']['reviewed'],1)
        self.assertNotIn('methods',result['supervised'])
        wrong = self.root/'bad'
        write(wrong,[self.answer(next(iter(indexed(self.src/'evaluation_index.jsonl'))),'C')])
        with self.assertRaises(ValueError):
            run(self.root/'bad-out',first=a,second=wrong,**self.opts)

    def test_learning(self):
        rows = {str(i):dict(text=('Cloud software data' if i%2 else 'Strom Energie Versorgung')+str(i),
                            group=str(i)) for i in range(31)}
        truth = {str(i):IT if i%2 else POWER for i in range(30)}
        result = supervised(rows,truth)
        if 'methods' in result:
            for m in ['M03','M04']:
                self.assertEqual(result['methods'][m]['reviewed'],30)
        else:
            self.assertIn('unavailable',result['state'])
