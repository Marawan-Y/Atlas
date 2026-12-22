"""WO-008. Local source adapters. No downloader or company requests."""
import csv
import gzip
import hashlib
import re
from collections import defaultdict
from urllib.parse import urlsplit

from discovery import normalize
from network import clean
from registry import norm
from v4 import redacted


def checksum(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            value.update(chunk)
    return value.hexdigest()


def table(path, required, alternatives=()):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', encoding='utf-8-sig', newline='') as stream:
        header = stream.readline()
        stream.seek(0)
        rows = csv.DictReader(stream, delimiter=max(',;\t', key=header.count), strict=True)
        fields = rows.fieldnames or []
        if (len(fields) != len(set(fields)) or not set(required) <= set(fields)
                or any(not set(group).intersection(fields) for group in alternatives)):
            raise ValueError(f'Unsupported header in {path.name}')
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f'Invalid columns at line {rows.line_num}')
            yield {k:v.strip() for k,v in row.items()}


def osm_rows(path):
    if path.name.endswith('.osm.pbf'):
        try:
            import osmium
        except ImportError as exc:
            raise ValueError('PBF requires optional osmium 4.x or use the CSV adapter') from exc
        kinds = {'n':'node','w':'way','r':'relation'}
        processor = osmium.FileProcessor(str(path)).with_filter(
            osmium.filter.KeyFilter('website','contact:website'))
        for obj in processor:
            kind = kinds.get(obj.type_str())
            if kind:
                yield {'@type':kind,'@id':str(obj.id),**{key:obj.tags.get(key,'') for key in
                    ('official_name','name','operator','addr:city','addr:postcode','addr:country',
                     'website','contact:website')}}
    else:
        yield from table(path, ('@type','@id'), [('official_name','name'),
                         ('addr:city','addr:postcode'),('website','contact:website')])


def observations(kind, path, *, operators=False):
    if kind == 'osm':
        for item in osm_rows(path):
            if item['@type'] not in ('node','way','relation') or not re.fullmatch('[1-9][0-9]*',item['@id']):
                raise ValueError('Invalid OSM identifier')
            urls = sorted(set(filter(None,(item.get('website'),item.get('contact:website')))))
            for url in urls or ['']:
                lead = dict(name=item.get('official_name') or item.get('name'),
                           city=item.get('addr:city'),postcode=item.get('addr:postcode'),
                           country=item.get('addr:country'),website=url,
                           source='https://www.openstreetmap.org/'+item['@type']+'/'+item['@id'])
                yield lead
                operator = item.get('operator')
                if operators and operator and norm(operator) != norm(lead['name']):
                    yield dict(lead, name=operator, operator_only=True)
    elif kind == 'notice':
        for item in table(path, ('url','name'), [('reg_no','street','city','postcode')]):
            yield dict(item, website=item['url'], source=item['url'])
    elif kind == 'directory':
        yield from table(path, ('name','website','source'), [('city','postcode','lei')])
    else:
        raise ValueError('Unknown source')


def website(raw):
    # Bare hostnames are observations. Never guess a domain from the name.
    value = (raw or '').strip()
    if re.fullmatch(r'[\w.-]+\.[a-zA-Z]{2,63}/?', value):
        value = 'https://' + value
    url = clean(value)
    host = (urlsplit(url).hostname or '').removeprefix('www.')
    if len(host)>253 or len(host.split('.'))<2 or any(
            not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label)
            for label in host.split('.')):
        return ''
    return host


def field(key, value):
    if key=='street':
        return re.sub(r'str(?=\d)', 'strasse', normalize(key,value))
    return normalize(key,value)


class Index:
    """Check legal names against the entire local registry before cohort attribution."""
    def __init__(self, rows, registry):
        self.rows = rows
        self.names = defaultdict(list)
        wanted = {norm(r['name']) for r in rows.values()}
        for lei,name,city,postcode in registry:
            key = norm(name)
            if key in wanted:
                self.names[key].append((lei,norm(city),norm(postcode)))

    def link(self, kind, item):
        name = norm(item.get('name'))
        if not name or name not in self.names:
            return [], 'outside sample or unmatched name'
        if norm(item.get('country')) not in ('','de','deu','germany','deutschland'):
            return [], 'outside Germany'
        domain = website(item.get('website'))
        proof = redacted(clean(item.get('source')))
        if not domain or not proof:
            return [], 'invalid website or provenance'
        key = (item.get('lei') or '').upper()
        options = self.names[name]
        if key:
            options = [o for o in options if o[0]==key]
            if not options:
                return [], 'identifier mismatch'
        city,code = norm(item.get('city')),norm(item.get('postcode'))
        if not (key or city or code or kind=='notice'):
            return [], 'missing locality'
        local = [o for o in options if (not city or city==o[1]) and (not code or code==o[2])]
        # Keep discrepancies visible when the legal name uniquely identifies a row.
        targets = local or options
        result = []
        for lei,_,_ in targets:
            if lei not in self.rows:
                continue
            row = self.rows[lei]
            match, conflict = ['name'], []
            for k in ('street','city','postcode','reg_no','court'):
                a,b = field(k,row.get(k)),field(k,item.get(k))
                if a and b:
                    (match if a==b else conflict).append(k)
            if key:
                match.append('lei')
            reasons = []
            if kind=='osm' and item.get('operator_only'):
                reasons.append('OSM operator only')
            if not key and kind!='notice' and not {'city','postcode'}.intersection(match):
                reasons.append('unconfirmed locality')
            if len(targets)!=1:
                reasons.append('ambiguous registry name')
            if conflict:
                reasons.append('conflicting '+', '.join(conflict))
            if kind=='notice' and not (({'reg_no','court'}<=set(match) and re.search(r'\d',item.get('reg_no','')))
                                       or {'street','postcode','city'}<=set(match)):
                reasons.append('incomplete notice evidence')
            result.append(dict(lei=lei,domain=domain,source=kind,proof=proof,
                               matches=match,holds=reasons))
        return result, '' if result else 'outside sample'
