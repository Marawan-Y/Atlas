"""WO-010 uses synthetic search results only."""
import json
import unittest

from benchmark432 import evaluate
from search432 import capture, make_plan, project, reconcile, unpack

ROW = dict(lei='A', name='Example GmbH', court='Amtsgericht Bonn', reg_no='HRB 321',
           city='Bonn', postcode='53111', street='Platz 2')
NOTICE = 'https://www.one.example/impressum?private=1'
DIRECTORY = 'https://www.wer-zu-wem.de/firma/example'
PROOF = 'Example GmbH Amtsgericht Bonn HRB 321'


def block(url, body):
    return f'Example ({url})\n\ue200genui\ue202{{}}\ue201 {body}\n'


class Discovery(unittest.TestCase):
    def setUp(self):
        self.rows = {str(i):dict(ROW,lei=str(i),name=f'Company {i} GmbH') for i in range(20)}
        self.rows['10'] = ROW
        self.rows['11']['reg_no'] = ' '
        self.entities = {k:dict(name=r['name'],status='missing',selected=None,ranked=[])
                         for k,r in self.rows.items()}
        self.plan,self.owners = make_plan(self.rows,self.entities)
        self.replies = [dict(id=j['id'],status='empty',ms=2,blocks=[]) for j in self.plan['jobs']]

    def bundle(self):
        return capture(self.plan,self.owners,self.rows,self.replies)

    def test_controlled_sample(self):
        self.assertEqual(len(self.replies),29)
        self.assertEqual(set(self.owners.values()),set(list(self.rows)[10:20]))
        self.assertIn('"HRB 321" Bonn',self.plan['jobs'][0]['query'])
        self.assertNotIn('lei',self.plan['jobs'][0])
        self.assertEqual(make_plan(self.rows,self.entities)[0],self.plan)
        self.entities['0']['status']='review'
        with self.assertRaises(ValueError):
            make_plan(self.rows,self.entities)

    def test_reject_partial_duplicate_unknown(self):
        original = self.replies.pop()
        with self.assertRaises(ValueError):
            self.bundle()
        self.replies.append(self.replies[0])
        with self.assertRaises(ValueError):
            self.bundle()
        self.replies[-1] = dict(original,id='unexpected')
        with self.assertRaises(ValueError):
            self.bundle()

    def test_failures_distinct_from_empty_and_reordered_results(self):
        self.replies[0].update(status='error')
        self.replies[1].update(status='received',blocks=['unsupported format'])
        self.replies.reverse()
        bundle = self.bundle()
        _,stats = unpack(self.plan,self.owners,bundle,set())
        self.assertEqual(stats['register']['error'],1)
        self.assertEqual(stats['locality']['unparsed'],1)
        self.assertEqual(stats['directory']['empty'],10)
        bundle['results'].reverse()
        with self.assertRaises(ValueError):
            unpack(self.plan,self.owners,bundle,set())

    def test_hit_budget_and_redaction(self):
        body = 'not a legal notice'
        self.replies[0].update(status='received',blocks=[
            block(NOTICE,PROOF+' confidential')+block(NOTICE,body)*4+block(NOTICE,PROOF)])
        bundle = self.bundle()
        data,stats = unpack(self.plan,self.owners,bundle,set())
        self.assertEqual(stats['register']['hits'],5)
        self.assertEqual(len(data['register']),1)
        self.assertFalse(data['register'][0]['holds'])
        self.assertNotIn('private',json.dumps(bundle))
        self.assertNotIn('confidential',json.dumps(bundle))

    def test_no_pooling_and_no_weak_grounding(self):
        self.replies[0].update(status='received',blocks=[block(NOTICE,'Example GmbH')+
                                block(NOTICE,'Amtsgericht Bonn HRB 321')])
        data,_ = unpack(self.plan,self.owners,self.bundle(),set())
        self.assertTrue(data['register'][0]['holds'])
        self.assertFalse(project(ROW,'https://one.example/grounding','Example GmbH Platz 2 53111 Bonn')[0])
        self.assertFalse(project(ROW,'https://one.example/profile',PROOF)[0])

    def test_directory_has_to_supply_external_website(self):
        for text in ('Mail: info@one.example','Web: www.wer-zu-wem.de','Web: https://one.example@bad.de',
                     'Web: http://www.one.example', 'Website: https://127.0.0.1'):
            self.assertFalse(project(ROW,DIRECTORY,PROOF+'\n'+text)[0])
        links,_ = project(ROW,DIRECTORY,PROOF+'\nWeb: www.one.example')
        self.assertEqual(links[0]['domain'],'one.example')
        self.assertNotIn('HRB',json.dumps(links))
        self.assertTrue(reconcile(links[0],'10','directory',True)['holds'])

    def test_conflicts_and_address_change(self):
        for extra in (' HRB 999',' Platz 3 53111 Bonn',' Hauptweg 5 10117 Berlin'):
            item = project(ROW,NOTICE,PROOF+extra)[0][0]
            reasons = reconcile(item,'10','register',False)['holds']
            self.assertTrue(reasons)
            if 'HRB' not in extra:
                self.assertIn('possible address change',reasons)

    def test_duplicated_domain_negative_review_and_veto(self):
        for idx in (0,1):
            self.replies[idx].update(status='received',blocks=[block(NOTICE,PROOF)])
        data,stats = unpack(self.plan,self.owners,self.bundle(),set())
        pair = ('10','one.example')
        results,score = evaluate(self.entities,set(),data,stats,{pair:0})
        self.assertEqual(len(results),1)
        self.assertEqual(score['screened_review']['precision'],0)
        self.assertEqual(score['combined']['candidates'],0)
        results,score = evaluate(self.entities,{pair},data,stats,{pair:1})
        self.assertIn('rejected match',results[0]['holds'])
        self.assertIsNone(score['screened_review']['precision'])

    def test_competing_domains_and_untrusted_replay(self):
        self.replies[0].update(status='received',blocks=[
            block(NOTICE,PROOF),block('https://two.example/imprint',PROOF)])
        bundle = self.bundle()
        data,stats = unpack(self.plan,self.owners,bundle,set())
        results,score = evaluate(self.entities,set(),data,stats,{('10','one.example'):1})
        self.assertEqual(score['combined']['held'],2)
        self.assertTrue(all('multiple proposed domains' in r['holds'] for r in results))
        bundle['results'][0]['links'][0]['domain']='replacement.example'
        with self.assertRaises(ValueError):
            unpack(self.plan,self.owners,bundle,set())
