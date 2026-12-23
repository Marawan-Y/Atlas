"""WO-010. Bounded public search plan and conservative single-result attribution."""
import re
from collections import Counter
from urllib.parse import urlsplit

from identity42 import ADDRESS, assess
from network import clean
from resolution42 import digest
from sources43 import website
from v4 import redacted

CHANNELS = ('register', 'locality', 'directory')
OFFSET, SIZE, MAX_HITS = 10, 10, 5
NOTICE = re.compile(r'(?:^|[/._-])(?:impressum|imprint|anbieterkennzeichnung|legal[-_]?'
                    r'(?:notice|information|disclosure|details))(?=$|[/._-])', re.I)
DIRECTORIES = {'wer-zu-wem.de','gelbeseiten.de','dasoertliche.de','11880.com','cylex.de',
               'companyhouse.de','firmenwissen.de','branchenbuch.meinestadt.de','wlw.de',
               'dastelefonbuch.de','tischler-sachsen.de','perspektiven-finden.com',
               'schreiner-tischler.de','tischler-schreiner.org','firmendb.de','creditreform.de','marktplatz-mittelstand.de'}
FIELD = re.compile(r'\b(?:web|homepage|webseite|website|internet|internetadresse|webauftritt)'
                   r'\s*[:：]?\s*(?:\[)?((?:https://|www\.)[\w.-]+\.[a-z]{2,63})(?=$|[\s/\]])',re.I)


def make_plan(rows, entities):
    cohort = [k for k in rows if entities[k]['status']=='missing'][OFFSET:OFFSET+SIZE]
    if len(cohort) != SIZE:
        raise ValueError('Incomplete discovery cohort')
    jobs = []
    for lei in cohort:
        row = rows[lei]
        name = '"' + row['name'].replace('"',' ') + '"'
        number = row['reg_no'].strip()
        court = re.sub(r'^Amtsgericht\s+', '',row['court'].strip())
        if re.search(r'\d',number) and court:
            jobs.append(('register',lei,f'{name} "{number}" {court} Impressum'))
        local = name+' '+row['city']
        jobs.append(('locality',lei,local+' Impressum'))
        jobs.append(('directory',lei,local+' Branchenbuch Website Homepage'))
    records = [dict(id=digest(job),channel=job[0],query=job[2]) for job in jobs]
    return dict(version='4.3.2', jobs=records, max_hits=MAX_HITS), {digest(j):j[1] for j in jobs}


# Each connected-search result is a separate document. Never concatenate evidence.
HEADER = re.compile(r'^([^\n]*?) \((https?://[^\n]+)\)\n\ue200genui\ue202[^\n\ue201]*\ue201',re.M)
STANDALONE = re.compile(r'^\s*((?:https://|www\.)[\w.-]+\.[a-z]{2,63})/?\s*$',re.M|re.I)


def segments(blocks):
    for block in blocks:
        headers = list(HEADER.finditer(block))
        if block.strip() and (not headers or block[:headers[0].start()].strip()
                              or len(headers) != block.count('\ue200genui\ue202')):
            raise ValueError('Unrecognized result boundary')
        for i, header in enumerate(headers):
            end = headers[i+1].start() if i+1 < len(headers) else len(block)
            yield header[2], block[header.end():end]


def directory(host):
    return any(host == d or host.endswith('.'+d) for d in DIRECTORIES)


def document_kind(url):
    path = urlsplit(url).path.lower()
    if directory(website(url)):
        return 'directory'
    if NOTICE.search(path):
        return 'notice'
    if path.rstrip('/') == '/grounding':
        return 'identity page'
    return ''


def project(row, url, body):
    """Keep factual signals and redacted provenance only. No raw text in a replay."""
    proof = redacted(clean(url))
    host = website(proof)
    if not host:
        return [], 'invalid URL'
    kind = document_kind(proof)
    if not kind:
        return [], 'unsupported page'
    facts = assess(row,body)
    matches = set(facts['matches'])
    if 'legal name' not in matches:
        return [], 'no exact legal name'
    if kind == 'identity page' and not {'registration','court'} <= matches:
        return [], 'identity page without register and court'
    if kind == 'directory':
        # A publisher's own host, an email suffix or an unlabelled inline link
        # cannot establish the listed company's website.
        domains = {website(v) for v in FIELD.findall(body)+STANDALONE.findall(body)}
        domains = {d for d in domains if d and not directory(d)}
        if not domains:
            return [], 'no attributable external website'
    else:
        domains = {host}
    conflicts = set(facts['conflicts'])
    if facts['category']:
        conflicts.add(facts['category'])
    # An otherwise correct register identity may publish a changed address.
    if 'full address' not in matches and row.get('postcode'):
        codes = re.findall(r'\b\d{5}(?=\s+[A-ZÄÖÜ][a-zäöüß]{2,}\b)',body)
        if codes and row['postcode'] not in codes:
            conflicts.add('possible postcode change')
    return [dict(proof=proof,domain=d,matches=sorted(matches),conflicts=sorted(conflicts))
            for d in sorted(domains)], ''


def capture(plan, owners, rows, replies):
    jobs = {j['id']:j for j in plan['jobs']}
    done = {}
    for reply in replies:
        key, status, blocks = reply['id'], reply['status'], reply['blocks']
        if (key not in jobs or key in done or status not in ('received','empty','error')
                or type(reply['ms']) is not int or reply['ms'] < 0
                or not isinstance(blocks,list) or not all(isinstance(s,str) for s in blocks)
                or bool(blocks) != (status=='received')):
            raise ValueError('Invalid, duplicate or unplanned search response')
        skipped, links = Counter(), []
        try:
            hits = list(segments(blocks))[:MAX_HITS]
        except ValueError:
            hits, status = [], 'unparsed'
        if status=='received' and not hits:
            status = 'unparsed'
        for url,body in hits:
            items,reason = project(rows[owners[key]],url,body)
            if reason:
                skipped[reason] += 1
            links.extend(items)
        done[key] = dict(id=key,status=status,ms=reply['ms'],hits=len(hits),
                         skipped=skipped,links=links)
    if done.keys()!=jobs.keys():
        raise ValueError('Incomplete run. Resume missing jobs before comparison.')
    return dict(plan=digest(plan),results=[done[k] for k in jobs])


def reconcile(item, lei, channel, ambiguous):
    url, domain = item['proof'], item['domain']
    kind = document_kind(url)
    matches, conflicts = set(item['matches']), set(item['conflicts'])
    if (not domain or website(domain)!=domain or not kind or not website(url)
            or redacted(clean(url))!=url or 'legal name' not in matches
            or (kind=='identity page' and not {'registration','court'} <= matches)
            or (kind=='directory' and directory(domain))
            or (kind!='directory' and website(url)!=domain)):
        raise ValueError('Invalid projected observation')
    holds = set(conflicts)
    strong = {'registration','court'} <= matches or 'LEI' in matches
    if not strong and 'full address' not in matches:
        holds.add('insufficient single-result evidence')
    if kind=='directory' and not strong:
        holds.add('directory without register identity')
    if ambiguous and 'LEI' not in matches:
        holds.add('ambiguous registry name')
    if strong and conflicts.intersection(ADDRESS | {'possible postcode change'}):
        holds.add('possible address change')
    return dict(lei=lei,domain=domain,source=channel,kind=kind,proof=url,
                matches=sorted(matches),holds=sorted(holds))


def unpack(plan, owners, bundle, ambiguous):
    if (digest(plan)!=bundle['plan'] or [r['id'] for r in bundle['results']] !=
            [j['id'] for j in plan['jobs']]):
        raise ValueError('Wrong cohort or query list')
    data = {k:[] for k in CHANNELS}
    metrics = {k:Counter() for k in CHANNELS}
    for job,record in zip(plan['jobs'],bundle['results'],strict=True):
        channel,lei = job['channel'],owners[job['id']]
        stats = metrics[channel]
        if (record['status'] not in ('received','empty','error','unparsed')
                or type(record['ms']) is not int or record['ms'] < 0
                or type(record['hits']) is not int or not 0 <= record['hits'] <= MAX_HITS
                or (record['status']=='received') != bool(record['hits'])
                or (not record['hits'] and record['links'])):
            raise ValueError('Invalid result status')
        stats['queries'] += 1
        stats[record['status']] += 1
        stats['ms'] += record['ms']
        stats['hits'] += record['hits']
        for item in record['links']:
            data[channel].append(reconcile(item,lei,channel,lei in ambiguous))
    return data,metrics
