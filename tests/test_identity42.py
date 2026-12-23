"""Identity checks against fake transport only."""
import unittest
from unittest.mock import patch

from identity42 import Verifier, assess
from network import Unavailable

ROW = dict(name='Demo Robotics GmbH', lei='529900JDZD3QHC31R763', domain='demo.example',
           reg_no='HRB 33', court='Amtsgericht Regensburg', street='Robotstraße 10',
           postcode='93047', city='Regensburg', parent='Demo Parent AG')
ABSENT = (404,'',b'')
HOME = (200,'',b'<a href="/impressum">Impressum</a>')
PROOF = 'Demo Robotics GmbH Amtsgericht Regensburg HRB 33'


class Identity(unittest.TestCase):
    def probe(self, *answers, row=ROW):
        client = Verifier({})
        with patch.object(client,'_request',side_effect=answers) as mock:
            result = client.verify(row, 'demo.example')
            self.assertEqual(mock.call_count, len(answers))
        return result

    def test_strong_proofs(self):
        for suffix in ['LEI '+ROW['lei'], 'Robotstraße 10, 93047 Regensburg',
                       'Amtsgericht Regensburg HRB 33']:
            result = self.probe(ABSENT, HOME, (200,'',(ROW['name']+' '+suffix).encode()))
            self.assertEqual(result['verdict'], 'verified')
            self.assertEqual(result['proof'], 'https://demo.example/impressum')

    def test_weak_evidence(self):
        for suffix in ['HRB 33', '93047 Regensburg', 'Robotstraße 1, 93047 Regensburg',
                       'Robotstraße 10, 93047 Nürnberg']:
            self.assertFalse(assess(ROW, ROW['name']+' '+suffix)['basis'])
        self.assertFalse(assess(ROW, 'Some other GmbH '+ROW['lei'])['basis'])

    def test_conflicts_veto_home(self):
        for conflict in ['HRB 99','Demo Parent AG','391200K9YOLC74R3Q573','Amtsgericht München HRB 33']:
            result = self.probe(ABSENT, (200,'',PROOF.encode()+HOME[2]), (200,'',conflict.encode()))
            self.assertEqual(result['verdict'], 'conflict')
        self.assertEqual(self.probe(row=dict(ROW,correct='0'))['verdict'],'conflict')

    def test_redirect_is_never_followed(self):
        dest = 'https://group.example/landing'
        result = self.probe(ABSENT, (302,dest+'?private=1',b''))
        self.assertEqual(result['redirects'],[dest])
        self.assertEqual(result['verdict'],'unproven')
        for link in ['http://group.example/', 'https://127.0.0.1/']:
            self.assertEqual(self.probe(ABSENT,(301,link,b''))['redirects'],[])
        policy = self.probe((302,dest,b''))
        self.assertEqual(policy['redirects'],[dest])
        self.assertEqual(policy['category'],'robots_redirect')

    def test_network_policy(self):
        for reply in [(403,'',b''),(429,'',b''),(200,'',b'User-agent: *\nDisallow: /')]:
            self.assertEqual(self.probe(reply)['verdict'],'error')
        result = self.probe(Unavailable('SSL certificate expired'),Unavailable('SSL handshake failure'))
        self.assertEqual(result['verdict'],'error')
        self.assertEqual(result['trace'][-1]['url'],'https://www.demo.example/robots.txt')

    def test_conflicting_address_form_and_multiple_courts(self):
        for text in [PROOF+' Robotstraße 10 10115 Berlin', PROOF+' Amtsgericht München',
                     'Demo Robotics GmbH & Co. KG '+ROW['lei']]:
            self.assertTrue(assess(ROW, text)['conflicts'])
            self.assertFalse(assess(ROW, text)['basis'])

    def test_conflicting_home_cannot_be_overwritten_by_imprint(self):
        result = self.probe(ABSENT,(200,'',b'Other HRB 999'+HOME[2]))
        self.assertEqual(result['verdict'],'conflict')

    def test_redirect_destination_has_own_policy_and_cannot_inherit_proof(self):
        net = Verifier({})
        with patch.object(net,'_request',side_effect=[
                (301,'https://other.example/robots.txt',b''),
                (200,'',b'User-agent: *\nDisallow: /')]) as mock:
            first = net.verify(ROW,'demo.example')
            second = net.verify(ROW,'other.example')
        self.assertEqual(first['category'],'robots_redirect')
        self.assertEqual(second['category'],'robots_denied')
        self.assertEqual([x.args[0].hostname for x in mock.call_args_list],
                         ['demo.example','other.example'])

    def test_hamburg_registry_labels_and_standalone_ag(self):
        row = dict(ROW, name='Be1Eye GmbH', court='Amtsgericht Hamburg', reg_no='HRB 133323',
                   street='Am Neumarkt 30', postcode='22041', city='Hamburg')
        for label in ('Registergericht: AG Hamburg', 'Registergericht Amtsgericht Hamburg',
                      'Amtsgericht Hamburg', 'AG Hamburg', 'Registergericht: Hamburg'):
            result = assess(row, 'Be1Eye GmbH '+label+' HRB 133323')
            self.assertEqual(result['basis'], 'legal name + registration + court', label)
            self.assertEqual(result['conflicts'], [])
        for label in ('Registergericht: AG Kiel', 'AG Kiel', 'Amtsgericht Kiel'):
            result = assess(row, 'Be1Eye GmbH Am Neumarkt 30 22041 Hamburg '+label+' HRB 133323')
            self.assertIn('different court',result['conflicts'])
            self.assertFalse(result['basis'])
        self.assertFalse(assess(dict(row,name='Demo AG'), 'Demo AG Hamburg HRB 133323')['basis'])

    def test_freiburg_address_and_labelled_registration(self):
        row = dict(ROW, name='Unmüssig Timber GmbH', court='Amtsgericht Freiburg', reg_no='HRB 1219',
                   street='Bertoldstr. 44', postcode='79098', city='Freiburg im Breisgau')
        address = 'Bertoldstraße 44 D-79098 Freiburg'
        registry = 'Registry court: AG Freiburg Registration number: 1219'
        for street in ('Bertoldstr. 44','Bertoldstraße 44','Bertoldstrasse 44'):
            result = assess(row, row['name']+' '+street+' D-79098 Freiburg '+registry)
            self.assertIn('full address',result['matches'])
            self.assertIn('registration',result['matches'])
            self.assertTrue(result['basis'])
        for text in (registry, address+' phone 1219', address+' registration number 1219',
                     '79098 Freiburg '+registry):
            self.assertNotIn('registration',assess(row,row['name']+' '+text)['matches'])
        for bad in [registry.replace('1219','1218'), registry+' HRB 123',
                    registry.replace('AG Freiburg','AG Bremen')]:
            result = assess(row,row['name']+' '+address+' '+bad)
            self.assertTrue(result['conflicts'])
            self.assertFalse(result['basis'])
        for bad in ('Bertoldstraße 45 D-79098 Freiburg', 'Bertoldstraße 44 79099 Freiburg',
                    'Bertoldstraße 44 79098 Kiel'):
            result = assess(row,row['name']+' '+bad+' '+registry)
            self.assertTrue(result['conflicts'])
            self.assertFalse(result['basis'])

    def test_legal_note_link_and_label(self):
        row = dict(ROW,name='Kaleidoscube GmbH', court='Amtsgericht Stuttgart', reg_no='HRB 772864')
        for link in ('<a href="/legalnote">Info</a>','<a href="/info">Legal Note</a>'):
            result = self.probe(ABSENT,(200,'',link.encode()),
                                (200,'',b'Kaleidoscube GmbH Amtsgericht Stuttgart HRB 772864'),row=row)
            self.assertEqual(result['verdict'],'verified')
            self.assertEqual(result['trace'][-1]['stage'],'imprint')

    def test_same_address_different_form_and_unrelated_surname(self):
        row = dict(ROW,name='Merkel-Czeschner GbR',reg_no='',court='',street='Oberwaldstr. 4',
                   postcode='76474',city='Au am Rhein')
        result = assess(row,'Merkel-Czeschner GmbH Oberwaldstraße 4 76474 Au am Rhein')
        self.assertIn('different legal form',result['conflicts'])
        self.assertFalse(result['basis'])
        row = dict(ROW,name='Kimmig GmbH',street='Breitstr. 1',postcode='77694',city='Kehl',
                   reg_no='HRB 370499',court='Amtsgericht Freiburg')
        result = self.probe(ABSENT,HOME,(200,'',b'Kimmig Skilehrer Schweiz'),row=row)
        self.assertEqual(result['verdict'],'unproven')
