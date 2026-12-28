"""WO-005 isolation, recovery and ranking checks."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from quality42 import page_context, priority, recovery
from resolution42 import Runner
from tests.test_resolution42 import fixture, Fake


class Quality(unittest.TestCase):
    def test_context_is_not_identity(self):
        row = dict(name='Demo GmbH',city='Kiel',industry='Robotics',postcode='24103')
        signals = page_context(row,'Demo Robotics at 24103 Kiel')
        self.assertEqual(len(signals),4)
        self.assertGreater(priority(row,'demo-kiel-robotics.de')['points'],
                           priority(row,'a1b.com',True)['points'])
        plan = fixture()
        self.assertEqual(plan.resolve('4')['issue'],'discovery ambiguity')
        for pair in plan.jobs['P3']:
            plan.accept('P3',pair,dict(verdict='unproven',context=signals))
        self.assertIsNone(plan.resolve('4')['selected'])
        for pair in plan.jobs['P3']:
            plan.accept('P3',pair,dict(verdict='verified'))
        result = plan.resolve('4')
        self.assertEqual(result['issue'],'multiple proven domains')
        self.assertEqual(len(result['proven_domains']),2)
        self.assertIsNone(result['selected'])

    def test_resume_order_and_yield(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = fixture()
            r = Runner(p,Path(tmp),Fake())
            for batch in ('P0','P1','P2'):
                for pair in p.jobs[batch]:
                    r.record(batch,pair,dict(verdict='error',category='timeout',seconds=1,stamp='t'))
            self.assertEqual(r.status()['yields']['acronym']['percent'],0)
            self.assertEqual(recovery('connection_reset'),'transient')
            first,second = p.jobs['P3']
            p.quality[second]['points'] = 100
            with patch.object(r,'launch') as launch:
                r.start('P3')
                launch.assert_called_once_with('P3',[second,first],False)
            self.assertEqual(p.jobs['P3'],[first,second])

    def test_review_persists_after_transport_error(self):
        p = fixture()
        pair = p.jobs['P0'][0]
        p.accept('P0',pair,dict(verdict='conflict',reason='different postcode'))
        for verdict in ('review','error'):
            p.accept('P0',pair,dict(verdict=verdict))
            self.assertEqual(p.resolve(pair[0])['issue'],'address review')
            self.assertIsNone(p.resolve(pair[0])['selected'])
        p.accept('P0',pair,dict(verdict='conflict'))
        self.assertEqual(p.resolve(pair[0])['issue'],'legal conflict')
