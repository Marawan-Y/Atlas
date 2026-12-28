"""Offline V4.1 ranking. Example --evidence CSV header:
url,name,reg_no,court,street,postcode,city,brand,parent,careers_url
Only url (HTTPS imprint) and name are required. Optional --graph
takes a Common Crawl domain-vertices.txt.gz. No domains are generated.
"""
import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from network import clean
from registry import norm
from v4 import DIGEST, arguments, frozen, read_csv

SUFFIX = re.compile(r' (?:g?gmbh|ug(?: haftungsbeschränkt)?|ag|kg|se|ohg|e v|e k|eg|'
                    r'kgaa|gbr|gesellschaft mit beschränkter haftung)(?: (?:und )?co (?:kg|ohg|kgaa))?$')
VERTEX = re.compile(rb'(de|com|net|org|eu|io|ai|at|ch|info|tech)\.([a-z0-9][a-z0-9-]{1,61}[a-z0-9])')


def compact(s):
    return norm(s).replace(' ', '').replace('ä','ae').replace('ö','oe').replace('ü','ue')


def aliases(row):
    stem = SUFFIX.sub('', norm(row['name']))
    for label, value, minimum, weight in [
            ('stem', stem, 5, 30), ('brand', row.get('brand'), 4, 22),
            ('acronym', ''.join(word[0] for word in stem.split() if word != 'und'), 3, 10)]:
        key = compact(value)
        if len(key) >= minimum and not key.isdigit():
            yield key, (label, weight)


def vertices(path, rows):
    index = defaultdict(dict)
    for row in rows:
        for key, info in aliases(row):
            index[key.encode()].setdefault(row['lei'], info)
    with gzip.open(path, 'rb') as stream:
        for line in stream:
            fields = line.split()
            if len(fields) < 2:
                continue
            hits = index.get(fields[1].partition(b'.')[2].replace(b'-',b''))
            if not hits or not fields[0].isdigit():
                continue
            match = VERTEX.fullmatch(fields[1])
            if not match:
                continue
            domain = match[2].decode() + '.' + match[1].decode()
            for lei, (kind, weight) in hits.items():
                yield lei, domain, dict(source=path.name, node=fields[0].decode(),
                                        basis=kind, ambiguous=len(hits)>1,
                                        score=weight if len(hits)==1 else 0)


def supplement(rows, root):
    """Court is absent from the V3 projection. Read the original checked snapshot."""
    wanted = {r['lei']:r for r in rows}
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf8'))
    for part, info in manifest.items():
        path = root/'input'/part
        if hashlib.sha256(path.read_bytes()).hexdigest() != info['sha256']:
            raise ValueError('Snapshot mismatch: '+part)
        with gzip.open(path, 'rt', encoding='utf-8-sig', newline='') as stream:
            for data in csv.DictReader(stream):
                row = wanted.pop(data['lei'], None)
                if row is not None:
                    if row['name'] != data['legal_name']:
                        raise ValueError('Snapshot name mismatch')
                    row.update(industry=data.get('industry_text',''), court=data['register_court'], street=data['reg_street'],
                               reg_no=data['register_type']+' '+data['register_number'],
                               parent=data['direct_parent_name'] or data['ultimate_parent_name'])
    if wanted:
        raise ValueError('Missing snapshot entities')


def normalize(field, value):
    if field == 'court':
        return re.sub('^(amtsgericht|ag) ', '', norm(value))
    if field in ('reg_no','street'):
        return compact(value)
    return norm(value)


def imprint(rows, evidence):
    """Reverse index permitted local imprint observations, including conflicting evidence."""
    index = defaultdict(set)
    by_id = {r['lei']:r for r in rows}
    for r in rows:
        for field in ('name','reg_no','brand','parent'):
            key = normalize(field, r.get(field))
            if key and (field != 'reg_no' or re.search('[0-9]', key)):
                index[field, key].add(r['lei'])
    for item in evidence:
        url = clean(item['url'])
        if not url or not norm(item['name']):
            raise ValueError('Expected HTTPS imprint URL and legal name')
        domain = urlsplit(url).hostname.removeprefix('www.')
        targets = set()
        for field, value in [('name',item['name']), ('parent',item['name']),
                             ('reg_no',item.get('reg_no')), ('brand',item.get('brand'))]:
            targets.update(index.get((field, normalize(field,value)), ()))
        for lei in sorted(targets):
            r = by_id[lei]
            matched, conflicts = [], []
            for field in ('name','reg_no','court','street','postcode','city','parent','brand'):
                a, b = normalize(field,r.get(field)), normalize(field,item.get(field))
                if a and b:
                    (matched if a == b else conflicts).append(field)
            parent_only = bool(norm(r.get('parent')) == norm(item['name']) and 'name' not in matched)
            register = {'reg_no','court'}.issubset(matched)
            address = {'street','postcode','city'}.issubset(matched)
            score = 45 + 35*register + 20*address if 'name' in matched else 15*register
            yield lei, domain, dict(source=url, basis='imprint', matched=matched,
                                    conflicts=conflicts, parent_only=parent_only,
                                    careers_lead=clean(item.get('careers_url')),
                                    score=0 if conflicts or parent_only else score)


def run(rows, out, graph=None, evidence=None):
    pool = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r['decision'] in ('candidate','conflict') and r['domain']:
            pool[r['lei']][r['domain']].append(dict(source=r['source'], proof=r['proof'],
                                                    basis=r['basis'], score=25))
    if graph:
        for lei, domain, fact in vertices(graph,rows):
            pool[lei][domain].append(fact)
    if evidence:
        supplement(rows, Path(__file__).resolve().parent)
        for lei, domain, fact in imprint(rows, read_csv(evidence)):
            pool[lei][domain].append(fact)
    out.mkdir(parents=True, exist_ok=True)
    stats = Counter(new_leads=0, unique_uncontested_new=0)
    with (out/'ranked.jsonl').open('x', encoding='utf8') as stream:
        for r in rows:
            options = []
            for domain, facts in pool[r['lei']].items():
                veto = domain == r['domain'] and r['correct']=='0'
                blocked = veto or any(f.get('parent_only') or f.get('conflicts') for f in facts)
                relevance = 'careers link for review' if not blocked and any(
                    f.get('careers_lead') and 'name' in f['matched'] for f in facts) else 'unknown'
                options.append(dict(domain=domain, evidence=facts, employer_relevance=relevance,
                                    score=0 if blocked else max(f['score'] for f in facts),
                                    veto=veto, blocked=blocked))
            options.sort(key=lambda o:(-o['score'], o['domain']))
            state = 'conflict' if len(options)>1 or r['decision']=='conflict' else (
                    'review' if options else 'missing')
            stats[state] += 1
            if r['decision']=='missing' and any(o['score'] > 0 for o in options):
                stats['new_leads'] += 1
                stats['unique_uncontested_new'] += int(len(options)==1)
            print(json.dumps(dict(lei=r['lei'], ordinal=r['ordinal'], baseline=r['decision'],
                                  status=state, ranked=options), ensure_ascii=False), file=stream)
    summary = dict(digest=DIGEST, sample=len(rows), counts=stats, promoted=0,
                   graph=graph.name if graph else None, evidence=evidence.name if evidence else None)
    with (out/'summary.json').open('x', encoding='utf8') as stream:
        json.dump(summary, stream, indent=2)
    print(json.dumps(summary))


if __name__ == '__main__':
    parser = arguments(__doc__, 'output/v41')
    parser.add_argument('--graph', type=Path)
    parser.add_argument('--evidence', type=Path)
    args = parser.parse_args()
    run(frozen(args.folder,args.db),args.out,args.graph,args.evidence)
