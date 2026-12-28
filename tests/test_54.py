"""WO-017. Offline fixtures with untrusted excerpts and controlled traces."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bias54 import audit_sample, diagnostics
from capabilities54 import run, read, coverage
from cohort52 import indexed
from evidence54 import extract
from profile51 import digest, write, records
from technical54 import DOMAINS
from tests.rehearsal54 import fixture, generate, STAMP


def text(value, kind='Overview'):
    return (kind, value, 'observed', 'excerpt')


def result(*facts):
    return extract(fixture(1, facts))


def levels(s, term):
    return {e['level'] for e in s['evidence'] if e['term'] == term}


class Evidence(unittest.TestCase):
    def test_domain_examples(self):
        parts = ['Wir entwickeln Künstliche Intelligenz', 'We use SQL', 'Our team builds Python tools',
                 'Our robotics team', 'We sell PLC systems', 'We develop firmware', 'We offer OpenCV services',
                 'Wir fertigen Leiterplatten', 'Wir nutzen CNC', 'We operate Kubernetes clusters',
                 'We use MQTT', 'Our R&D team']
        for d, phrase in zip(DOMAINS, parts, strict=True):
            with self.subTest(d=d):
                self.assertIn(d, result(text(phrase))['capabilities'])

    def test_same_tool_distinct_roles(self):
        s = result(text('Our robotics team develops Python services.', 'Team'),
                   text('Wir verwenden Python im Werk.'),
                   text('We offer Python services.', 'Product'),
                   text('We use Python in the lab.', 'News'),
                   ('Role', 'Python engineer', 'observed', 'ATS listing'),
                   ('Role', 'Python developer', 'signal', 'career link'))
        self.assertEqual(levels(s, 'Python'), {'product', 'internal', 'operational', 'mention',
                                               'historical_role', 'role_link'})
        self.assertEqual(s['historical_domains'], ['Software engineering'])
        self.assertEqual(levels(s, 'Robotics'), {'internal'})

    def test_chemical_and_navigation_ambiguity(self):
        for v in ['AGV Vorstand Geschäftsführung', 'A firm called Example PLC', 'Please enable JavaScript',
                  'Ihr Browser unterstützt JavaScript nicht', 'We use marketing automation',
                  'We offer 10 ML plastic bottles', 'SAP SE in Germany', 'Firmware? No firmware.',
                  'Wir haben keine Roboter', 'We never develop AI', 'An email at python@example.org']:
            with self.subTest(v=v):
                self.assertFalse(result(text(v))['capabilities'])
        self.assertFalse(result(text('AGV Vorstand Geschäftsführung'))['evidence'])
        self.assertFalse(result(text('Please enable JavaScript'))['evidence'])
        self.assertEqual(levels(result(text('We operate an AGV fleet.')), 'Mobile robots'), {'operational'})

    def test_irrelevant_context(self):
        for v in ['We buy products from partners using AI', 'Our customers operate robots.',
                  'Unsere Mitglieder nutzen Cloud Services', 'We invest in robotics.',
                  'We do not use AI.', 'Wir planen KI zu nutzen.', 'We offer courses for AI.',
                  'Our team attended a talk on AI.', 'We will build robots.',
                  'Do we use Python?', 'Our team no longer uses sensors.']:
            with self.subTest(v=v):
                self.assertFalse(result(text(v))['capabilities'])
        s = result(text('We use Python and our customers use AI.'))
        self.assertEqual(s['capabilities'], ['Software engineering'])
        self.assertFalse(levels(s, 'AI'))
        self.assertEqual(levels(result(text('We use AI to build cloud services')), 'Cloud'), {'mention'})

    def test_development_action_and_case(self):
        s = result(text('Wir entwickeln Software. We develop AI software. We use C++ and C#.'))
        for term in ('AI', 'Software engineering'):
            self.assertEqual(levels(s, term), {'internal'})
        for term in ('C++', 'C#'):
            self.assertEqual(levels(s, term), {'operational'})
        self.assertFalse(result(text('A chair said it is a sailing facility'))['evidence'])
        self.assertEqual(levels(result(text('Wir setzen KI ein.')), 'AI'), {'operational'})

    def test_excerpt_sources_and_duplicates(self):
        s = result(text('We use embedded systems.'), text('We use embedded systems.', 'About'),
                   text('We use embedded systems.', 'Project'), text('We use embedded systems.', 'News'))
        self.assertEqual(len(s['evidence']), 2)
        for hit in s['evidence']:
            self.assertEqual(len(hit['refs']), 2)
        self.assertEqual(levels(s, 'Embedded'), {'operational', 'mention'})

    def test_tag_cannot_override_rejected_source(self):
        p = fixture(1, [text('We do not use Python.'), ('Technology', 'Python', 'signal', 'mention')])
        tag = p['evidence']['technologies'][0]['ref']
        p['references'][tag]['source'] = p['website']+'Overview'
        x = extract(p)
        self.assertFalse(x['evidence'])
        self.assertEqual(x['suppressed']['redundant tag'], 1)
        self.assertEqual(levels(result(('Technology', 'Python', 'signal', 'mention')), 'Python'), {'mention'})

    def test_no_brand_or_sector_inference(self):
        p = fixture(1, [text('Welcome to our home page.')])
        p.update(name='AI Robotics GmbH', suggestions=[dict(dimension='engineering', value='robotics')])
        self.assertFalse(extract(p)['evidence'])
        for origin in ('News', 'Project'):
            self.assertEqual(levels(result(text('We develop autonomous robots.', origin)), 'Robotics'), {'mention'})

    def test_roles_require_supported_source(self):
        p = fixture(1, [('Role', 'Embedded software engineer', 'observed', 'ATS listing')])
        self.assertEqual(extract(p)['historical_domains'], ['Embedded systems'])
        self.assertFalse(extract(p)['capabilities'])
        rid = p['evidence']['role_history'][0]['ref']
        for change in [dict(source='https://other.example/job'), dict(confidence='signal'),
                       dict(date=''), dict(date='2025-11-02T00:00:00Z'), dict(basis='keyword')]:
            q = deepcopy(p)
            q['references'][rid].update(change)
            self.assertFalse(extract(q)['historical_domains'])
        p['board_review'] = False
        self.assertFalse(extract(p)['evidence'])

    def test_weak_links_and_hiring_signals(self):
        s = result(('Role', 'Robotics Engineer', 'signal', 'career link'),
                   ('Hiring signal', 'AI', 'signal', 'phrase'))
        self.assertFalse(s['capabilities'] or s['historical_domains'])
        self.assertEqual(levels(s, 'Robotics'), {'role_link'})
        self.assertFalse(levels(s, 'AI'))

    def test_off_host_or_unaligned_source(self):
        p = fixture(1, [text('We use Azure in production.')])
        ref = p['references'][p['evidence']['overview'][0]['ref']]
        for update in (dict(source='https://elsewhere.example/'), dict(date='bad'), dict(origin='Team')):
            original = dict(ref)
            ref.update(update)
            self.assertFalse(extract(p)['evidence'])
            ref.update(original)


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.pin = generate(cls.root, (190, 15, 4, 5))
        cls.base = cls.root / 'v53-mock'
        cls.registry = dict(n=10, organization={'Company': 9, 'Public body': 1},
                            finance_name_cues=1, manifest='mock')

    def check_run(self, dest, **kwargs):
        with patch('capabilities54.registry_mix', return_value=self.registry), \
             patch('socket.socket', side_effect=AssertionError), \
             patch('models52.embeddings', side_effect=AssertionError):
            return run(dest, self.pin, parent=self.root, **kwargs)

    def test_exact_cohort_and_audit(self):
        out = self.root / 'test'
        before = {p: digest(p) for p in self.root.glob('v5*/*') if p.is_file()}
        s = self.check_run(out, expect=190)
        self.assertEqual(before, {p: digest(p) for p in before})
        self.assertEqual(s['excluded_evaluation'], 19)
        self.assertEqual(s['excluded_hold'], 5)
        self.assertEqual(sum(s['status'].values()), 190)
        self.assertGreater(s['unresolved_industry_with_attribution'], 0)
        self.assertEqual(s['entities']['historical_role'], 38)
        self.assertEqual(s['requests'] + s['promoted'] + s['production_writes'], 0)
        self.assertIsNone(s['active_recruitment'])
        self.assertIsNone(s['independent_precision'])
        rows = indexed(out/'profiles.jsonl')
        self.assertEqual(rows.keys(), indexed(self.base/'profiles.jsonl').keys())
        review = indexed(out/'audit.jsonl')
        self.assertEqual(len({x['group'] for x in review.values()}), len(review))
        self.assertTrue(len(review) <= 40 and review.keys() <= rows.keys())
        self.assertEqual(set(audit_sample(list(reversed(rows.values())))), set(review))
        for row in rows.values():
            self.assertIsNone(row['active_recruitment'])
            self.assertFalse(row['production_eligible'])
            for e in row['evidence']:
                self.assertTrue(e['refs'])
                self.assertIn(e['matched'], e['excerpt'])
                for ref in e['refs']:
                    self.assertEqual(row['references'][ref]['date'], STAMP)
        for file, pin in read(out/'manifest.json')['artefacts'].items():
            self.assertEqual(pin, digest(out/file))
            self.assertNotIn(b'WithheldMarker', (out/file).read_bytes())
        page = (out/'report.html').read_text(encoding='utf8')
        self.assertNotIn('</script><img', page)
        self.assertIn('default-src', page)
        self.assertEqual(s['entities'], coverage(list(rows.values()))['entities'])
        with self.assertRaises(ValueError):
            self.check_run(out)

    def test_bias_denominators(self):
        out = self.root / 'checks'
        self.check_run(out)
        items = list(indexed(out/'profiles.jsonl').values())
        b = diagnostics(items, self.registry)
        self.assertEqual(b['finance']['proposed'], 24)
        self.assertEqual(b['finance']['share_of_all'], round(24/190, 6))
        self.assertGreater(b['finance']['share_of_classified'], b['finance']['share_of_all'])
        self.assertEqual(sum(x['n'] for x in b['by_industry'].values()), 190)
        self.assertEqual(sum(x['n'] for x in b['insufficient'].values()),
                         sum(x['industry_status']=='insufficient_evidence' for x in items))
        self.assertIsNone(b['by_organization']['Public body']['finance_of_classified'])
        self.assertEqual(b['by_organization']['Company']['active_share'], .9)
        self.assertEqual(diagnostics([], self.registry)['finance']['share_of_all'], None)

    def test_modified_pins(self):
        for path in [self.base/'profiles.jsonl', self.base/'summary.json', self.root/'v51-mock/profiles.jsonl',
                     self.root/'v52-mock/predictions.jsonl', self.root/'v521-mock/traces.json']:
            original = path.read_bytes()
            try:
                path.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    self.check_run(self.root/'changed')
            finally:
                path.write_bytes(original)

    def test_rewritten_profile_and_manifest(self):
        from shutil import copytree
        folder = copytree(self.base, self.root/'other')
        path = folder / 'profiles.jsonl'
        rows = list(records(path))
        rows[0]['group'] = rows[-1]['group']
        rows[0]['name'] = 'Replacement'
        path.unlink()
        write(path, rows)
        manifest = read(folder/'manifest.json')
        manifest['artefacts']['profiles.jsonl'] = digest(path)
        (folder/'manifest.json').write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'differs from frozen replay'):
            self.check_run(self.root/'altered', baseline=folder)

    def test_interrupt_and_denial(self):
        for target in [self.base/'out', self.root/'v51-mock/out']:
            with self.assertRaises(ValueError):
                self.check_run(target)
        with self.assertRaises(ValueError):
            self.check_run(self.root/'wrong-count', expect=189)
        with patch('capabilities54.render', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.check_run(self.root/'interrupted')
        self.assertFalse((self.root/'interrupted').exists())
