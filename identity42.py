"""V4.2 identity-only checks. One serial Verifier per worker, no database writes."""
import re
import time
from urllib.parse import urlsplit

import research
from discovery import normalize
from network import Unavailable, clean
from registry import norm
from v4 import Probe, classify, redacted

LEI = re.compile(r'\b[A-Z0-9]{18}\d{2}\b', re.I)
REGISTER = re.compile(r'\b(hr[ab]|vr|pr|gnr|gsr) *(\d+)(?: ([a-z])\b)?\b')
LEGAL = re.compile(r'impressum|imprint|legal[ ./_-]?notice', re.I)


def contains(text, phrase):
    return bool(phrase and ' '+phrase+' ' in ' '+text+' ')


def assess(row, text):
    """Require one page of attributable proof. Never pool partial facts across pages."""
    flat = norm(text)
    name = norm(row['name'])
    parent = norm(row.get('parent'))
    target_lei = row['lei'].upper()
    leis = set(LEI.findall(text.upper()))
    number = normalize('reg_no', row.get('reg_no'))
    registrations = {''.join(parts) for parts in REGISTER.findall(flat)}
    court = normalize('court', row.get('court'))
    matches, conflicts = [], []
    if leis - {target_lei}:
        conflicts.append('other LEI')
    if number and re.search(r'\d', number) and registrations - {number}:
        conflicts.append('other registration')
    if contains(flat, parent) and parent != name:
        conflicts.append('parent present')
    if court:
        for declaration in re.finditer(r'\b(?:amtsgericht|registergericht(?: amtsgericht)?) ', flat):
            if not (flat[declaration.end():]+' ').startswith(court+' '):
                conflicts.append('different court')
                break
    if name.endswith(' gmbh') and re.search(r'\b'+re.escape(name)+r' (?:und )?co (?:kg|ohg|kgaa)\b', flat):
        conflicts.append('different legal form')
    if contains(flat, name):
        matches.append('legal name')
    if target_lei in leis:
        matches.append('LEI')
    if number in registrations:
        matches.append('registration')
    if court and re.search(r'\b(?:amtsgericht|registergericht(?: amtsgericht)?|ag) '+re.escape(court)+r'\b', flat):
        matches.append('court')
    street, postcode, city = (norm(row.get(k)) for k in ('street','postcode','city'))
    if street and postcode:
        local_codes = re.findall(r'\b'+re.escape(street)+r' (?:d |de )?(\d{5})\b', flat)
        if any(code != postcode for code in local_codes):
            conflicts.append('different postcode')
    if (re.search(r'\d', street) and re.fullmatch(r'\d{5}', postcode) and city
            and any(contains(flat, street+sep+postcode+' '+city) for sep in (' ', ' d ', ' de '))):
        matches.append('full address')
    basis = ''
    if 'legal name' in matches and not conflicts:
        if 'LEI' in matches:
            basis = 'legal name + LEI'
        elif 'registration' in matches and 'court' in matches:
            basis = 'legal name + registration + court'
        elif 'full address' in matches:
            basis = 'legal name + full address'
    return dict(matches=matches, conflicts=conflicts, basis=basis)


class Verifier(Probe):
    def verify(self, row, domain):
        self.trace = []
        self.stage = 'home'
        self.until = time.monotonic() + 100
        result = dict(verdict='unproven', reason='Insufficient legal evidence', proof='', basis='',
                      trace=self.trace, redirects=[], evidence=[])
        domain = domain.lower().removeprefix('www.')
        self.hosts = {domain, 'www.'+domain}
        site = clean('https://'+domain+'/')
        if not site or urlsplit(site).hostname != domain:
            return dict(result, verdict='error', reason='Invalid HTTPS domain', category='invalid_url')
        if str(row.get('correct')) == '0' and domain == row.get('domain'):
            return dict(result, verdict='conflict', reason='Operator veto')
        try:
            try:
                home = research.page(self, site)
            except Unavailable as exc:
                if classify(exc) not in {'tls_hostname','tls_sni','tls_handshake','tls_version',
                                         'tls_certificate','tls_expired','tls_self_signed',
                                         'dns','refused','timeout'}:
                    raise
                self.stage = 'canonical_retry'
                home = research.page(self, 'https://www.'+domain+'/')
                result['recovered'] = True
            result['canonical'] = redacted(home.base)
            evidence = result['evidence']
            evidence.append(dict(assess(row, research.visible(home)), url=redacted(home.base)))
            legal = next((u for u,label in home.links if urlsplit(u).hostname in self.hosts
                          and u != home.base and LEGAL.search(u+' '+label)), None)
            if evidence[0]['conflicts']:
                return dict(result, verdict='conflict', proof=evidence[0]['url'],
                            reason=', '.join(evidence[0]['conflicts']))
            if legal:
                self.stage = 'imprint'
                page = research.page(self, legal)
                evidence.append(dict(assess(row, research.visible(page)), url=redacted(page.base)))
            conflict = next((e for e in evidence if e['conflicts']), None)
            if conflict:
                result.update(verdict='conflict', proof=conflict['url'],
                              reason=', '.join(conflict['conflicts']))
            elif evidence[-1]['basis']:
                result.update(verdict='verified', basis=evidence[-1]['basis'],
                              proof=evidence[-1]['url'], reason='')
        except (Unavailable, ValueError) as exc:
            result.update(verdict='error', category=classify(exc), reason=str(exc)[:350])
        for event in self.trace:
            dest = event.get('location')
            if (dest and urlsplit(dest).hostname not in self.hosts
                    and dest not in result['redirects']):
                result['redirects'].append(dest)
        if result['redirects'] and result.get('category') != 'robots_redirect':
            result.pop('category', None)
            result.update(verdict='unproven', reason='Outside redirect requires independent verification')
        return result
