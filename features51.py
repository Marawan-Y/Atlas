"""Private company profiles and transparent text features. No learned labels."""
import re
import unicodedata
from collections import Counter
from html import unescape

from evidence50 import TEXT, age, board_key, feed_url, host, present, url
from taxonomy import COMPILED, SECTORS

LANGS = ('de', 'en', 'mixed', 'und')
WORDS = {
    'de': set('wir unsere unser unseren ihre ihr sie sich mit sind für von und der die das '
              'den dem im am aus auf zu zur zum als ein einer eine einen durch bei ist auch '
              'bieten entwickeln fertigen herstellen liefern seit unternehmen produkte lösungen'.split()),
    'en': set('we our your and the with from for that are this these is of by to at as a an '
              'develop manufacture deliver provide offer since company products solutions'.split())
}
NOISE = re.compile(
    r'(?:accept all(?: cookies)?|reject all(?: cookies)?|alle (?:cookies )?(?:akzeptieren|ablehnen)|'
    r'cookie[- ]?(?:settings|einstellungen|richtlinie|policy)|privacy policy|datenschutz(?:erklärung)?|'
    r'impressum|skip to content|zum inhalt|read more|learn more|mehr erfahren|kontakt|contact us|'
    r'home|startseite|men[uü]|navigation|about us|über uns|anmelden|sign in|all rights reserved)', re.I)
CONSENT = re.compile(r'\b(?:we use cookies|wir (?:verwenden|nutzen|setzen) cookies|'
                     r'diese (?:website|webseite) verwendet cookies|manage consent|'
                     r'this (?:site|website) uses cookies|cookie consent)\b', re.I)
EMAIL = re.compile(r'[\w.+-]+@[\w.-]+\.\w+')
TAG = re.compile(r'<(?:script|style)\b[^>]*>.*?(?:</(?:script|style)>|$)|<[^>]{1,500}>', re.I | re.S)
SIGNALS = {
    'company_type': {
        'manufacturer': r'\b(?:manufacturer|hersteller|produzent)\b',
        'distributor': r'\b(?:distributor|großhändler|fachhändler)\b',
        'service provider': r'\b(?:service provider|dienstleister)\b',
        'research institution': r'\b(?:research institut\w*|forschungsinstitut\w*)\b'},
    'engineering': {
        'robotics': r'\b(?:robotics|robotik|roboter\w*)\b',
        'automation': r'\b(?:automation|automatisierung\w*)\b',
        'embedded systems': r'\b(?:embedded systems?|eingebettete systeme|firmware)\b',
        'control systems': r'\b(?:control systems?|regelungstechnik|steuerungstechnik)\b',
        'computer vision': r'\b(?:computer vision|bildverarbeitung)\b',
        'machine learning': r'\b(?:machine learning|maschinelles lernen)\b'},
    'business_model': {'B2B': r'\bb2b\b', 'B2C': r'\bb2c\b'},
}
PATTERNS = [(dim, tag, re.compile(pattern, re.I))
            for dim, options in SIGNALS.items() for tag, pattern in options.items()]
KINDS = {
    'Identity':'identity', 'Overview':'overview', 'About':'about', 'Product':'products',
    'Technology':'technologies', 'Business model':'business_model', 'Employees':'employee_mentions',
    'Operations':'operating_scope', 'Project':'projects', 'Team':'teams', 'News':'news',
    'Working language':'working_language', 'Role':'role_history', 'Hiring signal':'hiring_signals',
    'Career link':'career_navigation', 'Feed':'feeds', 'Parent':'parent_mentions',
    'Parent HQ':'parent_hq', 'Ownership conflict':'ownership_review',
}
REVIEW = dict(primary_industry=None, secondary_industries=[], company_type=[], business_model=[],
              technologies=[], engineering=[], products=[], role_families=[], employee_size=None,
              operating_scope=[], working_language=[])
TAXONOMY = dict(version='5.1', sectors=list(SECTORS), mention_vocabulary={k:list(v) for k,v in SIGNALS.items()},
                review_fields={k:'many' if isinstance(v,list) else 'one' for k,v in REVIEW.items()},
                source_fields=KINDS, languages=list(LANGS),
                missing='Blank or null means unresolved. Empty lists do not establish absence.',
                meaning='Descriptions and signals require review. No current jobs or workplace inferred.')


def language(text):
    """Conservative sentence-level routing. No inference about working language."""
    tokens = set(re.findall(r'[^\W\d_]+', text.lower()))
    de, en = (len(tokens & WORDS[k]) for k in ('de','en'))
    if min(de, en) >= 2:
        return 'mixed'
    if max(de, en) < 2 or abs(de-en) < 2:
        return 'und'
    return 'de' if de > en else 'en'


def clean_parts(raw):
    text = TAG.sub(' ', unicodedata.normalize('NFKC', unescape(raw)))
    text = EMAIL.sub(' ', re.sub(r'https?://\S+', ' ', text, flags=re.I))
    text = ''.join(' ' if unicodedata.category(c).startswith('C') and c != '\n' else c for c in text)
    for part in re.split(r'[\n|•]+|(?<=[.!?])\s+', text):
        part = ' '.join(part.split()).strip(' ·–—-')
        if not part or CONSENT.search(part) or NOISE.fullmatch(part.rstrip('.!')):
            continue
        if len(re.findall(r'[^\W\d_]+', part)) >= 3:
            yield part


def text_key(text):
    # Keep C++ / C# and German spelling distinctions.
    return ' '.join(re.findall(r'[\w+#]+', text.lower()))


def build(case, company, facts, sources, now):
    fields = {v:[] for v in KINDS.values()}
    fields.update(industry_sources=[], site_record=[], board_record=[], sector_review=[])
    # Preserve the frozen decision separately from the evidence that supports it.
    refs, blocks, mentions = {}, {}, {}
    removed = Counter()

    def record(dim, value, link, date, basis, confidence, origin):
        rid = str(len(refs)+1)
        refs[rid] = dict(source=link, date=date, basis=basis, confidence=confidence, origin=origin)
        fields[dim].append(dict(value=value, ref=rid))
        return rid

    def mention(dim, tag, ids):
        mentions.setdefault((dim,tag), set()).update(ids)

    record('site_record', case['site'], case['site'], case['checked'], case['site_basis'],
           'supported for review', 'V5.0 website')
    if case['board']:
        record('board_record', case['board'], case['board'], case['checked'],
               case['board_basis'] or 'unknown', case['board_status'], 'V5.0 career source')
    if case['conflict']:
        record('sector_review', 'disagreement', 'V5.0 cases.jsonl / '+case['lei'], case['checked'],
               'aligned sector conflict', 'review', 'V5.0')
    for f in facts:
        kind = f['kind']
        link = url(f['url'])
        if kind not in KINDS:
            removed['outside_scope'] += 1
            continue
        if (f['last_seen'] != case['checked'] or not link or not present(f['value'])
                or not present(f['confidence']) or not present(f['basis'])):
            removed['missing_or_unaligned'] += 1
            continue
        if kind in ('Role','Feed') and not case['board_review']:
            removed['board_held'] += 1
            continue
        if kind == 'Role' and host(link) != host(case['board']):
            removed['unbound_role'] += 1
            continue
        if kind == 'Feed':
            if link != case['board'] or url(f['value']) != feed_url(board_key(link)):
                removed['unbound_feed'] += 1
                continue
        elif host(link) != case['domain']:
            # A role URL on a shared ATS host does not identify a tenant.
            removed['off_host'] += 1
            continue
        value = EMAIL.sub('[redacted]', f['value'])
        rid = record(KINDS[kind], value, link, f['last_seen'], f['basis'], f['confidence'], kind)
        if (kind not in TEXT or f['basis'] != 'excerpt' or f['confidence'] != 'observed'
                or len(' '.join(f['value'].split())) < 20):
            continue
        parts = list(clean_parts(f["value"]))
        if not parts:
            removed['empty_excerpt'] += 1
        for part in parts:
            key = text_key(part)
            if key in blocks:
                removed['duplicate_segments'] += 1
            block = blocks.setdefault(key, dict(text=part, language=language(part), refs=[]))
            if rid not in block['refs']:
                block['refs'].append(rid)

    for s in sources:
        if not present(s['industry']):
            continue
        if (not present(s['source']) or not present(s['basis']) or
                age(s['recorded'], now) not in ('0-30d','31-90d','over 90d')):
            removed['incomplete_industry_source'] += 1
            continue
        record('industry_sources', EMAIL.sub('[redacted]', s['industry']), url(s['source_url']) or s['source'],
               s['recorded'], s['basis'], 'source claim', s['source'])

    for b in blocks.values():
        for label, pattern in COMPILED:
            if pattern.search(b['text']):
                mention('industry', label, b['refs'])
        for dim, label, pattern in PATTERNS:
            if pattern.search(b['text']):
                mention(dim, label, b['refs'])
    if not fields['identity']:
        raise ValueError('Missing identity trace')
    return dict(lei=case['lei'], name=company['name'], uuid=company['uuid'],
                registry=dict(source=company['registry_url'], date=company['updated'],
                              confidence='registry record', form=company['form'], city=company['city']),
                website=case['site'], checked=case['checked'], board_review=case['board_review'],
                sector_conflict=case['conflict'], references=refs, evidence=fields,
                segments=list(blocks.values()), exclusions=dict(removed),
                suggestions=[dict(dimension=d, value=v, refs=sorted(indices, key=int),
                                  confidence='keyword mention') for (d,v), indices in sorted(mentions.items())])
