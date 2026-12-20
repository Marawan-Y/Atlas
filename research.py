"""One entity in, evidence out. Worker threads never write the registry."""
import re
import sqlite3
import time
import zlib
import threading
from urllib.parse import urlsplit
from registry import norm
from network import Client, Unavailable, clean
from enrich import discover, website
from portals import Page, CAREER, adapter, public_feed
from taxonomy import classify
from language import infer
from signals_v2 import embedded as embedded_jobs,ownership

class Cached(Client):
    """Bounded public page cache, separate from the durable business data."""
    def __init__(self,cfg,path):
        super().__init__(cfg)
        self.guard=threading.Lock()
        self.slots=[threading.Lock() for _ in range(193)]
        self.disk=sqlite3.connect(path,check_same_thread=False)
        self.disk.execute('CREATE TABLE IF NOT EXISTS page(url PRIMARY KEY,final,data,expiry)')
        self.disk.execute('CREATE INDEX IF NOT EXISTS eviction ON page(expiry)')
        self.disk.execute('DELETE FROM page WHERE expiry<?',(time.time(),))
        self.disk.commit()
        self.size=self.disk.execute('SELECT coalesce(sum(length(data)),0) FROM page').fetchone()[0]
        self.ttl=cfg['cache_hours']*3600
        self.limit=cfg['cache_mb']*1024**2

    def get(self,link,limit=15_000_000,api=False,timeout=18,allowed=None):
        link=clean(link)
        if not link:raise Unavailable('Invalid URL')
        if not self.ttl or not self.limit or limit>15_000_000:
            return super().get(link,limit,api,timeout,allowed)
        key=str((link,api,allowed,limit))
        with self.slots[hash(key)%len(self.slots)]:
            with self.guard:
                row=self.disk.execute('select final,data from page where url=? and expiry>?',(key,time.time())).fetchone()
            if row:return zlib.decompress(row[1]),row[0]
            raw,final=super().get(link,limit,api,timeout,allowed)
            payload=zlib.compress(raw,2)
            with self.guard,self.disk:
                self.disk.execute('insert or replace into page values(?,?,?,?)',(key,final,payload,time.time()+self.ttl))
                self.size+=len(payload)
                if self.size>self.limit:
                    self.disk.execute('DELETE FROM page WHERE rowid IN (SELECT rowid FROM page ORDER BY expiry LIMIT 256)')
                    self.size=self.disk.execute('SELECT coalesce(sum(length(data)),0) FROM page').fetchone()[0]
            return raw,final

class DiscoveryDown(Exception):pass

def host(url):
    return (urlsplit(url).hostname or '').removeprefix('www.')

def same(url,home):
    return host(url)==host(home) or host(url).endswith('.'+host(home))

def page(net,url):
    raw,final=net.get(url,limit=3000000)
    return Page(raw,final)

def visible(p):
    return ' '.join(' '.join(p.visible).split())[:100000]

def identity(c,text):
    if re.fullmatch('[A-Z0-9]{18}[0-9]{2}',c['lei']) and re.search(r'(?<!\w)'+re.escape(c['lei'])+r'(?!\w)',text,re.I):return 'LEI on page'
    flat=' '+norm(text)+' '
    reg=norm(c['reg_no'])
    exact=' '+c['namekey']+' ' in flat
    street=norm(c.get('street',''))
    if len(c['namekey'])<5:return ''
    if not exact:
        # Limited spelling flexibility only with independent address evidence.
        if not (len(street)>5 and ' '+street+' ' in flat and
                c['namekey'].replace(' ','') in flat.replace(' ','') and
                re.fullmatch(r'\d{5}',c['postcode']) and ' '+c['postcode']+' ' in flat):
            return ''
    stated=re.findall(r'\b(hr[ab]|vr|pr|gnr)\s*(\d+)\b',flat)
    if stated and reg.strip() and re.search(r'\d',reg):
        if not any((k+n)==reg.replace(' ','') for k,n in stated):return ''
    if not exact:return 'name variant + street + postcode'
    if reg and re.search(r'\d',reg) and ' '+reg+' ' in flat:return 'legal name + registration'
    if re.fullmatch(r'\d{5}',c['postcode']) and ' '+c['postcode']+' ' in flat:
        return 'legal name + postcode'
    return ''

TECH=re.compile(r'(?<!\w)(Python|C\+\+|JavaScript|TypeScript|Java|Rust|ROS ?2?|MQTT|SQL|Docker|Kubernetes|SAP|Azure|AWS|TensorFlow|PyTorch|AI|KI|ML|LLMs?|PLC|SPS|CAD|LiDAR|machine learning|computer vision|embedded systems)(?!\w)',re.I)
ROLE=re.compile(r'engineer|entwickler|techniker|scientist|analyst|consultant|manager|designer|spezialist|technician|architect|developer|kaufmann|ausbildung',re.I)
GROUPS={'About':r'about|über.uns|unternehmen|company|profil','Product':r'product|produkt|lösung|solution|leistung|service',
        'Project':r'projekt|project|case.stud|referenz','News':r'news|presse|aktuelles','Team':r'team|abteilung|department'}
CONTACT=re.compile(r'\b(?:jobs|careers?|karriere|bewerbung|recruiting|recruitment|hr|talent)@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',re.I)

def inspect(c,net,cfg):
    site=website(c['website'])
    board=clean(c['board'])
    facts=[]
    warnings=[]
    data=dict(website=site,board=board,site_basis=c['site_basis'],board_basis=c['board_basis'],
              verified=0,readable=0,provider='',reason='',result='unresolved',facts=facts,
              industry=c['industry'],scope=c['scope'])
    def add(kind,val,url,basis='page text',confidence='observed'):
        val=' '.join(str(val).split())[:420]
        record=(kind,val,url,basis,confidence)
        if val and record not in facts and len(facts)<240:facts.append(record)
    if c.get('conflict') and c['site_basis']!='approved.csv / approved':
        data.update(result='review',reason='Competing candidate domains')
        return data
    if not site and board and c['board_basis']=='brand lead' and adapter(board)[0]=='html':
        site=clean('https://'+urlsplit(board).netloc+'/')
        data.update(website=site,site_basis='brand lead')
    if not site and cfg['lookup'] and c['board_basis']!='approved':
        try:found=discover(net,c)
        except Exception as e:raise DiscoveryDown(str(e)) from e
        for link,proof,exact in found:add('Candidate',link,proof,'LEI' if exact else 'name','candidate')
        if len({host(x[0]) for x in found})>1:
            data.update(result='review',reason='Ambiguous discovery')
            return data
        if found:
            site,proof,exact=found[0]
            data.update(website=site,site_basis='Wikidata / '+('LEI' if exact else 'name'))
    trusted_board=c['board_basis']=='approved'
    if not site and not trusted_board:
        data['reason']='No identity match' if cfg['lookup'] else 'No domain supplied • lookup disabled'
        return data
    def signals(text,url):
        for lang,pattern in [('English',r'working language is english|arbeitssprache (?:ist )?englisch'),('German',r'working language is german|arbeitssprache (?:ist )?deutsch')]:
            if re.search(pattern,text,re.I):add('Working language',lang,url,'explicit phrase','signal')
        for tech in sorted(set(TECH.findall(text)))[:30]:add('Technology',tech,url,'mention','signal')
        for email in CONTACT.findall(text)[:4]:add('Recruitment inbox',email,url)
        for tag,pattern in [('English hiring','fluent english|english required|working language is english'),
                            ('Junior hiring',r'\bjunior\b|berufseinsteiger|entry.level'),
                            ('German hiring','fließend deutsch|german required|deutschkenntnisse')]:
            if re.search(pattern,text,re.I):add('Hiring signal',tag,url,'phrase','signal')
    if site:
        home=page(net,site)
        if not same(home.base,site):
            data.update(result='review',reason='Different domain after redirect')
            add('Redirect',home.base,site)
            return data
        proof=home
        match=identity(c,visible(home))
        if c['site_basis']=='approved.csv / approved':match='operator approved'
        if not match:
            legal=next((u for u,t in home.links if same(u,site) and re.search('impressum|imprint|legal.notice',u+' '+t,re.I)),None)
            if legal:
                proof=page(net,legal)
                if same(proof.base,site):match=identity(c,visible(proof))
        if not match:
            data.update(result='review',reason='Identity could not be verified')
            return data
        data.update(verified=1,website=home.base)
        add('Identity',c['name'],proof.base,match,'reviewed' if 'operator' in match else 'matched')
        ownership(home,c,add,data)
        pages=[('Overview',home)]
        grouped={}
        careers=[]
        def links(p):
            for u,t in p.links:
                label=u+' '+t
                if (same(u,site) or adapter(u)[0]!='html' or host(u).endswith(('.myworkdayjobs.com','.softgarden.io','.smartrecruiters.com','.recruitee.com','.greenhouse.io')) or host(u)=='join.com') and (CAREER.search(label) or adapter(u)[0]!='html'):
                    if u not in careers:careers.append(u)
                elif same(u,site) and u!=home.base:
                    for kind,pattern in GROUPS.items():
                        if re.search(pattern,label,re.I):
                            grouped.setdefault(kind,u)
                            break
        links(home)
        for kind,u in list(grouped.items())[:cfg['pages']]:
            try:
                p=page(net,u)
                if not same(p.base,site):continue
                pages.append((kind,p))
                links(p)
            except Unavailable as e:warnings.append(kind+' '+str(e))
        for kind,p in pages:
            text=visible(p)
            if len(text)<20:continue
            add(kind,text,p.base,'excerpt')
            signals(text,p.base)
            if kind in ('About','Overview','Product'):
                suggestion=infer(text[:12000])
                cat=classify(text[:4000])
                rule_matched=cat!='Unknown'
                if suggestion:
                    label,cosine,words=suggestion
                    add('Model signal',label,p.base,'TF-IDF '+str(cosine)+' • '+', '.join(words),'inferred')
                    if cat=='Unknown':cat=label
                if cat!='Unknown':
                    add('Sector signal',cat,p.base,'text classification','inferred')
                    if not data['industry']:data['industry']=cat
                    if suggestion and suggestion[0]!=cat:
                        add('Sector conflict',suggestion[0]+' vs '+cat,p.base,'classifier disagreement','review')
                    elif suggestion and rule_matched:
                        add('Sector consensus',cat,p.base,'text evidence','signal')
                if re.search(r'\b(we operate in|offices in|standorte in|wir sind in) (?:over |mehr als )?(?:[2-9]|[1-9]\d+) (?:countries|ländern)',text,re.I):
                    add('Operations','Multinational',p.base,'statement','inferred')
                    if data['scope']=='Unknown':data['scope']='Multinational signal'
                for label,pat in [('B2B',r'\bb2b\b'),('B2C',r'\bb2c\b')]:
                    if re.search(pat,text,re.I):add('Business model',label,p.base,'keyword','signal')
                m=re.search(r'\b([\d.,]+)\s+(employees|mitarbeitende|mitarbeiter)\b',text,re.I)
                if m:add('Employees',m[0],p.base,'statement','signal')
        if board and c['board_basis']=='snapshot' and same(board,site):
            trusted_board=True
        if careers and not trusted_board:
            board=next((u for u in careers if adapter(u)[0]!='html'),careers[0])
            data.update(board=board,board_basis='official link')
            trusted_board=True
        for link in careers[:8]:
            origin=next((p.base for _,p in pages if any(u==link for u,_ in p.links)),home.base)
            add('Career link',link,origin,'navigation','linked')
    if board and trusted_board:
        try:
            provider,token=adapter(board)
            p=None
            if provider=='html':
                p=page(net,board)
                signals(visible(p),p.base)
                embedded=next((u for u,_ in p.links if adapter(u)[0]!='html'),None)
                if embedded:
                    board=embedded
                    provider,token=adapter(board)
                    data.update(board=board,board_basis='embedded')
            data['provider']=provider
            if provider!='html':
                jobs,feed=public_feed(net,provider,token)
                data['readable']=1
                add('Feed',feed,board,'public ATS')
            else:
                jobs=list(p.postings())+list(embedded_jobs(p))
                data['readable']=int(bool(jobs))
                for u,t in p.links:
                    if same(u,p.base) and 5<len(t)<160 and ROLE.search(t):
                        add('Role',t,u,'career link','signal')
                        data['readable']=1
                if not data['readable']:warnings.append('No interpretable postings • static page only')
            for j in jobs[:100]:
                add('Role',j['title'],j['url'],'ATS listing','observed')
                signals(j['desc'][:12000]+' '+j['title'],j['url'])
        except (Unavailable,ValueError,KeyError,TypeError) as e:
            warnings.append('Careers '+str(e))
            data['until']=getattr(e,'until',0)
            data['retryable']=not any(x in str(e) for x in ('403','Disallowed','denied'))
    complete=data['verified'] and data['industry'] and data['readable'] and not warnings
    if not data['verified']:warnings.append('Missing verified site')
    if not data['industry']:warnings.append('Missing industry')
    if not trusted_board:warnings.append('Missing trusted career source')
    data.update(result='complete' if complete else 'partial',reason=' | '.join(warnings)[:500])
    return data
