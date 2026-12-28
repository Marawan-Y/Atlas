"""WO-004. Guard against rechecking an unintended pair or losing evidence."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from identity42 import assess
from resolution42 import Runner, failure
from tests.test_resolution42 import fixture
from tests.test_identity42 import ROW
from v4 import classify


class Corrections(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.net=Mock()
        self.runner=Runner(fixture(),self.folder,self.net)

    def test_category_mapping(self):
        for reason,expected in [
            ('Response exceeded size limit','response_too_large'),
            ('Unsupported transfer encoding','content_encoding'),
            ('[WinError 10054]','connection_reset'),
            ('Host requests long delay','crawl_delay'),
            ('Run time budget reached','time_budget'),
            ('HTTP 504 at host','gateway_timeout'),
            ('Remote end closed connection without response','remote_disconnect')]:
            self.assertEqual(classify(reason),expected)
            historical=dict(verdict='error',category='other',reason=reason)
            self.assertEqual(failure(historical)[0],expected)
            self.assertEqual(historical['category'],'other')

    def test_recheck_does_not_replace_original_or_change_other_pair(self):
        self.net.verify.side_effect=[dict(verdict='verified'),dict(verdict='conflict'),
                                     dict(verdict='error',category='timeout')]
        r=self.runner
        r.start('P0')
        r.thread.join()
        token=r.status()['records'][0]['token']
        with self.assertRaises(ValueError):
            r.retry('https://unrelated.example/')
        r.retry(token)
        r.thread.join()
        self.assertEqual(self.net.verify.call_count,3)
        self.assertEqual(self.net.verify.call_args.args[1],'t0-0.example')
        restored=Runner(fixture(),self.folder,self.net)
        with self.assertRaises(ValueError):
            restored.retry(token)
        status=restored.status(full=True)
        self.assertEqual((status['checked'],status['attempts'],status['failed_companies']),(2,3,1))
        self.assertEqual(status['unresolved_checked'],1)
        self.assertEqual(status['entities'][0]['status'],'retained')
        self.assertEqual(status['entities'][1]['status'],'conflict')
        self.assertEqual(status['entities'][0]['ranked'][0]['history'][0]['verdict'],'verified')
        self.assertEqual(status['batches']['P1']['done'],0)

    def test_deny_and_veto_cannot_be_retried(self):
        r=self.runner
        self.net.verify.side_effect=[dict(verdict='error',category='robots_denied'),
                                     dict(verdict='error',category='rate_limit')]
        r.start('P0')
        r.thread.join()
        for item in r.status()['records']:
            self.assertIsNone(item['token'])
        for token in r.tokens.values():
            with self.assertRaises(ValueError):
                r.retry(token)
        self.assertEqual(self.net.verify.call_count,2)

    def test_different_pairs_one_affected_company(self):
        r=self.runner
        for pair in r.plan.jobs['P3']:
            r.record('P3',pair,dict(verdict='error',category='dns',seconds=1,stamp='sample'))
        status=r.status()
        self.assertEqual(status['verdicts']['error'],2)
        self.assertEqual(status['failed_companies'],1)
        self.assertEqual(status['unresolved_checked'],1)

    def test_repeated_redirect_not_double_counted(self):
        r=self.runner
        for _ in range(2):
            r.record('P0',('0','t0-0.example'),dict(verdict='error',category='robots_redirect',
                     redirects=['https://other.example/robots.txt'],seconds=1,stamp='sample'))
        self.assertEqual(len(r.plan.redirects['0']),1)
        self.assertEqual(r.status()['failure_stages'],{'robots':1})
        self.assertEqual(r.status()['failures'],{'robots_external_redirect':1})

    def test_address_range_not_reduced_to_house_number(self):
        row=dict(ROW,street='Robotstr. 10-12')
        self.assertTrue(assess(row,'Demo Robotics GmbH Robotstraße 10-12 93047 Regensburg')['basis'])
        self.assertFalse(assess(row,'Demo Robotics GmbH Robotstraße 10 93047 Regensburg')['basis'])
