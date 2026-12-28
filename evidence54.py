"""WO-017. Attribute technical terms locally, with no industry-based routing."""
from collections import Counter
import re
from html import unescape

from evidence50 import board_key, host, url
from features51 import EMAIL, TAG, KINDS
from technical54 import SCOPED, concepts, normalize


def words(pattern):
    return re.compile(r'(?<!\w)(?:' + pattern + r')(?!\w)', re.I)


EXCERPTS = ('Overview', 'About', 'Product', 'Team', 'Project', 'News')
SPLIT = re.compile(r'[\n|•;]+|(?<=[.!?])\s+|\s+(?:but|however|aber|sondern|whereas)\s+|'
                   r'\s+(?:and|und)\s+(?=(?:we|our|wir|unser\w*)\b)', re.I)
NEGATIVE = words(r"no|not|never|cannot|without|neither|\w+n['’]t|nicht|kein\w*|weder|ohne")
UNCERTAIN = words(r'plans? to|hope to|intend to|would|could|will|may use|might|considering|used to|'
                  r'previously|formerly|we used|wir planen|möchten|könnten|ehemalig\w*|früher|zukünftig|werden wir|'
                  r'wir werden|wollen|consider|trial|pilot project|if we|would like|we aim|we want')
OTHER = words(r'(?:our |die |unsere\w* )?(?:customers?|clients?|members?|partners?|subsidiar\w*|suppliers?|'
              r'portfolio companies|parent company|kunden?\w*|mitglied\w*|partner\w*|tochter\w*|lieferant\w*|'
              r'beteiligungen|muttergesellschaft)|case stud\w*|customer stor\w*|wir vertreten|we represent|'
              r'we invest|wir investieren|we fund|wir fördern|sponsor\w*|distributor|reseller|'
              r'for a client|on behalf of|im auftrag|third[- ]party|extern\w* dienstleister|they|their')
NONTECH = words(r'cookies?|consent|datenschutz\w*|privacy policy|enable javascript|javascript (?:is )?(?:enabled|disabled)|'
                r'browser|javascript aktivieren|javascript erforderlich|investor relations|shareholder|hauptversammlung')
NAV = words(r'home|impressum|menü|menu|navigation|kontakt|login|search|suche|skip to content|startseite|downloads')
CAREER = words(r'we (?:are hiring|seek|are looking)|wir suchen|bewerb\w*|apply now|vacanc\w*|job opportunities|'
               r'stellenangebot\w*|job openings?|training|weiterbildung\w*|seminar\w*|schulung\w*|kurs\w*')
MOBILE = words(r'robot\w*|mobile|fahrzeug\w*|intralogisti\w*|fleet|flotte\w*|warehouse|navigation systems?|'
               r'fahrerlos\w*|automated guided|autonom\w*|transport\w*|engineer\w*|entwickler\w*')
TECH_CONTEXT = words(r'robot\w*|softwar\w*|engineer\w*|entwick\w*|automation|produ[ck]tion|manufactur\w*|'
                     r'industrial|industrie\w*|fertigung\w*|steuerung\w*|program\w*|techn\w*|design\w*|'
                     r'control\w*|sensors?|aws|azure|operate|verwenden|wir nutzen|we use|system\w*|cloud|'
                     r'daten\w*|data|model\w*|learning|algorithm\w*|ai|ki|python|developer\w*|team|consultant')
TEAM = words(r'our (?:\w+[- ]){0,3}(?:team|department|lab|engineers|developers|specialists) '
             r'(?:of|speciali[sz]es in|develops?|designs?|builds?|creates?|researches?|works? with|uses?)|'
             r'unser\w* (?:\w+[- ]){0,3}(?:team|abteilung|labor|ingenieur\w*|entwickler\w*|experten) '
             r'(?:für|von|entwickel\w*|entwickl\w*|baut|bauen|erforsch\w*|nutz\w*|programmier\w*)')
STAFF = re.compile(r'\b(?:our|in-house|unser\w*) (?:\w+[- ]+){0,3}$', re.I)
STAFF_END = re.compile(r'^[- ]+(?:\w+[- ]+){0,2}(?:team|department|engineers|developers|lab|abteilung|'
                       r'ingenieur\w*|entwickler\w*|labor|experten)\b', re.I)
ACTIONS = {
    'internal': words(r'we (?:also )?(?:develop|design|build|program|research|engineer|create)|'
                      r'wir (?:entwickeln|bauen|entwerfen|programmieren|erforschen|konstruieren)'),
    'operational': words(r'we (?:also )?(?:use|operate|run|deploy|utilize|rely on|work with)|'
                         r'our (?:\w+[- ]){0,3}(?:team|factory|production line|plant|warehouse) (?:uses|operates)|'
                         r'wir (?:nutzen|verwenden|betreiben|arbeiten mit|setzen(?: auf)?)|'
                         r'unser\w* (?:\w+[- ]){0,3}(?:team|werk|lager|produktion) (?:nutzt|verwendet|betreibt)'),
    'product': words(r'we (?:offer|supply|sell|provide|manufacture|deliver|distribute)|'
                     r'wir (?:bieten|liefern|verkaufen|vertreiben|fertigen|produzieren)|'
                     r'our (?:products?|services?|solutions?) (?:include|use|feature)|'
                     r'unser\w* (?:produkte|lösungen|leistungen) (?:umfassen|bieten)'),
}
PRODUCT = re.compile(r'^[- ]+(?:\w+[- ]+)?(?:services?|products?|solutions?|plattform\w*|platform|'
                     r'dienstleistungen|lösungen|produkte)\b', re.I)
BOUNDARY = words(r'for|für|with a focus on|which|who|deren|dessen|using their|who use|via our|about|über|'
                 r'support for|seminars?|consulting on|advice on|training in|beratung zu|schulung in|'
                 r'to (?:build|operate|create|design|develop)|using|mit hilfe von|'
                 r'(?:and|und) (?:use|build|sell|offer|design|operate|nutzen|bieten|entwickeln|verkaufen)')


def clauses(raw):
    plain = TAG.sub(' ', unescape(raw))
    plain = EMAIL.sub(' ', re.sub(r'https?://\S+', ' ', plain, flags=re.I))
    for part in SPLIT.split(plain):
        value = normalize(part)
        if value:
            yield value


def relation(text, start, end, origin):
    """Classify a single span. Held spans never supply a technical domain."""
    token = text[start:end]
    before, after = text[:start], text[end:]
    if NONTECH.search(text):
        return None, 'boilerplate'
    if token.lower() == 'automation' and re.search(r'(?:marketing|sales|office|email|workflow)[- ]$', before, re.I):
        return None, 'non-industrial automation'
    if NEGATIVE.search(text) or re.search(r'(?:non|nicht)[- ]$', before, re.I):
        return None, 'negation'
    if OTHER.search(before) or re.match(r'^[- ]+(?:partner\w*|customers?|kunden\w*|members?)\b', after, re.I):
        return None, 'third party'
    if token.rstrip('s') in ('AGV', 'AMR') and not MOBILE.search(text):
        return None, 'ambiguous acronym'
    if token.rstrip('s') in ('ML', 'ROS', 'SPS', 'MES', 'CAD', 'PLC', 'GCP', 'ELT') and not TECH_CONTEXT.search(text):
        return None, 'ambiguous acronym'
    if token == 'ML' and re.search(r'\d\s*$', before):
        return None, 'quantity'
    if token == 'SAP' and re.match(r'\s+(?:SE|AG|GmbH)\b', after):
        return None, 'organization name'
    if origin == 'Role':
        return 'historical_role', 'dated board title'
    if token.casefold() == 'javascript' and origin == 'Technology':
        return None, 'unscoped browser token'
    if origin == 'Technology':
        return 'mention', 'isolated technology tag'
    if origin in ('News', 'Project', 'Pilot'):
        return 'mention', 'context only'
    if UNCERTAIN.search(text) or CAREER.search(text) or len(NAV.findall(text)) >= 2 or '?' in text:
        return 'mention', 'qualified or mixed context'
    # Subject and action must be local to this term. Do not copy one action
    # to every technology on a long page or across a customer clause.
    left = before[-95:]
    cues = [(m.end(), level, m.group()) for level, pattern in ACTIONS.items()
            for m in pattern.finditer(left)]
    cues.extend((m.end(), 'internal', m.group()) for m in TEAM.finditer(left))
    owner = STAFF.search(left)
    if owner and all(pos <= owner.start() for pos, _, _ in cues):
        if STAFF_END.match(after):
            return 'internal', 'named in-house team'
        if PRODUCT.match(after):
            return 'product', 'named offering'
    if cues:
        pos, level, cue = max(cues, key=lambda a: a[0])
        between = left[pos:]
        if not (BOUNDARY.search(between) or OTHER.search(between) or NAV.search(between)
                or re.search(r'[,():]|\b(?:they|their|and we|und wir)\b', between, re.I)
                or len(between.split()) > 7):
            return level, cue
    return 'mention', 'no local attribution'


def field_rows(p, origin):
    """Only frozen, date-aligned site facts or qualified historical role titles."""
    for fact in p['evidence'].get(KINDS[origin], []):
        ref = p['references'][fact['ref']]
        source = url(ref['source'])
        valid = (source and ref['origin'] == origin and ref['date'] == p['checked']
                 and bool(ref['date']) and bool(fact['value'].strip()))
        if origin == 'Role':
            boards = p['evidence']['board_record']
            valid = valid and p['board_review'] is True and len(boards) == 1
            if valid:
                board = url(boards[0]['value'])
                proof = p['references'][boards[0]['ref']]
                valid = (board and proof['origin'] == 'V5.0 career source' and
                         proof['confidence'] == 'supported for review' and proof['date'] == p['checked']
                         and url(proof['source']) == board and host(source) == host(board)
                         and host(source) == host(p['website']) and
                         (board_key(board)[0] == 'html' or board_key(source) == board_key(board))
                         and (ref['basis'], ref['confidence']) in
                         {('ATS listing', 'observed'), ('career link', 'signal')})
        else:
            expected = ('mention', 'signal') if origin == 'Technology' else ('excerpt', 'observed')
            valid = (valid and host(source) == host(p['website']) and
                     (ref['basis'], ref['confidence']) == expected)
        yield fact, ref, bool(valid)


def extract(p):
    rows, suppressed, covered = [], Counter(), set()
    for origin in (*EXCERPTS, 'Role', 'Technology'):
        for fact, ref, ok in field_rows(p, origin):
            if not ok:
                suppressed['invalid source'] += 1
                continue
            for text in clauses(fact['value']):
                for start, end, domain, term in concepts(text):
                    identity = (ref['source'], domain, term)
                    if origin == 'Technology' and identity in covered:
                        suppressed['redundant tag'] += 1
                        continue
                    # A tag from the same page must not resurrect a rejected claim.
                    covered.add(identity)
                    level, why = relation(text, start, end, origin)
                    if not level:
                        suppressed[why] += 1
                        continue
                    if origin == 'Role' and ref['basis'] == 'career link':
                        level, why = 'role_link', 'career link text only'
                    rows.append(dict(domain=domain, term=term, level=level, reason=why, excerpt=text,
                                     matched=text[start:end], ref=fact['ref']))
    return assemble(rows, suppressed)


def assemble(rows, suppressed):
    events = {}
    for hit in rows:
        key = (hit['domain'], hit['term'], hit['level'], hit['excerpt'].casefold(), hit['reason'])
        event = events.setdefault(key, dict(**{k: v for k, v in hit.items() if k != 'ref'}, refs=[]))
        if hit['ref'] not in event['refs']:
            event['refs'].append(hit['ref'])
    items = list(events.values())
    by_level = {}
    for i, hit in enumerate(items):
        by_level.setdefault(hit['level'], {}).setdefault(hit['domain'], []).append(i)
    return dict(evidence=items, suppressed=dict(suppressed), by_level=by_level,
                capabilities=sorted({d for level in SCOPED for d in by_level.get(level, {})}),
                historical_domains=sorted(by_level.get('historical_role', {})))
