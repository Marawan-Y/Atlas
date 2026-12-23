"""WO-005 identity regression fixtures. All transport is mocked."""
import unittest
from unittest.mock import patch

from identity42 import Verifier, assess
from tests.test_identity42 import ABSENT, ROW


def html(text):
    return 200, '', text.encode()


class Identity422(unittest.TestCase):
    def probe(self, row, *pages):
        client = Verifier({})
        with patch.object(client, '_request', side_effect=[ABSENT,*pages]) as raw:
            result = client.verify(row, 'demo.example')
        self.assertEqual(raw.call_count, len(pages)+1)
        return result

    def test_frankfurt_and_corporate_suffix(self):
        row = dict(ROW, name='LUXION AG', court='Amtsgericht Frankfurt am Main', reg_no='HRB 83599')
        for court in ('Amtsgericht Frankfurt a.M.', 'Registry court AG Frankfurt/Main',
                      'Local Court of Frankfurt am Main', 'AG Frankfurt a. M.'):
            case = assess(row,'LUXION AG '+court+' HRB 83599')
            self.assertEqual(case['basis'],'legal name + registration + court', court)
        self.assertFalse(assess(row,'LUXION AG Frankfurt am Main HRB 83599')['basis'])
        for court in ('AG Frankfurt (Oder)', 'Amtsgericht Frankfurt an der Oder'):
            self.assertIn('different court',assess(row,'LUXION AG '+court+' HRB 83599')['conflicts'])

    def test_berlin_suffix_only_with_appropriate_court(self):
        row = dict(ROW,name='Talberg GmbH',court='Amtsgericht Berlin-Charlottenburg',reg_no='HRB 164063')
        for court in ('AG Charlottenburg','District Court Berlin-Charlottenburg',
                      'Registergericht Amtsgericht Charlottenburg (Berlin)'):
            text = 'Talberg GmbH '+court+' HRB 164063 B'
            self.assertTrue(assess(row,text)['basis'],court)
        for text in ('AG Hamburg HRB 164063 B','AG Charlottenburg HRA 164063 B',
                     'HRB 164063 B','AG Charlottenburg HRB 164063 C'):
            self.assertFalse(assess(row,'Talberg GmbH '+text)['basis'])
        self.assertIn('other registration',assess(ROW,'Demo Robotics GmbH AG Regensburg HRB 33 B')['conflicts'])

    def test_address_change_requires_review_and_strong_id(self):
        for row, address in [
            (dict(ROW,name='Born Originals GmbH',street='Oranienburger Straße 13',postcode='26386',
                  city='Wilhelmshaven',court='Amtsgericht Oldenburg',reg_no='HRB 215805'),
             'Oranienburger Straße 13 26389 Wilhelmshaven'),
            (dict(ROW,name='ion2s GmbH',street='Hilpertstraße 1',postcode='64295',
                  city='Darmstadt',court='Amtsgericht Darmstadt',reg_no='HRB 86719'),
             'Hilpertstraße 2 64295 Darmstadt')]:
            home = html(address+' <a href="/info">Impressum</a>')
            proof = ' '.join((row['name'],row['court'],row['reg_no']))
            result = self.probe(row,home,html(proof))
            self.assertEqual(result['verdict'],'review')
            self.assertEqual(result['category'],'address_mismatch')
            self.assertEqual(len(result['evidence']),2)
            self.assertEqual(self.probe(row,html(address+' '+proof))['verdict'],'review')
            for invalid in [row['name'],proof+' HRB 9999',proof+' Amtsgericht Bonn']:
                self.assertEqual(self.probe(row,home,html(invalid))['verdict'],'conflict')

    def test_observed_only_contact_bridge(self):
        home = html('<a href="https://else.example/impressum">Imprint</a><a href="/about">About</a>')
        contact = html('<a href="/details">Anbieterkennzeichnung</a>')
        proof = html('Demo Robotics GmbH AG Regensburg HRB 33')
        result = self.probe(ROW,home,contact,proof)
        self.assertEqual(result['verdict'],'verified')
        self.assertEqual([x['stage'] for x in result['trace']],['robots','home','contact','imprint'])
        self.assertEqual(self.probe(ROW,home,html('<a href="/contact">Contact</a>'))['verdict'],'unproven')
        self.assertEqual(self.probe(ROW,home,(403,'',b''))['verdict'],'error')
        self.assertEqual(self.probe(ROW,home,html('HRB 9999'))['verdict'],'conflict')

    def test_parked_unrelated_and_unknown_are_not_proof(self):
        for text,kind in [('This domain is for sale','parked'),('Other Services GmbH','unrelated'),
                          ('Welcome','')]:
            result = self.probe(ROW,html(text))
            self.assertEqual(result['verdict'],'unproven')
            self.assertEqual(result.get('category',''),kind)

    def test_expanded_register_label(self):
        for label in ('HR Abteilung B, Nr. 33','Handelsregister Abt. B 33'):
            self.assertTrue(assess(ROW,'Demo Robotics GmbH AG Regensburg '+label)['basis'])
        self.assertIn('other registration',assess(ROW,
            'Demo Robotics GmbH AG Regensburg HR Abteilung A Nr. 33')['conflicts'])

    def test_disconnect_recovery_is_bounded(self):
        from network import Unavailable
        lost = Unavailable('Remote end closed connection without response')
        result = self.probe(ROW,lost,html('Welcome'))
        self.assertEqual(result['trace'][1]['retry'],'remote_disconnect')
        self.assertEqual(result['verdict'],'unproven')
        self.assertEqual(self.probe(ROW,lost,lost)['verdict'],'error')
        self.assertEqual(self.probe(ROW,(429,'',b''))['verdict'],'error')
