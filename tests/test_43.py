"""WO-008 source comparisons use local fixtures only."""
import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmark43 import baseline, compare, import_source, read_checkpoint, read_labels
from sources43 import Index, website
from tests.test_resolution42 import fixture, Fake
from resolution42 import Runner


class Sources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.a = dict(name='Example AG',street='Seestr. 1',postcode='10115',city='Berlin',
                      reg_no='HRB 33',court='Amtsgericht Berlin')
        self.rows = {'A':self.a,'B':dict(self.a,name='Else AG')}
        self.registry = [(k,r['name'],r['city'],r['postcode']) for k,r in self.rows.items()]
        self.index = Index(self.rows,self.registry)
        self.entities = {k:dict(name=r['name'],status='missing',selected=None,ranked=[])
                         for k,r in self.rows.items()}

    def source(self,kind,content):
        path = self.folder/(kind+'.csv.gz')
        with gzip.open(path,'wt',encoding='utf-8-sig') as stream:
            stream.write(content)
        return import_source(self.index,kind,path)

    def test_osm_csv_and_duplicate(self):
        row = 'node,51,Example AG,Berlin,10115,DE,https://www.one.de/?private=1,one.de\n'
        items,stats = self.source('osm','@type,@id,official_name,addr:city,addr:postcode,addr:country,website,contact:website\n'+row*2)
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['proof'],'https://www.openstreetmap.org/node/51')
        self.assertEqual(items[0]['domain'],'one.de')
        self.assertEqual(stats['skipped']['duplicate'],3)
        self.assertEqual(stats['requests'],0)

    def test_strict_country_identifier_location_and_proof(self):
        item = dict(name='Example AG',city='Berlin',website='https://one.de',source='https://ref.de/?private=1')
        for changes in (dict(country='AT'),dict(lei='B'),dict(city=''),dict(source='http://ref.de')):
            self.assertFalse(self.index.link('directory',dict(item,**changes))[0])
        for url in ('https://user:pass@one.de','http://one.de','https://127.0.0.1','ftp://one.de',
                    'https://x..de','https://localhost','https://one.de:8888'):
            self.assertFalse(website(url),url)
        links,_ = self.index.link('directory',dict(item,postcode='20000'))
        self.assertTrue(links[0]['holds'])
        self.assertNotIn('private',links[0]['proof'])

    def test_registry_collision_outside_cohort(self):
        idx = Index(self.rows,self.registry+[('C','Example AG','Berlin','10115')])
        links,_ = idx.link('directory',dict(name='Example AG',city='Berlin',website='one.de',source='https://ref.de/'))
        self.assertIn('ambiguous registry name',links[0]['holds'])

    def test_notice_matching_and_conflicts(self):
        item = dict(self.a,website='one.de',source='https://one.de/imprint',street='Seestraße 1')
        self.assertFalse(self.index.link('notice',item)[0][0]['holds'])
        for changes in (dict(street='Other 1'),dict(reg_no='HRB 33 BS'),dict(court='AG Hamburg'),
                        dict(reg_no='',postcode='')):
            self.assertTrue(self.index.link('notice',dict(item,**changes))[0][0]['holds'])

    def test_header_and_malformed_inputs(self):
        for text in ('','name,url,city\n','name,url,city\nabc,def\n','wrong,name\na,b\n'):
            with self.assertRaises(ValueError):
                self.source('notice',text)
        with self.assertRaises(ValueError):
            self.source('osm','@type,@id,name,addr:city,website\nnode,-5,Example AG,Berlin,one.de\n')

    def test_source_overlap_shared_hosts_and_veto(self):
        links,_ = self.source('directory','name,city,website,source\nExample AG,Berlin,one.de,https://ref.de/\n')
        items,_ = self.source('notice','name,url,street,postcode,city\nExample AG,https://one.de/legal,Seestr. 1,10115,Berlin\n')
        sources = {'notice':items,'directory':links}
        result,stats,overlap,total = compare(self.entities,set(),sources,{})
        self.assertEqual((total['pairs'],total['candidates'],overlap[0]['pairs']),(1,1,1))
        self.assertEqual(stats['notice']['exclusive_entities'],0)
        self.assertIsNone(total['reviewed_precision'])
        self.assertEqual(compare(self.entities,{('A','one.de')},sources,{})[-1]['candidates'],0)
        self.assertEqual(compare(self.entities,set(),sources,{('A','one.de'):0})[-1]['reviewed_precision'],0)
        links.append(dict(links[0],lei='B'))
        self.assertEqual(compare(self.entities,set(),sources,{})[-1]['held'],2)
        links[-1] = dict(links[0],domain='two.de')
        self.assertEqual(compare(self.entities,set(),sources,{})[-1]['held'],2)

    def test_retained_and_previous_denial_are_held(self):
        links,_ = self.source('directory','name,city,website,source\nExample AG,Berlin,one.de,https://ref.de/\n')
        for status in ('retained','error','conflict','review'):
            self.entities['A'].update(status=status,selected='one.de' if status=='retained' else None,
                                      ranked=[dict(domain='one.de',confidence=status)])
            total = compare(self.entities,set(),{'directory':links},{})[-1]
            self.assertEqual((total['new_pairs'],total['held']),(0,1))
            self.assertEqual(total['selected_overlap'],int(status=='retained'))

    def test_reviews_require_distinct_observed_pairs(self):
        path = self.folder/'labels.csv'
        for data in ('B,one.de,1','A,one.de,2','A,one.de,1\nA,one.de,0'):
            path.write_text('lei,domain,correct\n'+data,encoding='utf8')
            with self.assertRaises(ValueError):
                read_labels(path,{('A','one.de')})

    def test_copy_and_refuse_changed_checkpoint(self):
        r = Runner(fixture(),self.folder,Fake())
        r.start('P0')
        r.thread.join()
        path = self.folder/'progress.sqlite'
        before = path.read_bytes()
        with patch('socket.getaddrinfo',side_effect=AssertionError):
            report = read_checkpoint(fixture(),path)
        self.assertEqual(before,path.read_bytes())
        self.assertFalse((self.folder/'before-424.sqlite').exists())
        self.assertEqual(report['checked'],2)
        with self.assertRaises(ValueError):
            baseline(fixture(),report)

    def test_acquisition_measurement_is_explicit(self):
        from benchmark43 import account
        path = self.folder/'effort.csv'
        meta = {'osm':dict(status='measured')}
        header = 'source,requests,policy_failures,seconds,cost_eur\n'
        for data in ('osm,1,2,3,0','osm,1,0,3,nan','notice,1,0,3,0','osm,1,0,-1,0'):
            path.write_text(header+data,encoding='utf8')
            with self.assertRaises(ValueError):
                account(meta,path)
        path.write_text(header+'osm,2,1,3.2,0',encoding='utf8')
        account(meta,path)
        self.assertEqual(meta['osm']['acquisition_policy_failures'],1)
