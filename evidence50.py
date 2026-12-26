"""Conservative offline interpretation of Atlas observations. All queues require review."""
import re
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlsplit

from network import clean
from portals import adapter

PROVIDERS = {'html', 'ashby', 'greenhouse', 'lever', 'lever-eu', 'personio',
             'recruitee', 'smartrecruiters', 'workable'}
PROOFS = {'LEI on page', 'legal name + registration', 'legal name + postcode',
          'name variant + street + postcode'}
TEXT = {'Overview', 'About', 'Product'}
KINDS = TEXT | {'Identity', 'Technology', 'Role', 'Career link', 'Feed', 'Sector signal',
                'Sector consensus', 'Sector conflict', 'Model signal', 'Project', 'Team',
                'Working language', 'Operations', 'Employees', 'Industry code', 'Hiring signal',
                'Parent', 'Parent HQ', 'Business model', 'Recruitment inbox', 'Project ID',
                'Candidate', 'Redirect', 'News', 'Market'}


def present(value):
    return bool(value and value.strip() and value.strip().casefold() != 'unknown')


def url(value):
    result = clean(value or '')
    if result and all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', k)
                      for k in urlsplit(result).hostname.split('.')):
        return result
    return ''


def host(link):
    return (urlsplit(link).hostname or '').removeprefix('www.') if link else ''


def board_key(link):
    if not link:
        return None
    provider, token = adapter(link)
    p = urlsplit(link)
    return (provider, token) if token else ('html', host(link), p.path, p.query)


def feed_url(key):
    """Compare with the provider and tenant used by portals.public_feed without fetching."""
    provider, token = key[:2]
    return {
        'ashby': f'https://api.ashbyhq.com/posting-api/job-board/{token}',
        'greenhouse': f'https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true',
        'lever': f'https://api.lever.co/v0/postings/{token}?mode=json',
        'lever-eu': f'https://api.eu.lever.co/v0/postings/{token}?mode=json',
        'personio': f'https://{token}/xml',
        'recruitee': f'https://{token}/api/offers/',
        'smartrecruiters': f'https://api.smartrecruiters.com/v1/companies/{token}/postings?limit=100',
        'workable': f'https://apply.workable.com/api/v1/widget/accounts/{token}'
    }.get(provider, '')


def age(stamp, now):
    if not stamp:
        return 'missing'
    try:
        date = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if date.tzinfo is None:
            return 'invalid'
        delta = (now - date.astimezone(timezone.utc)).total_seconds()
    except (ValueError, OverflowError):
        return 'invalid'
    if delta < 0:
        return 'future'
    return '0-30d' if delta <= 30*86400 else '31-90d' if delta <= 90*86400 else 'over 90d'


def collisions(db):
    indexes = {}
    for kind, key in [('website', host), ('board', board_key)]:
        total, active = Counter(), Counter()
        for value, status in db.execute(f"select {kind},status from company where {kind}!=''"):
            k = key(url(value))
            if k:
                total[k] += 1
                if status == 'active':
                    active[k] += 1
        indexes[kind] = total, active
    return indexes


def sharing(indexes):
    return {k: dict(unique_all=len(all_keys), unique_active=len(active),
                    shared_active=sum(n > 1 for n in active.values()),
                    active_on_shared_active=sum(n for n in active.values() if n > 1),
                    active_on_shared_any=sum(n for key, n in active.items() if all_keys[key] > 1))
            for k, (all_keys, active) in indexes.items()}


def evaluate(c, facts, evidence, attempts, vetoes, indexes, now):
    """Match the exact terminal attempt, dated proof, domain and due time before using text."""
    site, board = url(c['website']), url(c['board'])
    domain, key = host(site), board_key(board)
    provider = key[0] if key else ''
    stamp = c['checked']
    age_band = age(stamp, now)
    terminal = [a for a in attempts if a['stamp'] == stamp and a['outcome'] not in ('paused', 'retry')]
    due = c['due']
    valid_time = age_band in ('0-30d', '31-90d', 'over 90d')
    fresh = valid_time and isinstance(due, int) and due > now.timestamp()
    latest = bool(fresh and c['result'] in ('partial', 'complete') and len(terminal) == 1
                  and terminal[0]['outcome'] == c['result'] and attempts[-1] == terminal[0]
                  and all((a['stamp'] or '') <= stamp for a in attempts))
    aligned = [f for f in facts if latest and f['last_seen'] == stamp and present(f['value'])]
    same = [f for f in aligned if domain and host(url(f['url'])) == domain]
    proof = [f for f in same if f['kind'] == 'Identity' and f['value'] == ' '.join(c['name'].split())[:420]
             and ((f['confidence'] == 'matched' and f['basis'] in PROOFS) or
                  (f['confidence'] == 'reviewed' and f['basis'] == 'operator approved'
                   and c['site_basis'] == 'approved.csv / approved'))]
    prior = any(f['kind'] == 'Identity' and host(url(f['url'])) == domain and domain
                and f['confidence'] in ('matched','reviewed')
                and age(f['last_seen'], now) in ('0-30d','31-90d','over 90d') for f in facts)
    origins = {host(url(e['website'])) for e in evidence if present(e['website'])}
    others = origins - {'', domain}
    site_source = bool(domain and any(host(url(e['website'])) == domain and present(e['source'])
                                      and present(e['basis']) for e in evidence))
    shared = bool(domain and indexes['website'][0][domain] > 1)
    shared_board = bool(key and indexes['board'][0][key] > 1)
    issues = []
    if not site:
        issues.append('invalid site' if present(c['website']) else 'missing site')
    if shared:
        issues.append('shared website')
    if '' in origins:
        issues.append('invalid evidence URL')
    if others:
        issues.append('competing evidence')
    if domain and domain in vetoes:
        issues.append('negative review')
    if c['site_basis'] == 'approved.csv / approved' and not any(
            e['source'] == 'approved.csv' and e['basis'] == 'approved'
            and host(url(e['website'])) == domain for e in evidence):
        issues.append('missing approval evidence')
    if not present(c['site_basis']):
        issues.append('missing site basis')
    if c['verified'] != 1:
        issues.append('unverified')
    if not latest:
        issues.append('check due or unsupported')
    if not proof:
        issues.append('missing aligned identity')
    supported = not issues
    excerpts = sorted({(f['kind'], f['url'], ' '.join(f['value'].split())) for f in same
                       if f['kind'] in TEXT and f['basis'] == 'excerpt' and f['confidence'] == 'observed'
                       and len(' '.join(f['value'].split())) >= 20})
    conflict = any(f['kind'] == 'Sector conflict' for f in aligned)
    text = ' '.join(dict.fromkeys(t for _, _, t in excerpts))[:12000] if supported else ''
    if supported:
        cohort = 'needs company text' if not text else 'text with conflict' if conflict else 'text trial'
    elif domain and (shared or others or domain in vetoes):
        cohort = 'identity conflict'
    elif present(c['website']):
        cohort = 'site review'
    elif present(c['board']):
        cohort = 'board only'
    else:
        cohort = 'no selected links'
    basis = c['board_basis']
    link = any(f['kind'] == 'Career link' and f['confidence'] == 'linked'
               and url(f['value']) == board for f in same)
    trusted = basis == 'approved' or (basis == 'official link' and link) or (
        basis == 'snapshot' and host(board) == domain)
    expected_feed = feed_url(key) if key else ''
    feed = any(f['kind'] == 'Feed' and f['basis'] == 'public ATS' and f['confidence'] == 'observed'
               and expected_feed and url(f['url']) == board and url(f['value']) == expected_feed for f in aligned)
    role = any(f['kind'] == 'Role' and f['basis'] in ('career link', 'ATS listing')
               and board and host(url(f['url'])) == host(board) for f in aligned)
    status = next((why for blocked, why in (
        (not board, 'missing or malformed'), (shared_board, 'shared board'),
        (not supported, 'site needs review'), (not trusted, 'link needs review'),
        (c['readable'] != 1, 'no readable flag'), (provider != c['provider'], 'provider mismatch'),
        (not (role if provider == 'html' else feed), 'missing aligned role or feed')
    ) if blocked), 'supported for review')
    board_review = status == 'supported for review'
    return dict(cohort=cohort, site=site, domain=domain, issues=issues, shared=shared,
                identity_proof=bool(proof), prior_identity=prior, supported=supported,
                age=age_band, fresh=fresh,
                latest=latest, board=board, detected=provider, shared_board=shared_board,
                board_status=status, site_source=site_source,
                board_review=board_review, role=role, feed=feed, conflict=conflict,
                text=text, sources=sorted({u for _, u, _ in excerpts}) if text else [],
                aligned=sorted({f['kind'] for f in aligned if f['kind'] in KINDS}))
