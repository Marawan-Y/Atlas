"""Public bulk readers. No company name leaves the machine on bulk requests."""
import bz2
import gzip
import hashlib
import io
import json
import os
import re
import zipfile

from enrich import bulk_rows, records, csv_rows
from network import Client
from registry import norm

ROR = 'https://zenodo.org/api/records/6347574'
DATA = 'https://codeload.github.com/datenanfragen/data/zip/refs/heads/master'
RELEASE = 'cc-main-2026-sep-oct-nov'
GRAPH = ('https://data.commoncrawl.org/projects/hyperlinkgraph/' + RELEASE +
         '/domain/' + RELEASE + '-domain-vertices.txt.gz')
SOURCES = ('wikidata', 'cordis', 'datenanfragen', 'ror')


def daten(org):
    # Only use corporate site, legal name and postal locality. Ignore all contacts.
    lines = (org.get('address') or '').strip().splitlines()
    if len(lines) < 2 or norm(lines[-1]) not in ('deutschland', 'germany', 'de'):
        return
    place = re.fullmatch(r'(?:D-)?(\d{5})\s+(.+)', lines[-2].strip())
    if place and org.get('web') and re.fullmatch('[a-z0-9._-]+', org['slug']):
        yield dict(name=org['name'], postcode=place[1], city=place[2], website=org['web'],
                   source='https://www.datenanfragen.de/company/' + org['slug'] + '/')


def json_array(stream):
    """Stream a JSON array, enforcing separators, EOF and a per-object bound."""
    decoder = json.JSONDecoder()
    buf, eof, state = '', False, 'start'
    while True:
        if not eof and len(buf) < 65536:
            chunk = stream.read(65536)
            eof = not chunk
            buf += chunk
        buf = buf.lstrip()
        if not buf:
            if not eof:
                continue
            if state == 'done':
                return
            raise ValueError('Truncated JSON')
        if state == 'start' and buf[0] == '[':
            state = 'first'
        elif state in ('first','comma') and buf[0] == ']':
            state = 'done'
        elif state == 'comma' and buf[0] == ',':
            state = 'item'
        elif state in ('first','item') and buf[0] == '{':
            try:
                obj, end = decoder.raw_decode(buf)
            except ValueError:
                if eof or len(buf) > 4_000_000:
                    raise
                chunk = stream.read(65536)
                buf += chunk
                eof = not chunk
                continue
            yield obj
            buf, state = buf[end:], 'comma'
            continue
        else:
            raise ValueError('Invalid JSON array')
        buf = buf[1:]


def ror(org):
    if org.get('status') != 'active':
        return
    for loc in org.get('locations', []):
        geo = loc.get('geonames_details') or {}
        if geo.get('country_code') != 'DE' or not geo.get('name'):
            continue
        for n in org.get('names', []):
            if not {'label','ror_display'}.intersection(n.get('types', [])):
                continue
            for u in org.get('links', []):
                if u.get('type') == 'website':
                    yield dict(name=n['value'],city=geo['name'],website=u['value'],source=org['id'])


def archive(src, payload):
    with zipfile.ZipFile(payload) as z:
        if len(z.filelist)>100000 or sum(i.file_size for i in z.filelist)>1_500_000_000:
            raise ValueError('Archive outside limits')
        if src == 'datenanfragen':
            for entry in z.filelist:
                if re.fullmatch(r'[^/]+/companies/[^/]+\.json',entry.filename):
                    if entry.file_size>2_000_000:
                        raise ValueError('Oversized company record')
                    yield from daten(json.loads(z.read(entry)))
        else:
            items = [i for i in z.filelist if re.search(r'ror-data(?:_schema_v2)?\.json$',i.filename)]
            if not items:
                raise ValueError('No ROR v2 JSON')
            with z.open(max(items,key=lambda i:'_schema_v2' in i.filename)) as raw:
                for obj in json_array(io.TextIOWrapper(raw,encoding='utf-8-sig')):
                    yield from ror(obj)


def online(net, src, meta):
    if src in ('wikidata','cordis'):
        yield from bulk_rows(net,src)
        return
    if src == 'ror':
        raw,_ = net.get(ROR,api=True,allowed=('zenodo.org',))
        info = next(x for x in json.loads(raw)['files'] if x['key'].endswith('.zip'))
        data,_ = net.get(info['links']['self'],180_000_000,True,150,('zenodo.org',))
        # Publisher-supplied transport checksum. SHA-256 separately records snapshot identity.
        if (len(data)!=info['size'] or
                'md5:'+hashlib.md5(data,usedforsecurity=False).hexdigest()!=info['checksum']):
            raise ValueError('ROR archive checksum mismatch')
    elif src == 'datenanfragen':
        data,_ = net.get(DATA,90_000_000,True,120,('codeload.github.com',))
    else:
        raise ValueError('Unknown source')
    meta['version'] = hashlib.sha256(data).hexdigest()
    yield from archive(src,io.BytesIO(data))


def download_graph(folder,cfg,stop,net=None):
    """Dedicated, single-use HTTPS client streams the large pinned file to disk."""
    path = folder / (RELEASE+'-domain-vertices.txt.gz')
    if path.exists():
        return path
    net = net or Client(cfg)
    temp = path.with_suffix('.part')
    try:
        with temp.open('wb') as f:
            net.sink, net.cancel = f, stop
            net.get(GRAPH,1_400_000_000,True,120,('data.commoncrawl.org',))
        with gzip.open(temp,'rb') as f:
            while f.read(1024*1024):
                if stop.is_set():
                    raise InterruptedError('Download paused')
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)
    return path


def brand(name):
    key = re.sub(r' (?:g?gmbh(?: (?:und )?co kg)?|ag|kg|ug haftungsbeschränkt|se|ohg|e v|e k|eg)$','',norm(name))
    key = key.replace(' ','').replace('ä','ae').replace('ü','ue').replace('ö','oe')
    return key if len(key)>=7 and not key.isdigit() else ''


def vertices(db,path,stop,meta):
    """Join only observed .de graph nodes to unique, full normalized stems."""
    stems = {}
    for lei,name in db.execute("select lei,name from company where status='active'"):
        key = brand(name)
        if key:
            stems[key] = None if key in stems else lei
    meta['nodes'] = 0
    i=0
    with gzip.open(path,'rb') as f:
        for i,line in enumerate(f,1):
            if i%50000 == 0:
                if stop.is_set():
                    raise InterruptedError('Graph scan paused')
                if i%10000000 == 0:
                    print('Graph nodes',i,flush=True)
            if b'\tde.' not in line and b' de.' not in line:
                continue
            parts=line.split()
            if len(parts)<2 or not parts[0].isdigit():
                continue
            match=re.fullmatch(rb'de\.([a-z0-9][a-z0-9-]{5,61}[a-z0-9])',parts[1])
            if not match:
                continue
            label=match[1].decode()
            lei=stems.get(label.replace('-',''))
            if lei:
                yield dict(lei=lei,website='https://'+label+'.de/',source=GRAPH,graph=True)
        meta['nodes'] = i


def local(db,path,stop,meta):
    if path.name.endswith('-domain-vertices.txt.gz'):
        yield from vertices(db,path,stop,meta)
    elif path.name.endswith(('.wikidata.json.gz','.wikidata.json.bz2')):
        yield from wikidata_dump(path,stop,meta)
    elif path.name.endswith('.ror.zip'):
        yield from archive('ror',path)
    elif path.name.endswith('.datenanfragen.zip'):
        yield from archive('datenanfragen',path)
    elif path.name.endswith(('.osm.csv','.osm.csv.gz')):
        with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf-8-sig',newline='') as f:
            for a in csv_rows(f):
                if a.get('type') not in ('node','way','relation') or not a.get('id','').isdigit():
                    continue
                yield dict(name=a.get('officialname') or a.get('name'),city=a.get('addrcity'),
                           country=a.get('addrcountry',''),postcode=a.get('addrpostcode'),
                           website=a.get('website') or a.get('contactwebsite'),
                           source='https://www.openstreetmap.org/'+a['type']+'/'+a['id'])
    else:
        yield from records(path)


def wikidata_dump(path,stop,meta):
    """Optional one-item-per-line Wikidata JSON dump, streamed through an ID filter."""
    def claims(obj,key):
        for statement in obj.get('claims',{}).get(key,[]):
            if statement.get('rank')!='deprecated':
                value=statement.get('mainsnak',{}).get('datavalue',{}).get('value')
                if isinstance(value,str):
                    yield value
    reader=bz2.open if path.suffix=='.bz2' else gzip.open
    with reader(path,'rb') as f:
        if f.readline().strip()!=b'[':
            raise ValueError('Expected line-oriented Wikidata JSON dump')
        for i,line in enumerate(f,1):
            if stop.is_set():
                raise InterruptedError('Dump scan paused')
            if line.strip()==b']':
                meta['nodes']=i-1
                return
            if b'"P1278"' not in line or b'"P856"' not in line:
                continue
            obj=json.loads(line.strip().rstrip(b','))
            if not re.fullmatch(r'Q\d+',obj.get('id','')):
                continue
            for key in claims(obj,'P1278'):
                for site in claims(obj,'P856'):
                    yield dict(lei=key,website=site,source='https://www.wikidata.org/wiki/'+obj['id'])
        raise ValueError('Truncated Wikidata dump')
