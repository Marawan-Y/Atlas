"""V4.2.3 identity-only checks. One serial Verifier per worker, no database writes."""
import re
import time
from urllib.parse import urlsplit

import research
from quality42 import page_context
from discovery import normalize
from network import Unavailable, clean
from registry import norm
from v4 import Probe, classify, redacted

LEI = re.compile(r'\b[A-Z0-9]{18}\d{2}\b', re.I)
REGISTER = re.compile(r'\b(h *r *[ab]|vr|pr|gnr|gsr) *(?:nr |no |nummer )?(\d+)(?: *([a-z])\b)?\b')
LEGAL = re.compile(r'\b(?:impressum|imprint|anbieterkennzeichnung|anbieterinformation|'
                   r'legal(?:[ ./_-]?(?:notice|note|information|disclosure|details))?|'
                   r'mentions l[ée]gales|rechtliche hinweise)\b', re.I)
BRIDGE = re.compile(r'\b(?:contact|kontakt|about|über uns|ueber uns)\b', re.I)
PARKED = re.compile(r'\b(?:this domain (?:name )?is (?:for sale|parked)|buy this domain|'
                    r'diese domain steht zum verkauf|domain kaufen|domain parking|'
                    r'parking by sedo)\b')
ADDRESS = {'different house number', 'different postcode', 'different city'}


def linked(page, hosts, pattern, visited):
    for url, label in page.links:
        parsed = urlsplit(url)
        if parsed.hostname in hosts and url not in visited and (
                pattern.search(label) or pattern.search(parsed.path.replace('_', ' '))):
            return url


def contains(text, phrase):
    return bool(phrase and ' '+phrase+' ' in ' '+text+' ')


COURT_LABEL = re.compile(
    r'\b(?:(?:registergericht|registry court|registration court|register court)'
    r'(?: (?:amtsgericht|ag|district court|local court))?|amtsgericht(?: ag)?|district court|local court) (?:in |of )?')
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


def court_text(text):
    # Explicit jurisdiction aliases only. Frankfurt (Oder) is a separate court.
    text = re.sub(r'\b(?:berlin charlottenburg|charlottenburg berlin|charlottenburg)\b',
                  'berlin charlottenburg', text)
    return re.sub(r'\bfrankfurt (?:a m|am main|a main|main)\b', 'frankfurt am main', text)


def registration_fields(row, flat, matches, conflicts):
    number = normalize('reg_no', row.get('reg_no'))
    court = court_text(normalize('court', row.get('court')))
    flat = re.sub(r'\b(?:hr|handelsregister) (?:abteilung|abt) ([ab]) (?=(?:nr |nummer )?\d)', r'hr\1 ', court_text(flat))
    entries = list(REGISTER.finditer(flat))
    registrations = set()
    for entry in entries:
        kind, digits, suffix = entry.groups()
        key = kind.replace(' ', '') + digits
        if suffix == 'd' and re.match(r' \d{5}\b', flat[entry.end():]):
            suffix = ''
        # Berlin publishes HRB numbers with B even when the snapshot omits it.
        if court == 'berlin charlottenburg' and kind.replace(' ', '') == 'hrb' and suffix == 'b' and key == number:
            suffix = ''
        registrations.add(key + (suffix or ''))
    if number and re.search(r'\d', number) and registrations - {number}:
        conflicts.append('other registration')
    if number in registrations:
        matches.append('registration')
    if not court:
        return

    def court_at(position):
        value = flat[position:].strip()+' '
        if court=='frankfurt am main' and re.match(r'frankfurt hr[ab] *\d',value):
            conflicts.append('ambiguous Frankfurt court')
        elif not value.startswith(court+' '):
            conflicts.append('different court')
        elif 'court' not in matches:
            matches.append('court')

    for declaration in COURT_LABEL.finditer(flat):
        court_at(declaration.end())
    # AG counts only next to a register entry and outside the legal name.
    name = norm(row['name'])
    for entry in entries:
        prior = flat[max(0, entry.start()-100):entry.start()].strip()
        match = re.search(r'\bag ((?:(?!ag\b)[a-zäöü]+)(?: (?!ag\b)[a-zäöü]+){0,3})$', prior)
        if match and not (name.endswith(' ag') and prior[:match.start()+2].endswith(name)):
            if match[1] == court:
                if 'court' not in matches:
                    matches.append('court')
            elif match[1]=='frankfurt' and court=='frankfurt am main':
                conflicts.append('ambiguous Frankfurt court')
            elif ' ' not in match[1] or match[1] == 'frankfurt oder':
                conflicts.append('different court')
        if flat[entry.end():].startswith(' ag '):
            court_at(entry.end()+4)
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
    if 'legal name' in matches and re.search(r'\b(?:liquidatoren|in liquidation|in abwicklung)\b',flat):
        matches.append('liquidation notice')
    basis = ''
    if 'legal name' in matches and not conflicts:
        if 'LEI' in matches:
            basis = 'legal name + LEI'
        elif 'registration' in matches and 'court' in matches:
            basis = 'legal name + registration + court'
        elif 'full address' in matches:
            basis = 'legal name + full address'
    category = ''
    if PARKED.search(flat):
        category = 'parked'
        basis = ''
    elif 'legal name' not in matches and not conflicts and re.search(
            r'\b[a-zäöü0-9]+ (?:gmbh|gbr|limited|ltd|llc|inc|sarl)\b', flat):
        category = 'unrelated'
    return dict(matches=matches, conflicts=list(dict.fromkeys(conflicts)), basis=basis, category=category)


def conflict_result(result, page):
    signals = set(page['matches'])
    reason = ', '.join(page['conflicts'])
    if (set(page['conflicts']) == {'ambiguous Frankfurt court'}
            and {'legal name','registration'} <= signals and not page['category']):
        if 'liquidation notice' in signals:
            reason += ', liquidation notice'
        return dict(result,verdict='review',category='ambiguous_court',proof=page['url'],
                    reason=reason,basis='legal name + registration')
    return dict(result,verdict='conflict',proof=page['url'],reason=reason)


class Verifier(Probe):
    def _raw(self, link, *args):
        try:
            return super()._raw(link, *args)
        except Unavailable as exc:
            # One reset recovery per check, with the original pacing and deadline.
            if (classify(exc) not in {'connection_reset','remote_disconnect'}
                    or time.monotonic() >= self.until
                    or any('retry' in event for event in self.trace)):
                raise
            self.trace[-1]['retry'] = classify(exc)
            return self._attempt(link, *args)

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
            visible = research.visible(home)
            result['context'] = page_context(row, visible)
            evidence.append(dict(assess(row, visible), url=redacted(home.base)))
            visited = {home.base}
            legal = linked(home, self.hosts, LEGAL, visited)
            if set(evidence[0]['conflicts']) - ADDRESS:
                return conflict_result(result,evidence[0])
            if evidence[0]['category'] == 'parked':
                return dict(result, category='parked', reason='Parked domain', proof=evidence[0]['url'])
            if not legal and not evidence[0]['basis']:
                bridge = linked(home, self.hosts, BRIDGE, visited)
                if bridge:
                    self.stage = 'contact'
                    contact = research.page(self, bridge)
                    middle = dict(assess(row, research.visible(contact)), url=redacted(contact.base))
                    evidence.append(middle)
                    if set(middle['conflicts']) - ADDRESS:
                        return conflict_result(result,middle)
                    if middle['category'] == 'parked':
                        return dict(result, category='parked', reason='Parked domain', proof=middle['url'])
                    visited.update((bridge, contact.base))
                    legal = linked(contact, self.hosts, LEGAL, visited)
            if legal:
                self.stage = 'imprint'
                page = research.page(self, legal)
                evidence.append(dict(assess(row, research.visible(page)), url=redacted(page.base)))
            hard = next((e for e in evidence if set(e['conflicts']) - ADDRESS), None)
            changed = next((e for e in evidence if e['conflicts']), None)
            last = evidence[-1]
            signals = set(last['matches'])
            if hard:
                result = conflict_result(result,hard)
            elif last['category']:
                result.update(category=last['category'], reason='Parked domain' if last['category']=='parked'
                              else 'Possible different operator', proof=last['url'])
            elif changed:
                result.update(verdict='conflict', proof=changed['url'], reason=', '.join(changed['conflicts']))
                if 'legal name' in signals and ('LEI' in signals or {'registration','court'} <= signals):
                    basis = 'legal name + LEI' if 'LEI' in signals else 'legal name + registration + court'
                    result.update(verdict='review', proof=last['url'], basis=basis,
                                  category='address_mismatch')
            elif last['basis'] and self.stage != 'contact':
                result.update(verdict='verified', basis=last['basis'], proof=last['url'], reason='')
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
