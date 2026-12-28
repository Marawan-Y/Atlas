"""Conservative, inspectable development decisions. No prediction is a verified fact."""
from collections import Counter, defaultdict
import re

from features51 import text_key
from taxonomy import SECTORS
from taxonomy53 import FORMS, ROLES, RULES, TAGS, OUTSIDE, pattern


MENU = pattern(r'menu|menü|navigation|kontakt|login|search|suche|back|close|startseite|home|'
               r'downloads|impressum|language|selectyourcountry|javascript|arrow[- ]\w+|weiterlesen|skip to content')
LEGAL = pattern(r'privacy policy|cookie\w*|consent|datenschutz\w*|einwilligung|all rights reserved')
INVESTOR = pattern(r'investor relations|hauptversammlung|quarterly reports?|shareholder letters?|'
                   r'financial calendar|financial reports?|aktienrückkauf|finanzberichte|voting rights?')
HEADLINE = pattern(r'invests in|acquires|investment agreement|investiert in|übernimmt|press release|pressemitteilung')
CONTEXT = pattern(r'for (?:our )?(?:clients|customers|banks|hospitals|schools)|für (?:unsere )?(?:kunden|banken|kliniken)|'
                  r'our (?:clients|customers|portfolio companies)|unsere (?:kunden|beteiligungen)|customer stories|case studies|'
                  r'we represent|wir vertreten|our members|unsere mitglieder|including our partners')
NEGATION = pattern(r'not|never|no longer|nicht|kein\w*|weder')
ACTION = pattern(r'wir (?:sind|beraten|entwickeln|bauen|betreiben|liefern|fördern|bieten|fertigen|vertreten|erforschen)|'
                 r'we (?:are|advise|develop|build|operate|offer|manufacture|supply|represent|award|invest|provide|design)')
OTHER = pattern(OUTSIDE)
ACTIVITY_REP = 'Professional representation'
ADMIN = 'Public administration'
FINANCE = 'Finance & insurance'
PHILANTHROPY = 'Philanthropy & grants'


def organization(p):
    name = p['name'].strip()
    registry = p.get('registry',{})
    form = registry.get('form') or ''
    def matches(value):
        return [label for label,pat in FORMS.items() if re.search(pat,value,re.I)]
    explicit, inferred = matches(form), matches(name)
    # A company suffix has priority over "Stiftung" appearing in a brand.
    if 'Company' in inferred and 'Association' not in inferred:
        inferred = ['Company']
    choices = explicit or inferred
    kind = choices[0] if len(choices)==1 else None
    roles = [label for label,pat in ROLES.items() if re.search(pat,name,re.I)]
    if kind=='Foundation':
        roles = [v for v in roles if v not in ('Educational institution','Healthcare institution')]
    return dict(type=kind, roles=roles, registered_form=form or None,
                basis='registry form' if explicit else 'name pattern' if kind else 'unresolved',
                confidence='recorded form mapping' if explicit and kind else 'indicative' if kind else 'unknown',
                review=bool(explicit and inferred and not set(explicit)&set(inferred) or len(choices)>1))


def snippets(p):
    for index,segment in enumerate(p['segments']):
        # A long V5.1 segment can mix a headline, a menu and an activity statement.
        for clause in re.split(r'(?<=[.!?;])\s+|[\n|•]+',segment['text']):
            if clause.strip():
                yield index,segment['refs'],clause.strip()


def assess(text):
    words = len(text.split())
    menu = len(MENU.findall(text))
    issues = []
    if words<3:
        issues.append('short')
    if menu>=3 or menu and menu*5>=words:
        issues.append('navigation')
    if LEGAL.search(text):
        issues.append('boilerplate')
    if INVESTOR.search(text):
        issues.append('investor relations')
    if HEADLINE.search(text) and not re.search(r'\bwe invest in\b',text,re.I):
        issues.append('corporate news')
    if NEGATION.search(text):
        issues.append('negated or qualified')
    return issues


def extract(p):
    evidence, exclusions, seen = [], Counter(), set()
    supports = defaultdict(dict)
    tags = defaultdict(dict)
    products, outside = [], []
    refs = p['references']
    for index,ids,text in snippets(p):
        key = text_key(text)
        if key in seen:
            exclusions['duplicate'] += 1
            continue
        seen.add(key)
        issues = assess(text)
        exclusions.update(issues)
        # Recover bounded content from long flattened menus only when distinct
        # activity terms survive. Do not recover news, legal or investor text.
        rescued = issues==['navigation'] and len(text.split())>=25
        if issues and not rescued:
            continue
        if rescued:
            text = ' '.join(MENU.sub(' ',text).split())
        # Avoid crediting member activities or customer markets to their provider.
        context = CONTEXT.search(text)
        subject = text[:context.start()] if context else text
        if context:
            exclusions['third party context'] += 1
        origins = sorted({refs[r]['origin'] for r in ids})
        if not origins:
            exclusions['missing provenance'] += 1
            continue
        source = len(evidence)
        evidence.append(dict(segment=index,refs=ids,origins=origins,excerpt=text,menu_fragment=rescued))
        if OTHER.search(subject):
            outside.append(source)
        if 'Product' in origins and subject.strip() and not rescued:
            products.append(source)
        for dim,terms in TAGS.items():
            for value,regex in terms.items():
                if not rescued and regex.search(subject):
                    tags[dim].setdefault(value,source)
        for label,(strong,weak) in RULES.items():
            # Only representation cues can use the full member statement.
            value = text if label==ACTIVITY_REP else subject
            for regex,base in ((strong,4),(weak,2)):
                for match in regex.finditer(value):
                    token = match.group().casefold()
                    bonus = int('Product' in origins or bool(ACTION.search(value)))
                    points = base + bonus if not rescued else base-1+bonus
                    old = supports[label].get(token)
                    if old is None or old['points']<points:
                        supports[label][token] = dict(term=match.group(),points=points,evidence=source,
                                                      anchor=base==4)
    scored = {}
    for sector,hits in supports.items():
        terms = sorted(hits.values(),key=lambda x:(-x['points'],x['term']))
        # Repeated navigation or a long list cannot supply unlimited support.
        scored[sector] = dict(score=sum(t['points'] for t in terms[:3]),terms=terms[:3],
                              anchor=any(t['anchor'] for t in terms))
    return dict(evidence=evidence,excluded=dict(exclusions),signals=scored,outside=outside,
                products=products, business_model=tags['business_model'],
                technical_capabilities=tags['technical_capabilities'])


def decide(org, quality, baseline, semantic):
    signals = quality['signals']
    rep = 'Professional association' in org['roles']
    public = org['type']=='Public body'
    def supported(label):
        item = signals[label]
        if label==ADMIN and not public and not item['anchor']:
            return False
        if label==ACTIVITY_REP and not (rep or org['type']=='Association' or item['anchor']):
            return False
        if org['type']=='Association' and label==ACTIVITY_REP and (rep or item['anchor']):
            return True
        if public and label==ADMIN:
            return True
        if label==PHILANTHROPY and not (item['anchor'] or org['type']=='Foundation'):
            return False
        if label==FINANCE and not item['anchor'] and not any(
                x['term'].lower() in ('banking','versicherte','finanzlösungen') for x in item['terms']):
            return False
        return item['score']>=4 and (item['anchor'] or len(item['terms'])>=2)
    ranking = sorted([s for s in signals if supported(s)], key=lambda s:(-signals[s]['score'],s))
    def decision(status,reason,primary=None):
        comparable = primary in SECTORS and semantic in RULES
        agreement = primary and primary==semantic
        return dict(status=status,primary=primary,activity_candidates=ranking,reason=reason,
                    confidence=('corroborated' if agreement and baseline==primary else 'indicative')
                    if primary else 'unresolved',
                    semantic_relation=('agrees' if agreement else 'differs') if comparable else 'unavailable')
    if org['review']:
        return decision('ambiguous','registry and name cues require review')
    if quality['outside']:
        if ranking:
            return decision('ambiguous','both mapped and unmapped activities')
        return decision('outside_taxonomy','explicit activity outside current vocabulary')
    if rep or (org['type']=='Association' and ACTIVITY_REP in ranking):
        if ACTIVITY_REP in ranking:
            return decision('classified','member representation supported by the excerpt',ACTIVITY_REP)
        return decision('insufficient_evidence','member industry does not establish association activity')
    if public and ADMIN in ranking:
        return decision('classified','public services supported by registry or name and excerpt',ADMIN)
    if not ranking:
        return decision('insufficient_evidence','no eligible activity evidence')
    best = ranking[0]
    if len(ranking)>1:
        runner = ranking[1]
        if signals[best]['score']-signals[runner]['score']<3 or signals[runner]['anchor']:
            return decision('ambiguous','multiple plausible activities')
    if org['type']=='Foundation' and best in ('Health & life sciences','Research & education','Finance & insurance'):
        return decision('ambiguous','distinguish funding from direct operations')
    if best in SECTORS and not signals[best]['anchor'] and semantic in RULES and semantic!=best:
        return decision('ambiguous','context terms conflict with E5')
    return decision('classified','direct phrase' if signals[best]['anchor'] else 'multiple contextual terms',best)


def profile(p, baseline, trace):
    org = organization(p)
    q = extract(p)
    variants, votes = {}, {}
    for name,floor in [('rules',None),('e5_005',.005),('e5_010',.010)]:
        vote = trace['top'] if floor and trace['margin']>=floor else None
        votes[name] = vote
        variants[name] = decide(org,q,baseline,vote)
    # Freeze all variants. Changed decisions require review, never select a margin by pilot fit.
    result = dict(variants['rules'])
    if len({v['primary'] for v in variants.values()})>1:
        result.update(status='ambiguous',primary=None,reason='sensitive to semantic threshold',confidence='unresolved')
    elif result['primary']:
        result['confidence'] = variants['e5_010']['confidence']
    result['semantic_relation'] = variants['e5_010']['semantic_relation'] if result['primary'] else 'unavailable'
    return dict(key=p['key'],lei=p['lei'],name=p['name'],registry=p.get('registry',{}),
                organization=org,industry=result,quality=dict(kept=len(q['evidence']),excluded=q['excluded']),
                business_model_mentions=q['business_model'],product_service_excerpts=q['products'],
                technical_mentions=q['technical_capabilities'],activity_evidence=q['signals'],
                unmapped_evidence=q['outside'],evidence=q['evidence'],
                references={str(r):p['references'][r] for e in q['evidence'] for r in e['refs']},
                comparisons=dict(m02=baseline,e5=votes,top=trace['top'],margin=trace['margin'],
                                 variants={k:v['primary'] for k,v in variants.items()}),
                hiring_status=None,production_eligible=False)
