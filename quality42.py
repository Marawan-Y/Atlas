"""WO-005. Priorities for observed domains only. No weights establish identity."""
from registry import norm


def priority(row, domain, shared=False):
    label = norm(domain.split('.')[0]).replace(' ', '')
    tokens = set(norm(row['name']).split()) - {'gmbh', 'gesellschaft', 'haftung', 'limited'}
    industry = set(norm(row.get('industry')).split()) - {'unknown', 'other', 'unspecified'}
    city = norm(row.get('city')).replace(' ', '')
    signals = {}
    if domain.endswith('.de'):
        signals['domestic suffix'] = 2
    if len(label) <= 3:
        signals['short acronym'] = -3
    if any(c.isdigit() for c in label):
        signals['numeric initials'] = -2
    if shared:
        signals['shared domain'] = -5
    if any(len(t) >= 4 and t in label for t in tokens):
        signals['name token'] = 5
    if len(city) >= 4 and city in label:
        signals['city'] = 3
    if any(len(t) >= 4 and t in label for t in industry):
        signals['industry'] = 3
    return dict(points=sum(signals.values()), signals=signals)


def recovery(category):
    if category in {'timeout','gateway_timeout','request_timeout','remote_disconnect',
                    'connection_reset','bad_gateway','service_unavailable','http_5xx'}:
        return 'transient'
    if category == 'robots_external_redirect':
        return 'independent redirect'
    if category.startswith('tls_') or category in {'dns','refused','invalid_url'}:
        return 'host configuration'
    return 'inspect' if category else ''


def page_context(row, text):
    """Review ordering only. Store signal labels, never page text."""
    words = set(norm(text).split())
    signals = {}
    for field, weight in [('name',5),('city',3),('industry',3)]:
        tokens = set(norm(row.get(field)).split()) - {
            'unknown','other','gmbh','gesellschaft','haftung','limited','holding','services'}
        if any(len(t)>=4 and t in words for t in tokens):
            signals['page '+field] = weight
    if row.get('postcode') and row['postcode'] in words:
        signals['page postcode'] = 2
    return signals
