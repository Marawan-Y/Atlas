"""V4.2.1 identity-only checks. One serial Verifier per worker, no database writes."""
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
LEGAL = re.compile(r'impressum|imprint|legal[ ./_-]?(?:notice|note)\b', re.I)


def contains(text, phrase):
    return bool(phrase and ' '+phrase+' ' in ' '+text+' ')


COURT_LABEL = re.compile(
    r'\b(?:(?:registergericht|registry court|registration court|register court)'
    r'(?: (?:amtsgericht|ag))?|amtsgericht(?: ag)?) ')
NUMBER_LABEL = re.compile(
    r'\b(?:registration (?:number|no)|register number|(?:handels)?register(?:nummer| nr)) (\d+)\b')


def address_fields(row, flat, matches, conflicts):
    """Expand only a street suffix before a house number. Require the complete postal block."""
    def expand(s):
        return re.sub(r'str(?= \d)', 'strasse', s)

    street = expand(norm(row.get('street')))
    postcode, city = norm(row.get('postcode')), norm(row.get('city'))
    house = re.fullmatch(r'(.+?) (\d+[a-z]?(?: \d+[a-z]?)?)', street)
    if not house or not re.fullmatch(r'\d{5}', postcode) or not city:
        return
    cities = [city]
    if (postcode, city) == ('79098', 'freiburg im breisgau'):
        cities.append('freiburg')
    flat = expand(flat)
    block = re.compile(r'\b'+re.escape(house[1])+r' (\d+[a-z]?(?: \d+[a-z]?)?) (?:d |de )?(\d{5}) ')
    for found in block.finditer(flat):
        trailing = flat[found.end():]+' '
        if found[1] != house[2]:
            conflicts.append('different house number')
        elif found[2] != postcode:
            conflicts.append('different postcode')
        elif not any(trailing.startswith(c+' ') for c in cities):
            conflicts.append('different city')
        elif 'full address' not in matches:
            matches.append('full address')


def registration_fields(row, flat, matches, conflicts):
    number = normalize('reg_no', row.get('reg_no'))
    registrations = {''.join(parts) for parts in REGISTER.findall(flat)}
    court = normalize('court', row.get('court'))
    if number and re.search(r'\d', number) and registrations - {number}:
        conflicts.append('other registration')
    if number in registrations:
        matches.append('registration')
    if not court:
        return
    for declaration in COURT_LABEL.finditer(flat):
        if not (flat[declaration.end():]+' ').startswith(court+' '):
            conflicts.append('different court')
        elif 'court' not in matches:
            matches.append('court')
    # Standalone AG can be a corporate suffix. Require an adjacent registry entry.
    if 'court' not in matches and not norm(row['name']).endswith(' ag'):
        for entry in REGISTER.finditer(flat):
            before, after = flat[:entry.start()].strip(), flat[entry.end():].strip()
            if re.search(r'\bag [a-zäöü]+$', before) or after.startswith('ag '):
                if (' '+before).endswith(' ag '+court) or (' '+after+' ').startswith(' ag '+court+' '):
                    matches.append('court')
                else:
                    conflicts.append('different court')
    expected = re.fullmatch(r'(?:hr[ab]|vr|pr|gnr|gsr)(\d+)', number)
    if not expected:
        return
    for declaration in NUMBER_LABEL.finditer(flat):
        if declaration[1] != expected[1]:
            conflicts.append('other registration')
        elif ('legal name' in matches and 'court' in matches and 'full address' in matches
              and 'registration' not in matches):
            matches.extend(['registration', 'labelled number without register type'])


def assess(row, text):
    """Require one page of attributable proof. Never pool partial facts across pages."""
    flat = norm(text)
    name = norm(row['name'])
    parent = norm(row.get('parent'))
    target_lei = row['lei'].upper()
    leis = set(LEI.findall(text.upper()))
    matches, conflicts = [], []
    if leis - {target_lei}:
        conflicts.append('other LEI')
    if contains(flat, parent) and parent != name:
        conflicts.append('parent present')
    form = re.fullmatch(r'(.+) (gmbh|gbr|ag|kg|ohg|ug|se)', name)
    if form:
        forms = re.findall(r'\b'+re.escape(form[1])+r' (gmbh|gbr|ag|kg|ohg|ug|se)\b', flat)
        if set(forms) - {form[2]}:
            conflicts.append('different legal form')
    if name.endswith(' gmbh') and re.search(r'\b'+re.escape(name)+r' (?:und )?co (?:kg|ohg|kgaa)\b', flat):
        conflicts.append('different legal form')
    if contains(flat, name):
        matches.append('legal name')
    if target_lei in leis:
        matches.append('LEI')
    address_fields(row, flat, matches, conflicts)
    registration_fields(row, flat, matches, conflicts)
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
