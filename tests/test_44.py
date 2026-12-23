"""WO-011. Offline identity boundaries, preservation and private report."""
import json
import sqlite3
import tempfile
import unittest
import uuid
from collections import Counter
from pathlib import Path

from audit44 import checksum_ok, project, reconcile, run, stage
from identity44 import analyse
from report44 import render


def sample(i, **updates):
    stem = f'{i:018d}'
    lei = stem+f'{98-int(stem+"00")%97:02d}'
    row = dict(lei=lei,company_uuid=str(uuid.UUID(int=i)),legal_name='Demo GmbH',
               status='active',status_basis='GLEIF EntityStatus=ACTIVE; RegistrationStatus=ISSUED',
               reg_city='Bonn',reg_postcode='53111',reg_bundesland='NW',reg_street='Hauptstr. 2',
               register_ra_code='RA000001',register_court='Amtsgericht Bonn',register_type='HRB',
               register_number=str(i),legal_form='GmbH',primary_source_url='https://registry.example/',
               founding_date='',source_updated_at='',direct_parent_lei='',ultimate_parent_lei='',euid='')
    row.update(updates)
    return row


class RegistryAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute("attach database ':memory:' as live")

    def build(self,*rows):
        stage(self.db,(project(r,'fixture',i) for i,r in enumerate(rows,1)))
        self.db.execute("""create table live.company as select *, 'brand' brand, '' parent,
            'https://demo.example/' website,'test' site_basis,0 verified,'shared' board,
            'test' board_basis from identity""")
        expected = Counter(r['status'] for r in rows)
        reconcile(self.db,expected)
        return analyse(self.db,self.out)

    def test_checksum(self):
        self.assertTrue(checksum_ok('5493001KJTIIGC8Y1R12'))
        for value in ('5493001KJTIIGC8Y1R11','', 'A'*20,'0'*20):
            self.assertFalse(checksum_ok(value))

    def test_duplicate_primary_identity_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.build(sample(1),sample(2,lei=sample(1)['lei']))

    def test_duplicate_uuid_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.build(sample(1),sample(2,company_uuid=sample(1)['company_uuid']))

    def test_projection_drift_even_with_same_row_count(self):
        self.build(sample(1))
        self.db.execute("update live.company set city='Cologne'")
        with self.assertRaisesRegex(ValueError,'fixture record 1'):
            reconcile(self.db,{'active':1})

    def test_active_pairs_deduplicate_reasons_only(self):
        audit = self.build(sample(1),sample(2,reg_street='Hauptstraße 2'))
        self.assertEqual(audit['partition']['canonical'],2)
        self.assertEqual(audit['review']['pairs'],1)
        self.assertEqual(audit['review']['active_assessment'],{'different register keys':1})
        self.assertEqual(audit['collisions']['name_address']['groups'],1)
        self.assertEqual(audit['local_signals']['board_links'],2)

    def test_register_collision_without_shared_name(self):
        audit = self.build(sample(1),sample(2,register_number='1',legal_name='Other AG'))
        self.assertEqual(audit['review']['by_priority'],{'1_register_conflict':1})
        self.assertEqual(audit['partition']['canonical'],2)

    def test_register_type_authority_and_zero(self):
        audit = self.build(sample(1),sample(2,register_number='1',register_type='HRA'),
                           sample(3,register_number='1',register_court='Berlin',register_ra_code='RA000002'),
                           sample(4,register_number='0'),sample(5,register_number='0'))
        self.assertEqual(audit['collisions']['authority_register']['groups'],0)
        self.assertEqual(audit['collisions']['court_register']['groups'],0)
        self.assertEqual(audit['coverage']['zero_register'],2)

    def test_shared_location_and_brand_have_no_identity_effect(self):
        audit = self.build(sample(1),sample(2,legal_name='Other AG',reg_bundesland=''))
        self.assertEqual(audit['review']['pairs'],0)
        self.assertEqual(audit['collisions']['address']['groups'],1)
        self.assertEqual(self.db.execute("select distinct state from identity").fetchall(),[('NW',)])

    def test_history_successor_and_annulled_lei_never_merge(self):
        a = sample(1,status_basis='GLEIF EntityStatus=ACTIVE; RegistrationStatus=LAPSED')
        b = sample(2,status='ceased',status_basis='RegistrationStatus=RETIRED; successor LEI '+a['lei'])
        c = sample(3,status='unknown',lei='X'*20,status_basis='(LEI ANNULLED: stale)')
        d = sample(4,status='unknown',status_basis='(LEI DUPLICATE: stale)')
        audit = self.build(a,b,c,d)
        self.assertEqual(audit['partition'],dict(canonical=1,history=1,quarantine=2))
        self.assertEqual(audit['successors'],{'active':1})
        self.assertEqual(audit['checksum_exceptions'],{'ANNULLED':1})
        self.assertEqual(self.db.execute('select canonical_lei from canonical').fetchall(),[(a['lei'],)])

    def test_no_transitive_inference(self):
        audit = self.build(sample(1),sample(2,reg_postcode='10117'),
                           sample(3,reg_postcode='10117',reg_city='Berlin'))
        self.assertEqual(audit['review']['pairs'],2)
        self.assertEqual(audit['partition']['canonical'],3)

    def test_report_escapes_untrusted_names(self):
        name = '<script>alert(1)</script>'
        audit = self.build(sample(1,legal_name=name),sample(2,legal_name=name,register_number=''))
        audit['reconciled'] = 2
        render(audit,self.out)
        html = (self.out/'report.html').read_text(encoding='utf8')
        self.assertNotIn('<script>',html)
        self.assertIn('&lt;script&gt;',html)
        self.assertIn('Incomplete register keys',html)

    def test_reject_foreign_manifest_and_existing_output(self):
        (self.out/'manifest.json').write_text('{}',encoding='utf8')
        with self.assertRaises(ValueError):
            run(self.out/'invalid',self.out)
        self.assertFalse((self.out/'invalid').exists())
        with self.assertRaises(FileExistsError):
            run(self.out)
