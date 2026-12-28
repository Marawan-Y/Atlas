"""Offline-only probes. Stub transport below the robots and HTTP policy layers."""
import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import discovery
from network import Unavailable
from v4 import Probe, classify

ROW = dict(lei='DEMO', website='https://demo.example/', domain='demo.example',
           name='Demo Robotics GmbH', namekey='demo robotics gmbh', postcode='93047',
           reg_no='HRB 33', court='Amtsgericht Regensburg', street='Demo Straße 1',
           city='Regensburg', parent='Parent GmbH', brand='DemoTech')
HOME = (200,'',b'<a href="/impressum">Impressum</a>')
IMPRINT = (200,'',b'Demo Robotics GmbH 93047 Regensburg')
ABSENT = (404,'',b'')


class Transport(unittest.TestCase):
    def probe(self, *answers):
        client = Probe({})
        with patch.object(client,'_request',side_effect=answers) as request:
            result = client.evaluate(ROW)
            self.assertEqual(len(answers), request.call_count)
        return result

    def test_canonical_robots_and_imprint(self):
        result = self.probe((301,'https://www.demo.example/robots.txt',b''),
                            (200,'',b'User-agent: *\nAllow: /'), HOME, IMPRINT)
        self.assertEqual(result['verdict'], 'verified')
        self.assertEqual([x['stage'] for x in result['trace']], ['robots','robots','home','imprint'])

    def test_deny_and_backoff(self):
        for response, category in [
            ((200,'',b'User-agent: *\nDisallow: /'),'robots_denied'),
            ((200,'',b'<html>'),'robots_html'),
            ((403,'',b''),'forbidden'), ((429,'',b''),'rate_limit'),
            ((503,'',b''),'service_unavailable'),
            ((301,'/robots.txt',b''),'robots_redirect'),
            ((301,'http://demo.example/robots.txt',b''),'robots_redirect'),
            ((301,'https://other.example/robots.txt',b''),'robots_redirect')]:
            self.assertEqual(self.probe(response)['category'], category)

    def test_exact_hosts_and_malformed_location(self):
        for link in ['https://sub.demo.example/', 'https://other.example/', 'https://[bad']:
            self.assertEqual(self.probe(ABSENT,(301,link,b''))['verdict'], 'error')

    def test_redirect_rechecks_new_policy(self):
        result = self.probe(ABSENT,(301,'https://www.demo.example/',b''),
                            (200,'',b'User-agent: *\nDisallow: /'))
        self.assertEqual(result['category'],'robots_denied')

    def test_tls_recovery_needs_identity(self):
        result = self.probe(Unavailable('SSL: hostname mismatch'),ABSENT,(200,'',b'Other GmbH'))
        self.assertTrue(result['recovered'])
        self.assertEqual(result['trace'][0]['category'],'tls_hostname')
        self.assertEqual(result['canonical'],'https://www.demo.example/')
        self.assertEqual(result['verdict'],'unproven')

    def test_taxonomy(self):
        self.assertEqual(classify('TLSV1_UNRECOGNIZED_NAME'),'tls_sni')
        self.assertEqual(classify('[Errno 11001] getaddrinfo failed'),'dns')
        self.assertEqual(classify('HTTP 404 at demo.example'),'not_found')


class Discovery(unittest.TestCase):
    def test_observed_only_and_collisions(self):
        with tempfile.TemporaryDirectory() as root:
            graph = Path(root)/'vertices.gz'
            graph.write_bytes(gzip.compress(b'1 com.demo-robotics\n2 ai.demotech\n3 de.drs\n4 de.odd\n'))
            rows = [ROW,dict(ROW,lei='TWIN',name='Demo Robotics GmbH & Co. KG'),
                    dict(ROW,lei='DRS',name='Dresden Robot Solutions AG',brand='')]
            facts = list(discovery.vertices(graph,rows))
            self.assertEqual(len(facts),5)
            self.assertTrue(facts[0][2]['ambiguous'])
            self.assertEqual(facts[0][2]['score'],0)
            self.assertEqual(facts[2][2]['basis'],'brand')
            self.assertEqual(facts[-1][2]['basis'],'acronym')

    def test_reverse_imprint_and_parent(self):
        evidence = dict(ROW,url='https://demo.example/impressum',reg_no='HRB33',court='AG Regensburg')
        facts = list(discovery.imprint([ROW],[evidence,dict(evidence,court='Berlin'),
                                               dict(url=evidence['url'],name='Parent GmbH')]))
        self.assertEqual(facts[0][2]['score'],100)
        self.assertEqual(facts[1][2]['score'],0)
        self.assertTrue(facts[2][2]['parent_only'])
        self.assertEqual(facts[2][2]['score'],0)

    def test_lead_counts_only_unblocked_entities(self):
        import json
        rows = [dict(ROW, ordinal=i, lei=str(i), decision='missing', domain='', correct='')
                for i in range(5)]
        rows[-1]['decision'] = 'conflict'
        facts = [('0','a.example',dict(score=10)), ('0','a.example',dict(score=20)),
                 ('1','a.example',dict(score=10)), ('1','b.example',dict(score=10)),
                 ('2','blocked.example',dict(score=30,conflicts=['court'])),
                 ('3','ambiguous.example',dict(score=0))]
        with tempfile.TemporaryDirectory() as root, patch.object(discovery,'vertices',return_value=facts):
            out = Path(root)
            discovery.run(rows,out,graph=out/'mock.gz')
            summary = json.loads((out/'summary.json').read_text())
            self.assertEqual(summary['counts']['new_leads'],2)
            self.assertEqual(summary['counts']['unique_uncontested_new'],1)
            last = json.loads((out/'ranked.jsonl').read_text().splitlines()[-1])
            self.assertEqual(last['ranked'],[])
            self.assertEqual(last['status'],'conflict')
