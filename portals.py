"""Public vacancy adapters. Parse HTML as inert data. No application or login methods."""
import html
import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit,parse_qs

from network import clean,Unavailable
from registry import norm

def text(raw):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>',' ',html.unescape(str(raw or '')))).split())

def adapter(link):
    parsed=urlsplit(link)
    host=parsed.hostname or ''
    token=parsed.path.strip('/').split('/')[0]
    if re.fullmatch(r'[a-z0-9-]+[.]recruitee[.]com',host):return 'recruitee',host
    if re.fullmatch(r'[A-Za-z0-9_-]+',token):
        if host in ('jobs.smartrecruiters.com','careers.smartrecruiters.com'):return 'smartrecruiters',token
        if host=='apply.workable.com':return 'workable',token
    if host in ('boards.greenhouse.io','job-boards.greenhouse.io'):
        if token=='embed': token=parse_qs(parsed.query).get('for',[''])[0]
        if token and re.fullmatch(r'[\w.-]+',token):return 'greenhouse',token
    if host.endswith(('.jobs.personio.de','.jobs.personio.com')):return 'personio',host
    if re.fullmatch(r'[\w.-]+',token):
        if host=='jobs.ashbyhq.com':return 'ashby',token
        if host in ('jobs.lever.co','jobs.eu.lever.co'):return ('lever-eu' if '.eu.' in host else 'lever'),token
    return 'html',''

def job(uid,title,loc,link,desc='',contract='',date='',updated=''):
    if not clean(link) or not text(title):
        raise ValueError('Posting without a usable URL or title')
    return dict(job_id=str(uid or link),title=text(title),location=text(loc),url=clean(link),
                desc=text(desc),contract=text(contract),published=str(date or '')[:10],
                updated=str(updated or '')[:10])

def parse(provider,token,data):
    if provider=='personio':
        if b'\x00' in data or re.search(br'<!\s*(DOCTYPE|ENTITY)',data,re.I):
            raise ValueError('Invalid or unsafe XML')
        root=ET.fromstring(data)
        if root.tag!='workzag-jobs' and root.find('position') is None:raise ValueError('Unknown Personio feed')
        for p in root.findall('position'):
            v=lambda a:p.findtext(a) or ''
            if not v('id').isdigit():raise ValueError('Malformed posting ID')
            desc=' '.join(p.itertext())
            yield job(v('id'),v('name'),v('office')+' '+ ' '.join(x.text or '' for x in p.findall('additionalOffices/office')),
                      'https://'+token+'/job/'+v('id'),desc,v('schedule')+' '+v('employmentType'))
        return
    obj=json.loads(data)
    if provider in ('greenhouse','ashby'):
        items=obj['jobs']
        if not isinstance(items,list):raise ValueError('Unexpected job list')
        if provider=='greenhouse' and obj.get('meta',{}).get('total',len(items))!=len(items):
            raise ValueError('Incomplete job board')
        for p in items:
            if provider=='greenhouse':
                yield job(p['id'],p['title'],(p.get('location') or {}).get('name',''),p['absolute_url'],
                          p.get('content'),'',p.get('first_published'),p.get('updated_at'))
            elif p.get('isListed',True):
                loc=' | '.join(str(x.get('location') or '') for x in [p]+(p.get('secondaryLocations') or []))
                yield job(p.get('id'),p['title'],loc,p['jobUrl'],p.get('descriptionPlain') or p.get('descriptionHtml'),
                          p.get('employmentType'),p.get('publishedAt'))
    elif provider.startswith('lever'):
        if not isinstance(obj,list):raise ValueError('Unexpected Lever response')
        for p in obj:
            cat=p.get('categories',{})
            desc=' '.join([p.get('descriptionPlain') or '',p.get('additionalPlain') or '']+
                          [x.get('content','') for x in p.get('lists',[])])
            yield job(p['id'],p['text'],cat.get('location',''),p['hostedUrl'],desc,cat.get('commitment',''))
    elif provider in ('smartrecruiters','recruitee','workable'):
        key={'smartrecruiters':'content','recruitee':'offers','workable':'results'}[provider]
        rows=obj[key]
        if not isinstance(rows,list):raise ValueError('Invalid listings')
        if obj.get('nextPage') or obj.get('totalFound',len(rows))>len(rows):
            raise ValueError('Incomplete provider feed')
        for row in rows:
            title=row.get('title') or row.get('name')
            link=row.get('careers_url') or row.get('url') or row.get('application_url')
            if not link and provider=='smartrecruiters' and str(row.get('id','')).isdigit():
                link='https://jobs.smartrecruiters.com/'+token+'/'+str(row['id'])
            if not link and provider=='workable' and row.get('shortcode'):
                link='https://apply.workable.com/'+token+'/j/'+row['shortcode']+'/'
            yield job(row.get('id'),title,row.get('city',''),link,row.get('description',''))
    else: raise ValueError('Unknown provider')

def public_feed(client,provider,token):
    if provider=='recruitee':
        host=token
        link='https://'+host+'/api/offers/'
    elif provider=='smartrecruiters':
        host='api.smartrecruiters.com'
        link='https://'+host+'/v1/companies/'+token+'/postings?limit=100'
    elif provider=='workable':
        host='apply.workable.com'
        link='https://'+host+'/api/v1/widget/accounts/'+token
    elif provider=='greenhouse':
        host='boards-api.greenhouse.io'
        link='https://'+host+'/v1/boards/'+token+'/jobs?content=true'
    elif provider=='ashby':
        host='api.ashbyhq.com'
        link='https://'+host+'/posting-api/job-board/'+token
    elif provider.startswith('lever'):
        host='api.eu.lever.co' if provider=='lever-eu' else 'api.lever.co'
        link='https://'+host+'/v0/postings/'+token+'?mode=json'
    else:
        host=token
        link='https://'+host+'/xml'
    raw,_=client.get(link,api=True,allowed=(host,))
    return list(parse(provider,token,raw)),link

class Page(HTMLParser):
    def __init__(self,data,base):
        super().__init__()
        self.links=[]
        self.base=base
        self.anchor=''
        self.label=[]
        self.ld=[]
        self.payloads=[]
        self.json_script=False
        self.inside=False
        self.visible=[]
        self.suppress=False
        self.feed(data.decode('utf-8','replace'))
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style'):self.suppress=True
        if tag=='script':self.json_script=a.get('type')=='application/json' or a.get('id')=='__NEXT_DATA__'
        if tag=='script' and 'ld+json' in (a.get('type') or ''):self.inside=True
        if tag=='a':
            self.anchor=clean(urljoin(self.base,a.get('href') or ''))
            self.label=[]
        if tag in ('iframe','script') and a.get('src'):
            u=clean(urljoin(self.base,a['src']))
            if u and adapter(u)[0]!='html':self.links.append((u,'embed'))
    def handle_data(self,value):
        if self.inside:self.ld.append(value)
        if self.json_script:self.payloads.append(value)
        if not self.suppress:
            self.visible.append(value)
            if self.anchor:self.label.append(value)
    def handle_endtag(self,tag):
        if tag=='script':self.json_script=False
        if tag in ('script','style'):self.inside=self.suppress=False
        if tag=='a' and self.anchor:
            self.links.append((self.anchor,' '.join(self.label).strip()))
            self.anchor=''
    def postings(self):
        for s in self.ld:
            try:obj=json.loads(s)
            except ValueError:continue
            for item in walk(obj):
                if 'JobPosting' not in str(item.get('@type','')) or not item.get('title'):continue
                cities=[]
                for ent in walk(item.get('jobLocation',[])):
                    if 'addressLocality' in ent:
                        cities.append(str(ent['addressLocality'])+' '+str(ent.get('addressCountry','')))
                link=clean(urljoin(self.base,item.get('url') or self.base))
                if link:yield job(link,item['title'],', '.join(cities),link,item.get('description'),
                                  item.get('employmentType'),item.get('datePosted'))

def walk(obj):
    if isinstance(obj,dict):
        yield obj
        for v in obj.values():yield from walk(v)
    elif isinstance(obj,list):
        for x in obj:yield from walk(x)

CAREER=re.compile(r'karriere|career|stellenangebot|stellenmarkt|offene.stellen|jobs?\b|join.us|vacanc|open.positions|arbeiten.bei',re.I)
