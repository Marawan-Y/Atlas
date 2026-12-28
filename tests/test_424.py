"""WO-007 regression checks. Mocked worker only; no external traffic."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from resolution42 import Runner
from tests.test_423 import pilot
from tests.test_resolution42 import fixture, Fake


class PilotClosure(unittest.TestCase):
    def test_completed_cohort_does_not_expand_or_report_held_eta(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            r = Runner(pilot(),path,Fake())
            tokens = [i['token'] for i in r.preview('P3')['items'] if i['token']]
            with patch.object(r.verifier,'verify',return_value=dict(verdict='unproven')):
                r.start('P3',tokens,50)
                r.thread.join()
            r = Runner(pilot(),path,Fake())
            s = r.status()
            self.assertEqual(s['pilot'],dict(total=50,done=50,held=6,complete=True,
                                             verdicts={'unproven':50}))
            self.assertEqual(s['batches']['P3']['eta'],0)
            self.assertFalse(any(i['token'] for i in r.preview('P3')['items']))
            self.assertTrue(r.preview('Aliases')['locked'])
            self.assertEqual(s['promoted'],0)

    def test_court_review_requires_category_specific_action_and_preserves_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            plan = fixture()
            plan.rows['0'].update(court='Amtsgericht Frankfurt am Main',reg_no='HRB 33')
            r = Runner(plan,path,Fake())
            result = dict(verdict='review',category='ambiguous_court',
                          proof='https://t0-0.example/',reason='ambiguous Frankfurt court',
                          basis='legal name + registration', evidence=[
                              dict(url='https://t0-0.example/',conflicts=['ambiguous Frankfurt court'])])
            with patch.object(r.verifier,'verify',return_value=result):
                token = r.preview('P0')['items'][0]['token']
                r.start('P0',[token],1)
                r.thread.join()
            record = r.status()['records'][0]
            info = record['review']
            self.assertEqual(info['registry'],'Amtsgericht Frankfurt am Main HRB 33')
            self.assertEqual(info['discrepancy_sources'],[result['proof']])
            with self.assertRaises(ValueError):
                r.annotate(info['token'],'confirmed discrepancy')
            r.annotate(info['token'],'confirmed ambiguity')
            self.assertIsNone(r.plan.resolve('0')['selected'])
            with self.assertRaises(ValueError):
                r.annotate(info['token'],'reject match')
            r.annotate(r.status()['records'][0]['review']['token'],'reject match')
            with self.assertRaises(ValueError):
                r.retry(record['token'])
            # Restart reads the original attempt and append-only decisions.
            new_plan = fixture()
            new_plan.rows['0'].update(court='Amtsgericht Frankfurt am Main',reg_no='HRB 33')
            resumed = Runner(new_plan,path,Fake())
            s = resumed.status(full=True)
            self.assertEqual(s['records'][0]['review']['decision']['action'],'reject match')
            self.assertEqual(s['records'][0]['verdict'],'review')
            self.assertEqual(s['checked'],1)
            self.assertEqual(s['attempts'],1)
            self.assertEqual(s['promoted'],0)
            with closing(sqlite3.connect(path/'before-424.sqlite')) as db:
                self.assertEqual(db.execute('pragma integrity_check').fetchall(),[('ok',)])

    def test_discrepancy_page_is_not_replaced_by_legal_proof_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Runner(fixture(),Path(tmp),Fake())
            result = dict(verdict='review',category='address_mismatch',
                proof='https://t0-0.example/imprint',basis='legal name + registration + court',
                evidence=[dict(url='https://t0-0.example/',conflicts=['different postcode']),
                          dict(url='https://t0-0.example/imprint',conflicts=[])])
            with patch.object(r.verifier,'verify',return_value=result):
                r.start('P0',[r.preview('P0')['items'][0]['token']],1)
                r.thread.join()
            info = r.status()['records'][0]['review']
            self.assertEqual(info['proof'],result['proof'])
            self.assertEqual(info['discrepancy_sources'],['https://t0-0.example/'])
