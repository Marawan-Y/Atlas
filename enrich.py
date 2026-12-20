"""Public bulk sources and local CSV intake. No per-company calls to search engines."""
import csv
import gzip
import io
import json
import re
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from network import clean, Unavailable
from registry import ROOT, norm, get, put, now, log

CORDIS_ID='cordis-eu-research-projects-under-horizon-europe-2021-2027'
CATALOG='https://data.europa.eu/api/hub/search/datasets/'+CORDIS_ID
DATASET='https://data.europa.eu/data/datasets/'+CORDIS_ID
WD='https://query.wikidata.org/sparql'
QUERY="""SELECT DISTINCT ?org ?lei ?website ?industryLabel WHERE {
 ?org wdt:P1278 ?lei ; wdt:P17 wd:Q183 ; wdt:P856 ?website .
 OPTIONAL { ?org wdt:P452 ?ind .
            ?ind rdfs:label ?industryLabel . FILTER(LANG(?industryLabel)="en") }
} LIMIT 50000"""

def website(raw):
    s=raw.strip()
    if not s:return ''
    if s.startswith('http://'):s='https://'+s[7:]
    if '://' not in s:s='https://'+s
    return clean(s)

def strings(obj):
    if isinstance(obj,dict):
        for v in obj.values():yield from strings(v)
    elif isinstance(obj,list):
        for v in obj:yield from strings(v)
    elif isinstance(obj,str):yield obj

def cordis_urls(meta):
    data=meta.get('result',meta)
    for d in data.get('distributions',[]):
        description=' '.join(strings(d)).lower()
        if 'csv' not in description:continue
        for key in ('download_url','downloadURL','downloadUrl','access_url','accessURL','accessUrl','url'):
            for value in strings(d.get(key)):
                link=clean(value)
                if link and urlsplit(link).hostname.endswith('.europa.eu'):
                    yield link

def csv_rows(stream):
    preview=stream.readline()
    delim=max((';',',','\t','|'),key=preview.count)
    import itertools
    for row in csv.DictReader(itertools.chain([preview],stream),delimiter=delim):
        yield {re.sub('[^a-z]','',k.lower()):(v or '').strip() for k,v in row.items() if k}

def zip_rows(z):
    with zipfile.ZipFile(z) as archive:
        files=[f for f in archive.infolist() if re.search(r'(?:organi[sz]ation|participant)s?[^/]*\.csv$',f.filename,re.I)]
        if not files:raise ValueError('No organisation CSV in ZIP')
        for f in files:
            if f.file_size>550_000_000:raise ValueError('Organisation CSV too large')
            with archive.open(f) as stream:
                yield from csv_rows(io.TextIOWrapper(stream,encoding='utf-8-sig',newline=''))

def records(path):
    if path.name.endswith('.ror.jsonl'):
        from signals_v2 import ror_rows
        yield from ror_rows(path)
    elif path.suffix=='.zip':
        yield from zip_rows(path)
    else:
        with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf-8-sig',newline='') as f:
            yield from csv_rows(f)

def bulk_rows(client,source):
    if source=='wikidata':
        url=WD+'?'+urlencode({'query':QUERY,'format':'json'})
        data,_=client.get(url,50_000_000,True,65,('wikidata.org',))
        for row in json.loads(data)['results']['bindings']:
            item={k.lower():v['value'] for k,v in row.items()}
            item['source']=item.get('org','').replace('http://www.wikidata.org/','https://www.wikidata.org/')
            yield item
    elif source=='cordis':
        data,_=client.get(CATALOG,api=True,allowed=('europa.eu',))
        links=list(dict.fromkeys(cordis_urls(json.loads(data))))
        if not links:raise ValueError('No CSV distribution resolved. Import the official CSV ZIP manually.')
        for link in links[:3]:
            data,_=client.get(link,180_000_000,True,90,('europa.eu',))
            if data.startswith(b'PK'):
                yield from zip_rows(io.BytesIO(data))
                return
            if 'organi' in link.lower() and b'<html' not in data[:500].lower():
                yield from csv_rows(io.TextIOWrapper(io.BytesIO(data),encoding='utf-8-sig'))
                return
        raise ValueError('No supported CORDIS archive. See README for local ZIP import.')
    else: raise ValueError('Unknown source')

def match(db,row):
    if row.get('country','').upper() not in ('','DE','DEU','GERMANY','DEUTSCHLAND'):return None
    if row.get('lei'):
        return db.execute('SELECT * FROM company WHERE lei=?',(row['lei'].upper(),)).fetchone()
    name=norm(row.get('name') or row.get('legalname') or row.get('organisationname'))
    postcode=row.get('postcode') or row.get('postalcode') or row.get('zipcode')
    city=norm(row.get('city'))
    if len(name)<4 or not (postcode or city):return None
    matches=db.execute('SELECT * FROM company WHERE namekey=?',(name,)).fetchall()
    hits=[c for c in matches if (not postcode or postcode==c['postcode']) and
          (not city or city==norm(c['city']))]
    return hits[0] if len(hits)==1 else None

def merge(db,rows,source,approved=False):
    """Exact LEI or unique legal name with matching location. Keep provenance."""
    total=0
    hits=set()
    for r in rows:
        total+=1
        c=match(db,r)
        if c is None:
            if approved:raise ValueError(f'Invalid LEI in approved.csv row {total+1}')
            continue
        key=c['lei']
        if approved and not r.get('lei'):raise ValueError('Approval needs LEI')
        site=website(r.get('website') or r.get('organisationurl') or r.get('organizationurl')
                     or r.get('contactwebsite') or r.get('url') or '')
        board=clean(r.get('careersurl','')) if approved else ''
        if approved and ((r.get('website') and not site) or (r.get('careersurl') and not board)):
            raise ValueError('Invalid approved URL')
        industry=(r.get('industrytext') or r.get('industrylabel') or r.get('industry') or
                  r.get('sector') or '')[:350]
        project=r.get('projectid','')
        proof=clean(r.get('source','')) or (('https://cordis.europa.eu/project/id/'+project)
              if project.isdigit() else DATASET if source=='cordis' else '')
        extra={'Product':'products','Technology':'technology','Team':'teams','Role':'roles','Project':'project',
               'Market':'countries','Employees':'employees','Business model':'businessmodel','Industry code':'nace',
               'Working language':'languages','Parent HQ':'parentcountry','Operations':'operations','Parent':'parent'}
        if not (site or board or industry or project or any(r.get(f) for f in extra.values())):continue
        basis='approved' if approved else 'LEI' if r.get('lei') else 'name + location'
        hits.add(key)
        changed=db.execute('INSERT OR IGNORE INTO evidence VALUES (?,?,?,?,?,?,?)',
                   (key,source,proof,site,industry,basis,now()))
        if c['status']!='active':continue
        if project:
            db.execute('''INSERT INTO fact VALUES (?,?,?,?,?,?,?,?) ON CONFLICT DO UPDATE SET last_seen=excluded.last_seen''',
                       (key,'Project ID',project,proof or source,source+' / '+basis,'linked',now(),now()))
        from taxonomy import classify,footprint
        if approved or changed.rowcount:
            db.execute('UPDATE company SET due=0 WHERE lei=?',(key,))
        for kind,field in extra.items():
            for value in (r.get(field) or '').split('|'):
                if value.strip():
                    db.execute('''INSERT INTO fact VALUES (?,?,?,?,?,?,?,?) ON CONFLICT DO UPDATE SET last_seen=excluded.last_seen''',
                               (key,kind,value.strip()[:400],proof or source,source+' / '+basis,'reviewed' if approved else 'linked',now(),now()))
        if approved and r.get('parentcountry'):
            cc=r['parentcountry'].upper()
            db.execute('UPDATE company SET parent_country=?,parent=? WHERE lei=?',
                       (cc,r.get('parent') or c['parent'],key))
        if approved and r.get('operations') in ('Multinational','Germany only'):
            db.execute('UPDATE company SET scope=? WHERE lei=?',(r['operations'],key))
        if industry and (approved or not c['industry']):
            db.execute('UPDATE company SET sector=? WHERE lei=?',(classify(industry),key))
        if site and (approved or not c['website']):
            db.execute("UPDATE company SET website=?,site_basis=?,due=0,verified=0 WHERE lei=? AND (website<>? OR site_basis<>?)",
                       (site,source+' / '+basis,key,site,source+' / '+basis))
        if industry and (approved or not c['industry']):
            db.execute('UPDATE company SET industry=? WHERE lei=?',(industry,key))
        if board and (c['board']!=board or c['board_basis']!='approved'):
            db.execute("UPDATE company SET board=?,board_basis='approved',due=0,readable=0 WHERE lei=?",(board,key))
    return total,len(hits)

def run_sources(db,client,cfg,refresh=False):
    csv.field_size_limit(2_000_000)
    issues=[]
    files=sorted(p for p in (ROOT/'imports').glob('*') if p.name!='approved.csv' and
                 p.name.lower().endswith(('.csv','.zip','.csv.gz','.ror.jsonl')))
    for src in [*cfg['sources'],*files,ROOT/'imports'/'approved.csv']:
        local=isinstance(src,Path)
        label=src.name if local else src
        key='bulk:'+label
        last=get(db,key)
        if local:
            if not src.is_file():continue
            stamp=str(src.stat().st_mtime_ns)+'/'+str(src.stat().st_size)
            if not refresh and last==stamp:continue
        else:
            if not client:continue
            if not refresh and last and datetime.now(timezone.utc)-datetime.fromisoformat(last)<timedelta(days=cfg['bulk_refresh_days']):
                continue
            stamp=now()
        try:
            print('Reading',label,flush=True)
            with db:
                rows=records(src) if local else bulk_rows(client,src)
                total,hits=merge(db,rows,label,label=='approved.csv')
                if not total and not local:raise ValueError('Empty bulk result')
                if total and not hits and not local:raise ValueError('No joins. Check source schema.')
                put(db,key,stamp)
                log(db,'source',label,f'{total} source rows, {hits} distinct links')
        except Exception as e:
            issues.append(label)
            with db:log(db,'source error',label,e)
    return issues


def discover(client,c):
    endpoint='https://www.wikidata.org/w/api.php?'
    def ask(**params):
        body,_=client.get(endpoint+urlencode(dict(params,format='json',maxlag=5)),
                          api=True,allowed=('www.wikidata.org',))
        d=json.loads(body)
        if 'error' in d:raise Unavailable(d['error'].get('code','Wikidata unavailable'))
        return d
    def claims(item,key):
        for v in item.get('claims',{}).get(key,[]):
            if v.get('rank')!='deprecated':yield v.get('mainsnak',{}).get('datavalue',{}).get('value')
    d=ask(action='wbsearchentities',language='de',search=c['name'],type='item',limit=3)
    ids='|'.join(h['id'] for h in d['search'] if re.fullmatch('Q[0-9]+',h['id']))
    found=[]
    if ids:
        values=ask(action='wbgetentities',ids=ids,props='claims|labels|aliases',languages='de|en')
        for k,v in values['entities'].items():
            leis=list(claims(v,'P1278'))
            names=list(v.get('labels',{}).values())+sum(v.get('aliases',{}).values(),[])
            exact=c['lei'] in leis
            if not exact and (leis or not any(norm(x['value'])==c['namekey'] for x in names)):continue
            for u in claims(v,'P856'):
                site=website(u or '')
                if site:found.append((site,'https://www.wikidata.org/wiki/'+k,exact))
    return list(dict.fromkeys(found))
