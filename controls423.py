"""Non-publishing operator controls for the fixed Atlas benchmark."""
import re
from contextlib import closing
import sqlite3

from discovery import compact
from registry import norm, now

MAX_RUN = 50
REVIEW_ACTIONS = {
    'address_mismatch': ('confirmed discrepancy', 'reject match', 'defer'),
    'ambiguous_court': ('confirmed ambiguity', 'reject match', 'defer'),
}
ACTIONS = {action for actions in REVIEW_ACTIONS.values() for action in actions}
HOSTING = ('squarespace.com','cloudfront.net','github.io','wixsite.com','wordpress.com',
           'azurewebsites.net','webflow.io','amazonaws.com','theconversionpros.com')
PARKING = ('domainmarkt.de','sedo.com','sedoparking.com','parkingcrew.net','dan.com','afternic.com')


def label(domain):
    part = domain.split('.')[0]
    try:
        return compact(part.encode('ascii').decode('idna'))
    except UnicodeError:
        return ''


def redirect_risk(row, domain, origins):
    """Classify an observed redirect. A similar label permits a probe, never a match."""
    def under(suffixes):
        return any(domain == s or domain.endswith('.'+s) for s in suffixes)

    if under(HOSTING):
        return 'shared infrastructure'
    if under(PARKING) or re.match(r'^ww[w]?\d+\.',domain):
        return 'possible parking'
    if domain.count('.') != 1:
        return 'unclassified host'
    target = label(domain)
    if len(target)<4:
        return 'weak or abbreviated label'
    parent = compact(row.get('parent') or '')
    if target in parent and parent != compact(row['name']):
        return 'possible parent'
    if origins and all(target == label(origin) for origin in origins):
        return 'possible migration'
    words = set(norm(row['name']).split()) - {'gmbh','holding','gesellschaft','limited'}
    if any(len(w)>=4 and compact(w) in target for w in words):
        return 'possible group or brand'
    return 'no clear relationship'


def ranked(plan,batch):
    jobs = plan.jobs[batch]
    if batch in ('P2','P3','Aliases'):
        return sorted(jobs,key=lambda p:-plan.quality[p]['points'])
    return jobs


def candidate(plan,batch,pair,rank,digest):
    lei,domain = pair
    row = plan.rows[lei]
    origins = []
    risk = ''
    held = ''
    if batch=='Redirects':
        origins = sorted({x['origin'] for x in plan.redirects[lei] if x['domain']==domain})
        risk = redirect_risk(row,domain,origins)
        if risk!='possible migration':
            held = risk
        elif plan.resolve(lei)['selected']:
            held = 'already selected'
    if batch=='P3' and rank>MAX_RUN:
        held = 'outside fixed pilot'
    if pair in plan.veto:
        held = 'operator veto'
    return dict(name=row['name'],lei=lei,domain=domain,rank=rank,origins=origins,
                risk=risk,held=held,priority=plan.quality.get(pair),
                token=None if held else digest([plan.key,batch,pair,origins,rank]))


def select_pending(items,tokens,limit):
    if type(limit) is not int or not 1<=limit<=MAX_RUN:
        raise ValueError('Choose a limit from 1 to 50')
    if (not isinstance(tokens,list) or not 1<=len(tokens)<=limit
            or not all(isinstance(t,str) and len(t)==64 for t in tokens)
            or len(set(tokens))!=len(tokens)):
        raise ValueError('Choose distinct candidates within the limit')
    selected = set(tokens)
    pairs = [(i['lei'],i['domain']) for i in items if i['token'] in selected]
    if len(pairs)!=len(tokens):
        raise ValueError('Stale or held candidate. Refresh the preview.')
    return pairs


class ReviewLog:
    """Append-only annotations for one immutable evidence attempt."""
    def __init__(self,db,path):
        self.path = path
        db.execute('create table if not exists reviews423 (lei,domain,attempt,action,stamp)')
        self.entries = [dict(lei=a,domain=b,attempt=c,action=d,stamp=e)
                        for a,b,c,d,e in db.execute('select * from reviews423 order by rowid')]

    def current(self,attempt):
        return next((e for e in reversed(self.entries) if e['attempt']==attempt),None)

    def save(self,pair,attempt,action):
        if action not in ACTIONS:
            raise ValueError('Unknown review action')
        entry = dict(lei=pair[0],domain=pair[1],attempt=attempt,action=action,stamp=now())
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('insert into reviews423 values(:lei,:domain,:attempt,:action,:stamp)',entry)
        self.entries.append(entry)
