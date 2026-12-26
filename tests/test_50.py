"""WO-012. Synthetic, offline, zero company traffic."""
import hashlib
import io
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import assess50 as audit
from compare50 import Trial, predict, read_labels, read_predictions, scores
from evidence50 import age, board_key, feed_url, url
from portals import public_feed
from registry import ROOT

NOW = datetime(2026, 12, 26, tzinfo=timezone.utc)
STAMP = '2026-12-25T00:00:00+00:00'
SITE = 'https://acme.example/'
BOARD = 'https://jobs.lever.co/acme'
SECTOR = 'Software & IT'


class Population(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript((ROOT/'schema.sql').read_text())
        self.db.executemany('''insert into company(lei,uuid,name,status,website,board)
            values(?,?,?,?,?,?)''', [
            ('A','1','Acme','active',SITE,BOARD),
            ('B','2','Other','active','',''),
            ('C','3','Former','ceased','',''),
            ('D','4','Unclear','unknown','','')])
        self.db.execute("""update company set site_basis='snapshot', board_basis='official link',
            provider='lever', readable=1, verified=1, checked=?, result='partial', due=? where lei='A'""",
                        (STAMP, int(NOW.timestamp())+1))
        self.db.execute("insert into attempt(lei,outcome,stamp) values('A','partial',?)", (STAMP,))
        self.fact('Identity','Acme',SITE+'legal','legal name + registration','matched')
        self.fact('Overview','Cloud software and applications <script>',SITE,'excerpt','observed')
        self.fact('Career link',BOARD,SITE,'navigation','linked')
        self.fact('Feed','https://api.lever.co/v0/postings/acme?mode=json',BOARD,'public ATS','observed')
        self.counts = {'active':2, 'ceased':1, 'unknown':1}
        rows = self.db.execute('select '+','.join(audit.FIELDS)+' from company order by lei')
        self.projection = hashlib.sha256(''.join(audit.line(tuple(r)) for r in rows).encode()).hexdigest()

    def fact(self, kind, value, link, basis, confidence):
        self.db.execute("insert into fact values('A',?,?,?,?,?,?,?)",
                        (kind, value, link, basis, confidence, STAMP, STAMP))

    def measure(self, **kw):
        self.out = Path(tempfile.mkdtemp(dir=self.root))
        before = self.db.total_changes
        with patch('socket.getaddrinfo', side_effect=AssertionError('network')):
            s = audit.assess(self.db, self.out, NOW, expected=self.counts,
                             projection=self.projection, labels={}, **kw)
        self.assertEqual(self.db.total_changes, before)
        return s

    def test_complete_audit(self):
        s = self.measure()
        self.assertEqual(s['readiness'], {'text trial':1, 'no selected links':1})
        self.assertEqual(s['boards']['supported_for_review'], 1)
        self.assertEqual(s['evidence']['fact_rows'], 4)
        self.assertEqual(s['classification']['company_text']['rows'], 1)
        self.assertIsNone(s['current_vacancies'])
        self.assertIsNone(s['independent_website_precision'])
        self.assertEqual(s['attempt_outcomes'], {'partial':1})
        audit.render(s, self.out)
        html = (self.out/'report.html').read_text(encoding='utf8')
        self.assertNotIn('<script>', html)
        self.assertNotIn('Acme', html)
        self.assertNotIn(SITE, html)
        self.assertIn('default-src', html)

    def test_same_host_and_tenant_across_status(self):
        self.db.execute("""update company set website='https://www.Acme.example/test',
                         board='https://jobs.lever.co/acme/job' where lei='C'""")
        s = self.measure()
        self.assertEqual(s['sharing']['website']['active_on_shared_any'], 1)
        self.assertEqual(s['sharing']['website']['shared_active'], 0)
        self.assertEqual(s['sharing']['board']['unique_all'], 1)
        self.assertEqual(s['readiness']['identity conflict'], 1)
        self.assertFalse(s['boards']['supported_for_review'])

    def test_ats_separate_tenants_and_shared_board(self):
        self.db.execute("update company set board='https://jobs.lever.co/other' where lei='B'")
        self.assertEqual(self.measure()['sharing']['board']['unique_active'], 2)
        self.db.execute("update company set board=? where lei='B'", (BOARD,))
        s = self.measure()
        self.assertEqual(s['boards']['supported_for_review'], 0)
        self.assertEqual(s['websites']['supported_for_review'], 1)
        self.assertEqual(s['board_review_status']['shared board'], 2)

    def test_negative_review_and_competing_source(self):
        self.db.execute("insert into v3_sample(lei) values('A')")
        self.db.execute("insert into v3_label values('A','acme.example',0,?)", (STAMP,))
        self.assertEqual(self.measure()['site_issues']['negative review'], 1)
        self.db.execute("insert into evidence(lei,website) values('A','https://other.example')")
        self.assertEqual(self.measure()['site_issues']['competing evidence'], 1)

    def test_due_invalid_or_future(self):
        for stamp in ('', 'bad', '2027-01-01T00:00:00Z', '2026-12-25'):
            self.db.execute("update company set checked=? where lei='A'", (stamp,))
            self.assertEqual(self.measure()['websites']['supported_for_review'], 0)
        self.db.execute("update company set checked=?,due=? where lei='A'", (STAMP,int(NOW.timestamp())))
        self.assertEqual(self.measure()['websites']['due_or_undated'], 1)
        self.assertEqual(age('2026-11-26T00:00:00Z', NOW), '0-30d')

    def test_failure_retains_history_only(self):
        self.db.execute("update company set result='failed', reason='HTTP 403' where lei='A'")
        s = self.measure()
        self.assertEqual(s['failure_reasons']['forbidden'], 1)
        self.assertEqual(s['historical_facts']['Identity'], 1)
        self.assertFalse(s['aligned_facts'])
        self.assertFalse(s['websites']['supported_for_review'])

    def test_newer_retry_or_time_tie_blocks(self):
        for outcome in ('retry','paused','partial'):
            self.db.execute("insert into attempt(lei,outcome,stamp) values('A',?,?)", (outcome, STAMP))
            self.assertFalse(self.measure()['websites']['supported_for_review'])
            self.db.execute('delete from attempt where rowid>1')

    def test_mismatch_identity_and_excerpt(self):
        self.db.execute("update fact set url='https://wrong.example' where kind='Overview'")
        self.assertEqual(self.measure()['readiness']['needs company text'], 1)
        self.db.execute("update fact set last_seen='2024-01-01T00:00:00Z' where kind='Identity'")
        self.assertFalse(self.measure()['websites']['supported_for_review'])

    def test_classifier_disagreement_stays_in_trial(self):
        self.fact('Sector conflict', 'A vs B', SITE, 'classifier disagreement', 'review')
        s = self.measure()
        self.assertEqual(s['readiness']['text with conflict'], 1)
        self.assertEqual(s['classification']['company_text']['rows'], 1)

    def test_feed_and_navigation_must_match(self):
        self.db.execute("update fact set value='https://wrong.example' where kind='Feed'")
        self.assertFalse(self.measure()['boards']['supported_for_review'])
        self.db.execute("update company set board_basis='brand lead' where lei='A'")
        self.assertEqual(self.measure()['board_review_status']['link needs review'], 1)

    def test_origin_drift_or_orphan_fails(self):
        self.db.execute("insert into attempt(lei) values('missing')")
        with self.assertRaises(ValueError):
            self.measure()
        self.db.execute("delete from attempt where lei='missing'")
        self.db.execute("update company set city='changed' where lei='A'")
        with self.assertRaises(ValueError):
            self.measure()

    def test_readonly_and_interruption(self):
        (self.root/'manifest.json').write_bytes((ROOT/'manifest.json').read_bytes())
        (self.root/'state').mkdir()
        path = self.root/'state/atlas.db'
        self.db.commit()
        target = sqlite3.connect(path)
        self.db.backup(target)
        target.close()
        before = path.read_bytes()
        def stop(db, *args, **kw):
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("update company set name='lost'")
            raise KeyboardInterrupt
        out = self.root/'out'
        with patch.object(audit, 'assess', stop), self.assertRaises(KeyboardInterrupt):
            audit.run(out, root=self.root)
        self.assertFalse((out/'summary.json').exists())
        with self.assertRaises(FileExistsError):
            audit.run(out, root=self.root)
        self.assertEqual(path.read_bytes(), before)


class Models(unittest.TestCase):
    def test_providers_match_existing_adapters(self):
        class Capture:
            def get(self, link, **kw):
                self.link = link
                raise StopIteration
        for provider in audit.PROVIDERS - {'html'}:
            capture = Capture()
            with self.assertRaises(StopIteration):
                public_feed(capture, provider, 'acme')
            self.assertEqual(capture.link, feed_url((provider,'acme')))

    def test_url(self):
        for value in ('http://site.example', 'https://a@b.de', 'https://-test.de',
                      'https://127.0.0.1', 'https://[bad', 'https://a.local', 'https://a..de'):
            self.assertEqual(url(value), '')
        self.assertEqual(board_key(url('https://boards.greenhouse.io/embed?for=abc')),
                         board_key(url('https://job-boards.greenhouse.io/abc')))

    def test_abstain(self):
        pred = predict('Solar Software GmbH')
        self.assertEqual(pred['first_rule'], SECTOR)
        self.assertIsNone(pred['unambiguous_rule'])
        self.assertEqual(predict('Cloud Software GmbH')['agreement'], SECTOR)
        self.assertIsNone(scores([])['precision'])
        self.assertIsNone(scores([])['macro_f1'])
        s = scores([('a','a'),('a','b'),('b',None)])
        self.assertEqual((s['precision'],s['coverage'],s['macro_f1']), (.5,.666667,.333333))

    def test_blind_sampling_and_external_scores(self):
        def sample(keys):
            trial = Trial('legal_name', size=2)
            for k in keys:
                trial.add(k,k,'cloud software')
            out = io.StringIO()
            trial.finish(out,{})
            return trial, out.getvalue()
        t, raw = sample('ABCDE')
        self.assertEqual(raw, sample('EDCBA')[1])
        rows = [json.loads(r) for r in raw.splitlines()]
        self.assertNotIn('first_rule', raw)
        row = dict(rows[0], sector=SECTOR, reviewer='R', source='reviewed dossier')
        labels = read_labels(audit.line(row).encode())
        ext = read_predictions(''.join(audit.line(dict(key=r['key'], prediction=SECTOR))
                                       for r in rows).encode())
        s = t.finish(io.StringIO(), labels, ext)
        self.assertEqual(s['methods']['external']['evaluation']['precision'], 1)
        self.assertFalse(ext or labels)
        with self.assertRaises(ValueError):
            t.finish(io.StringIO(), {}, {})
        for bad in [dict(row, source=''), dict(row, sector='fake'), dict(row, text='altered')]:
            with self.assertRaises(ValueError):
                read_labels(audit.line(bad).encode())
        with self.assertRaises(ValueError):
            read_labels((audit.line(row)*2).encode())
        with self.assertRaises(ValueError):
            read_predictions(b'{"key":"a","prediction":"invented"}')
