"""Public structured data readers. No scripts or third-party instructions execute."""
import json
import re
from urllib.parse import urljoin
from network import clean
from portals import walk,job
from registry import norm

def embedded(page):
    seen=set()
    for raw in page.payloads:
        try:obj=json.loads(raw)
        except (ValueError,RecursionError):continue
        for item in walk(obj):
            title=item.get('jobTitle') or item.get('title')
            href=item.get('applyUrl') or item.get('jobUrl') or item.get('absolute_url')
            if not isinstance(title,str) or not isinstance(href,str):continue
            u=clean(urljoin(page.base,href))
            if u and u not in seen:
                seen.add(u)
                yield job(u,title,'',u,item.get('description',''))

def ownership(page,c,add,data):
    for raw in page.ld:
        try:obj=json.loads(raw)
        except (ValueError,RecursionError):continue
        for item in walk(obj):
            name=item.get('legalName') or item.get('name')
            if not isinstance(name,str) or norm(name)!=c['namekey']:continue
            p=item.get('parentOrganization')
            if not isinstance(p,dict) or not isinstance(p.get('name'),str):continue
            add('Parent',p['name'],page.base,'parentOrganization','reported')
            if c.get('parent') and norm(c['parent'])!=norm(p['name']):
                add('Ownership conflict',p['name'],page.base,'review','signal')
                continue
            data['parent']=p['name'][:300]
            addr=p.get('address')
            country=addr.get('addressCountry') if isinstance(addr,dict) else None
            if isinstance(country,str) and re.fullmatch('[A-Za-z]{2}',country):
                add('Parent address country',country.upper(),page.base,'address, not necessarily HQ','reported')
            hq=p.get('headquarters')
            if isinstance(hq,dict) and isinstance(hq.get('addressCountry'),str):
                cc=hq['addressCountry'].upper()
                if re.fullmatch('[A-Z]{2}',cc) and not c.get('parent_country'):
                    data['parent_country']=cc
                    add('Parent HQ',cc,page.base,'reported HQ','reported')

def ror_rows(path):
    # ROR v2 JSON Lines dumps supplied locally. Join with exact legal name and city.
    with path.open(encoding='utf-8-sig') as f:
        for line in f:
            if not line.strip():continue
            org=json.loads(line)
            if org.get('status')!='active':continue
            for loc in org.get('locations',[]):
                geo=loc.get('geonames_details',{})
                if geo.get('country_code')!='DE' or not geo.get('name'):continue
                for n in org.get('names',[]):
                    if 'label' not in n.get('types',[]):continue
                    for link in org.get('links',[]):
                        if link.get('type')=='website' and clean(link.get('value','')):
                            yield dict(name=n['value'],city=geo['name'],country='DE',
                                       website=link['value'],source=org['id'])
