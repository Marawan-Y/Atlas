"""WO-012. Read-only employer intelligence readiness assessment."""
import argparse
import hashlib
import json
import sqlite3
import time
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
from itertools import groupby
from pathlib import Path

from audit44 import FIELDS, MANIFEST, TOTALS, fingerprint
from compare50 import Trial, read_labels, read_predictions
from evidence50 import KINDS, PROVIDERS, age, collisions, evaluate, present, sharing, url
from registry import ROOT
from report50 import render
from resilience import category
from taxonomy import SECTORS

# V4.4 identity table, immutable fields in binary LEI order, compact UTF-8 JSON lines.
PROJECTION = '4dcf9de91e54d3eb49d42908c3f62133694236a9f23be7c0c02f0dc3439e1253'
SIGNALS = ('website','site_basis','industry','sector','board','board_basis','brand','parent',
           'scope','checked','result','reason','due','verified','readable','provider')
RESULTS = ('pending','complete','partial','review','unresolved','failed')
BOARD = ('approved','official link','embedded','brand lead','snapshot')
OBS = {
    'fact': 'kind,value,url,basis,confidence,last_seen',
    'evidence': 'source,source_url,website,industry,basis,recorded',
    'attempt': 'outcome,stamp',
    'v3_label': 'domain,correct',
}


def line(row):
    return json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n'


def groups(db, table):
    """Stream ordered rows for one entity at a time without multiplying counts in joins."""
    query = f'select lei,{OBS[table]} from {table} order by lei,rowid'
    for lei, rows in groupby(db.execute(query), key=lambda r: r['lei']):
        yield lei, [dict(r) for r in rows]


def checked_db(db, expected):
    counts = dict(db.execute('select status,count(*) from company group by status'))
    if counts != expected or db.execute('pragma quick_check').fetchone()[0] != 'ok':
        raise ValueError('Database integrity or population mismatch')
    if db.execute('pragma foreign_key_check').fetchone():
        raise ValueError('Broken database references')
    return counts


def label(value, options):
    return value if value in options else 'other' if present(value) else 'missing'


def assess(db, out, now, labels, expected=TOTALS, projection=PROJECTION, external=None):
    counts = checked_db(db, expected)
    indexes = collisions(db)
    metrics = defaultdict(Counter)
    trials = {key: Trial(key) for key in ('legal_name', 'company_text')}
    identity, inputs = hashlib.sha256(), hashlib.sha256()
    cursors = {k: iter(groups(db, k)) for k in OBS}
    upcoming = {k: next(g, None) for k, g in cursors.items()}
    for k in ('websites','boards','industry','evidence','attempt_outcomes','historical_facts',
              'aligned_facts','providers','failure_reasons','site_issues','board_basis',
              'website_results','board_results','saved_providers','fact_age','evidence_age',
              'website_origin','site_record_failures','website_age','board_age','board_review_status',
              'readable_by_provider'):
        metrics[k] = Counter()
    metrics['evidence']['case_rows'] = 0
    query = 'select ' + ','.join(FIELDS + SIGNALS) + ' from company order by lei'
    with (out/'cases.jsonl').open('x', encoding='utf8', newline='\n') as cases:
        for row in db.execute(query):
            identity.update(line(row[:len(FIELDS)]).encode())
            lei = row['lei']
            bundle = {}
            for k, item in upcoming.items():
                if item and item[0] == lei:
                    bundle[k] = item[1]
                    upcoming[k] = next(cursors[k], None)
            inputs.update(line([lei, row[len(FIELDS):], bundle]).encode())
            site, board = present(row['website']), present(row['board'])
            status = row['status']
            metrics['all_status_websites'][status] += int(site)
            metrics['all_status_boards'][status] += int(board)
            if status != 'active':
                continue
            facts, evidence = bundle.get('fact', []), bundle.get('evidence', [])
            attempts = bundle.get('attempt', [])
            vetoes = {r['domain'] for r in bundle.get('v3_label', []) if r['correct'] == 0}
            a = evaluate(row, facts, evidence, attempts, vetoes, indexes, now)
            trials['legal_name'].add(lei, row['name'], row['name'])
            if a['text']:
                trials['company_text'].add(lei, row['name'], a['text'], a['sources'])
            metrics['readiness'][a['cohort']] += 1
            result = label(row['result'], RESULTS)
            metrics['outcomes'][result] += 1
            metrics['check_age'][a['age']] += 1
            metrics['link_overlap']['both' if site and board else 'site only' if site
                                    else 'board only' if board else 'neither'] += 1
            metrics['attempt_outcomes'].update(label(r['outcome'], RESULTS + ('retry','paused')) for r in attempts)
            if result == 'failed':
                reason = category(row['reason'] or '')
                metrics['failure_reasons']['static' if reason.startswith('static') else reason] += 1
            if site:
                metrics['website_results'][result] += 1
                metrics['site_issues'].update(a['issues'])
                metrics['website_age'][a['age']] += 1
                basis = (row['site_basis'] or '').lower()
                origin = next((v for v in ('snapshot', 'approved.csv', 'brand lead', 'wikidata',
                                           'cordis', 'ror', 'commoncrawl', 'datenanfragen')
                               if basis.split(' / ')[0] == v), 'other' if present(basis) else 'missing')
                metrics['website_origin'][origin] += 1
                if result == 'failed':
                    metrics['site_record_failures']['static' if reason.startswith('static') else reason] += 1
            if board:
                metrics['board_results'][result] += 1
                metrics['board_basis'][label(row['board_basis'], BOARD)] += 1
                metrics['providers'][a['detected'] or 'invalid'] += 1
                metrics['saved_providers'][label(row['provider'], PROVIDERS)] += 1
                metrics['board_age'][a['age']] += 1
                metrics['board_review_status'][a['board_status']] += 1
                if row['readable'] == 1:
                    metrics['readable_by_provider'][a['detected'] or 'invalid'] += 1
            web = metrics['websites']
            web['populated'] += site
            web['https_syntax'] += bool(a['site'])
            web['verified_flag'] += site and row['verified'] == 1
            web['candidate_or_unverified'] += site and row['verified'] != 1
            web['flag_without_site'] += not site and row['verified'] == 1
            web['aligned_identity'] += site and a['identity_proof']
            web['supported_for_review'] += a['supported']
            web['successful_check_with_identity'] += site and a['latest'] and a['identity_proof'] and row['verified'] == 1
            web['matching_source_row'] += site and bool(a['site_source'])
            web['identity_history_on_host'] += site and a['prior_identity']
            web['due_or_undated'] += site and not a['fresh']
            b = metrics['boards']
            b['populated'] += board
            b['https_syntax'] += bool(a['board'])
            b['readable_flag'] += board and row['readable'] == 1
            b['flag_without_board'] += not board and row['readable'] == 1
            b['provider_mismatch'] += board and present(row['provider']) and row['provider'] != a['detected']
            b['aligned_feed'] += board and a['feed']
            b['aligned_same_host_role'] += board and a['role']
            b['supported_for_review'] += a['board_review']
            b['due_or_undated'] += board and not a['fresh']
            raw = present(row['industry'])
            sector = row['sector'] if row['sector'] in SECTORS else 'Unknown'
            metrics['stored_sectors'][sector] += 1
            ind = metrics['industry']
            ind['populated'] += raw
            ind['stored_sector'] += sector != 'Unknown'
            ind['sector_without_industry'] += sector != 'Unknown' and not raw
            ind['matching_source_row'] += raw and any(e['industry'] == row['industry'] and present(e['source'])
                                                      and present(e['basis']) for e in evidence)
            ind['aligned_sector_conflict'] += a['conflict']
            e = metrics['evidence']
            e['unattributed_source_rows'] += sum(not present(v['source']) or not present(v['basis'])
                                                   for v in evidence)
            e['brand'] += present(row['brand'])
            e['parent'] += present(row['parent'])
            e['scope'] += present(row['scope'])
            e['with_attempt'] += bool(attempts)
            e['with_source'] += bool(evidence)
            e['with_fact'] += bool(facts)
            e['with_aligned_fact'] += bool(a['aligned'])
            e['with_identity_history'] += any(f['kind'] == 'Identity' for f in facts)
            e['with_role_history'] += any(f['kind'] == 'Role' for f in facts)
            e['source_rows'] += len(evidence)
            e['fact_rows'] += len(facts)
            e['dated_sourced_fact_rows'] += sum(bool(url(f['url'])) and present(f['basis']) and present(f['value'])
                                                and age(f['last_seen'], now) in ('0-30d','31-90d','over 90d')
                                                for f in facts)
            metrics['historical_facts'].update({label(f['kind'], KINDS) for f in facts})
            metrics['aligned_facts'].update(a['aligned'])
            metrics['fact_age'].update(age(f['last_seen'], now) for f in facts)
            metrics['evidence_age'].update(age(r['recorded'], now) for r in evidence)
            if site or board or raw or facts or evidence or row['verified'] or row['readable']:
                cases.write(line(dict(lei=lei, result=result, checked=row['checked'],
                                      site_basis=row['site_basis'], board_basis=row['board_basis'],
                                      verified=row['verified'], readable=row['readable'],
                                      industry=row['industry'], stored_sector=sector, **a)))
                e['case_rows'] += 1
    if (sum(metrics['website_results'].values()) != metrics['websites']['populated']
            or sum(metrics['board_review_status'].values()) != metrics['boards']['populated']
            or trials['company_text'].rows != (metrics['readiness']['text trial']
                                              + metrics['readiness']['text with conflict'])):
        raise ValueError('Exposure totals differ')
    if any(upcoming.values()) or identity.hexdigest() != projection:
        raise ValueError('Orphan records or changed V4.4 identity projection')
    if any(sum(metrics[k].values()) != counts['active'] for k in
           ('outcomes','readiness','link_overlap','check_age','stored_sectors')):
        raise ValueError('Active denominators differ')
    with (out/'review.jsonl').open('x', encoding='utf8', newline='\n') as stream:
        benchmark = {k: t.finish(stream, labels, external) for k, t in trials.items()}
    if external:
        raise ValueError("Unexpected model prediction keys")
    if labels:
        raise ValueError('Review labels do not match this sample')
    return dict(version='5.0', manifest=MANIFEST, projection=projection, inputs_sha256=inputs.hexdigest(),
                as_of=now.isoformat(), counts=counts, sharing=sharing(indexes), **metrics,
                classification=benchmark, live_accessibility=None, current_vacancies=None,
                independent_website_precision=None, requests=0, production_writes=0, promoted=0)


def run(out, reviews=None, root=ROOT, now=None, predictions=None):
    start = time.monotonic()
    now = now or datetime.now(timezone.utc).replace(microsecond=0)
    if fingerprint(json.loads((root/'manifest.json').read_bytes())) != MANIFEST:
        raise ValueError('Unexpected Atlas manifest')
    raw = reviews.read_bytes() if reviews else b''
    labels = read_labels(raw)
    model = predictions.read_bytes() if predictions else None
    external = read_predictions(model) if predictions else None
    out.mkdir(parents=True, exist_ok=False)
    uri = (root/'state/atlas.db').resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('pragma query_only=on')
        db.execute('begin')
        summary = assess(db, out, now, labels, external=external)
    summary["predictions_sha256"] = hashlib.sha256(model).hexdigest() if predictions else None
    summary.update(labels_sha256=hashlib.sha256(raw).hexdigest() if reviews else None)
    render(summary, out)
    summary['elapsed_seconds'] = round(time.monotonic() - start, 3)
    (out/'summary.partial').write_text(json.dumps(summary, indent=2), encoding='utf8')
    (out/'summary.partial').rename(out/'summary.json')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('output/v50'))
    parser.add_argument('--reviews', type=Path, help='independently labelled private review JSONL')
    parser.add_argument('--predictions', type=Path, help='optional local model predictions, JSONL')
    args = parser.parse_args()
    print(json.dumps(run(args.out, args.reviews, predictions=args.predictions), indent=2))
