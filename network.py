"""Small HTTPS-only, public-address, read-only client for scheduled scans."""
import http.client
import ipaddress
import re
import socket
import time
import ssl
from resilience import delay as retry_delay,category
import urllib.parse as url
import urllib.robotparser as robots

class Unavailable(Exception):
    def __init__(self,message,until=0):
        self.until=until
        super().__init__(message)

def clean(raw):
    """Accept public HTTPS URLs only. DNS is checked again for each connection."""
    if not raw or len(raw)>7500 or re.search(r'[\x00-\x20\\]',raw):
        return ''
    try:
        p=url.urlsplit(raw)
        host=(p.hostname or '').encode('idna').decode()
        if (p.scheme!='https' or p.port not in (443,None) or p.username is not None
            or not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,63}',host)
            or host.endswith(('.internal','.local','.localhost','.home','.lan'))):
            return ''
        return url.urlunsplit(('https',host,url.quote(p.path or '/',safe="/:%@&+=,;!$'()*~-_"),
                               url.quote(p.query,safe="&=:/%+;?@,!$'()*~-_"),''))
    except (ValueError,UnicodeError):
        return ''

class PublicHTTPS(http.client.HTTPSConnection):
    def connect(self):
        infos=socket.getaddrinfo(self.host,443,type=socket.SOCK_STREAM)
        last=None
        for af,kind,proto,_,addr in infos:
            ip=ipaddress.ip_address(addr[0])
            if not ip.is_global or ip.is_multicast or ip.is_reserved:
                continue
            conn=socket.socket(af,kind,proto)
            try:
                conn.settimeout(self.timeout)
                conn.connect(addr)
                self.sock=self._context.wrap_socket(conn,server_hostname=self.host)
                return
            except OSError as e:
                conn.close()
                last=e
        raise Unavailable(str(last or 'No public address'))

class Client:
    def __init__(self,cfg):
        self.agent='CompanyAtlas/3.0 (public company research'+(
            ', '+cfg['contact'] if cfg.get('contact') else '')+')'
        import threading
        self.locks=[threading.RLock() for _ in range(257)]
        self.rules={}
        self.last={}
        self.health={}
        self.dirty=set()
        self.mutex=threading.Lock()
        self.until=float('inf')
        self.calls=0
        self.ctx=ssl.create_default_context()

    def expired(self):
        return time.monotonic()>=self.until

    def _raw(self,link,limit,delay,timeout):
        p=url.urlsplit(link)
        with self.locks[hash(p.hostname)%257]:
            h=p.hostname
            stats=self.health.setdefault(h,[0,0,'',0,1.3])
            if stats[3]>time.time():
                raise Unavailable(f'{h} cooldown: {stats[2]}',stats[3])
            try:
                ans=self._request(p,limit,max(delay,stats[4]),timeout)
                code=ans[0]
                if code in (403,429,502,503,504):
                    raise Unavailable(f'HTTP {code} at {h}',stats[3])
                if code>=400:
                    stats[1]+=1
                    stats[2]=f'HTTP {code}'
                else:
                    stats[0]+=1
                    stats[2]='OK'
                    stats[4]=max(1.3,stats[4]*.9)
                return ans
            except Unavailable as e:
                stats[1]+=1
                stats[2]=category(str(e))+': '+str(e)[:140]
                stats[4]=min(30,stats[4]*2)
                raise
            finally:
                with self.mutex:self.dirty.add(h)

    def flush(self,db):
        with self.mutex:
            changed=[(h,*self.health[h]) for h in self.dirty]
            self.dirty.clear()
        db.executemany('insert or replace into health values(?,?,?,?,?,?)',changed)

    def _request(self,p,limit,delay,timeout):

        pause=self.last.get(p.hostname,0)+delay-time.monotonic()
        if time.monotonic()+max(pause,0)>=self.until:
            raise Unavailable('Run time budget reached')
        if pause>60:raise Unavailable('Host requests long delay')
        if pause>0: time.sleep(pause)
        if len(self.last)>60000:
            self.last={h:t for h,t in self.last.copy().items() if time.monotonic()-t<120}
        self.last[p.hostname]=time.monotonic()
        con=PublicHTTPS(p.hostname,timeout=timeout,context=self.ctx)
        self.calls+=1
        try:
            con.request('GET',p.path+('?' +p.query if p.query else ''),
                        headers={'User-Agent':self.agent,'Accept-Encoding':'identity'})
            r=con.getresponse()
            if r.status in (403,429,502,503,504):
                seconds=retry_delay(r.getheader('Retry-After'),300 if r.status==429 else 30)
                self.health[p.hostname][3]=int(time.time())+seconds+1
            if r.status!=200: return r.status,r.getheader('Location',''),b''
            if r.getheader('Content-Encoding','identity')!='identity':
                raise Unavailable('Unsupported transfer encoding')
            if getattr(self,'sink',None) is not None:
                size=0
                while True:
                    if self.cancel.is_set():raise InterruptedError('Download paused')
                    block=r.read(1024*1024)
                    if not block:break
                    size+=len(block)
                    if size>limit:raise Unavailable('Download exceeded size limit')
                    self.sink.write(block)
                if r.length not in (0,None):raise Unavailable('Incomplete download')
                return 200,'',b''
            data=r.read(limit+1)
            if len(data)>limit: raise Unavailable('Response exceeded size limit')
            return 200,'',data
        except (OSError,http.client.HTTPException,ValueError) as e:
            raise Unavailable(str(e)) from e
        finally:
            con.close()

    def _policy(self,host):
        if host not in self.rules:
            path='https://'+host+'/robots.txt'
            parser=robots.RobotFileParser(path)
            
            for _ in range(4):
                code,loc,data=self._raw(path,1024*1024,1.3,12)
                if code in (404,410): parser.allow_all=True
                elif code==200:
                    body=data.decode('utf-8-sig','replace')
                    if '<html' in body.lower():raise Unavailable('robots HTML instead of policy')
                    parser.parse(body.splitlines())
                elif code in (301,302,307,308) and loc:
                    path=clean(url.urljoin(path,loc))
                    if not path or url.urlsplit(path).hostname!=host:break
                    continue
                else:raise Unavailable(f'robots HTTP {code} at {host}')
                if len(self.rules)>4000:self.rules.clear()
                self.rules[host]=parser
                break
        rule=self.rules.get(host)
        if rule is None: raise Unavailable('robots policy unavailable or access denied')
        return rule

    def get(self,link,limit=15_000_000,api=False,timeout=18,allowed=None):
        for _ in range(6):
            link=clean(link)
            if not link: raise Unavailable('Invalid HTTPS URL')
            host=url.urlsplit(link).hostname
            if allowed and not any(host==x or host.endswith('.'+x) for x in allowed):
                raise Unavailable('Redirect outside allowed domain')
            delay=1.3
            if not api:
                with self.locks[hash(host)%257]:
                    rule=self._policy(host)
                if not rule.can_fetch(self.agent,link):
                    raise Unavailable('Disallowed by robots.txt')
                delay=max(delay,rule.crawl_delay(self.agent) or 0)
                rate=rule.request_rate(self.agent)
                if rate: delay=max(delay,rate.seconds/max(1,rate.requests))
            code,loc,data=self._raw(link,limit,delay,timeout)
            if code==200:return data,link
            if code in (301,302,303,307,308) and loc:
                link=url.urljoin(link,loc)
            else:raise Unavailable(f'HTTP {code} at {host}')
        raise Unavailable('Too many redirects')
