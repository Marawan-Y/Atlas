"""Non-publishing replay of a frozen V3 export. Public requests require --live."""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
import time
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib import parse, robotparser

from network import Client, Unavailable, clean
from registry import norm

DIGEST = '734238e9b0f062bf36d2c50a0713ec2782e0cc034caaa95128f3a0dd2dd037f6'
PAIRS = '1968737cf910980f3ebf612acec38073ab6b5704981e3826611d257b79a37f6d'
REDIRECTS = {301, 302, 303, 307, 308}


def classify(reason):
    msg = str(reason).lower()
    status = re.search(r'\bhttp (\d{3})\b', msg)
    if status:
        code = int(status[1])
        return {401:'unauthorized', 403:'forbidden', 404:'not_found', 410:'gone',
                408:'request_timeout', 413:'payload_too_large', 429:'rate_limit', 502:'bad_gateway',
                504:'gateway_timeout', 503:'service_unavailable'}.get(code, f'http_{code//100}xx')
    for tokens, category in [
        (('cooldown',), 'cooldown'),
        (('response exceeded size limit','download exceeded size limit'), 'response_too_large'),
        (('time budget reached',), 'time_budget'),
        (('host requests long delay',), 'crawl_delay'),
        (('unsupported transfer encoding',), 'content_encoding'),
        (('incomplete download', 'incomplete read', 'incompleteread'), 'incomplete_response'),
        (('no public address',), 'non_public_address'),
        (('connection reset', 'winerror 10054', 'forcibly closed'), 'connection_reset'),
        (('remote end closed', 'remote disconnected'), 'remote_disconnect'),
        (('network is unreachable', 'no route to host'), 'unreachable'),
        (('disallowed',), 'robots_denied'),
        (('robots html',), 'robots_html'),
        (('robots redirect',), 'robots_redirect'),
        (('robots',), 'robots_unavailable'),
        (('hostname mismatch', 'not valid for'), 'tls_hostname'),
        (('expired',), 'tls_expired'),
        (('self-signed', 'self signed'), 'tls_self_signed'),
        (('certificate',), 'tls_certificate'),
        (('unrecognized_name', 'unrecognized name'), 'tls_sni'),
        (('wrong_version',), 'tls_version'),
        (('ssl', 'tls'), 'tls_handshake'),
        (('getaddrinfo', 'resolution', 'name or service'), 'dns'),
        (('timed out', 'timeout'), 'timeout'),
        (('refused',), 'refused'),
        (('too many redirects',), 'redirect_limit'),
        (('redirect',), 'redirect'),
        (('invalid https',), 'invalid_url'),
        (('invalid ipv6', 'invalid url'), 'invalid_url')]:
        if any(t in msg for t in tokens):
            return category
    return 'other'


def redacted(link):
    return link.partition('?')[0]


class Probe(Client):
    """Serial, per-run client. Retain pacing and cooldown across candidates."""
    def _raw(self, link, *args):
        response = self._attempt(link, *args)
        if response[0] == 408:
            # One idempotent retry through the same pacing and time budget.
            self.trace[-1]['retry'] = 'request_timeout'
            return self._attempt(link, *args)
        return response

    def _attempt(self, link, *args):
        event = dict(stage=self.stage, url=redacted(link))
        self.trace.append(event)
        start = time.monotonic()
        try:
            code, loc, data = super()._raw(link, *args)
            event.update(status=code, category='ok' if code == 200 else classify(f'HTTP {code}'))
            if code in REDIRECTS:
                event['location'] = redacted(clean(parse.urljoin(link, loc)))
            return code, loc, data
        except Unavailable as exc:
            event.update(category=classify(exc), reason=str(exc)[:240])
            status = re.match(r'HTTP (\d{3}) ', str(exc))
            if status:
                event['status'] = int(status[1])
            raise
        finally:
            event['seconds'] = round(time.monotonic() - start, 3)

    def _policy(self, host):
        if host not in self.hosts:
            raise Unavailable('Redirect outside canonical hosts')
        if host in self.rules:
            return self.rules[host]
        previous, self.stage = self.stage, 'robots'
        path = f'https://{host}/robots.txt'
        rule = robotparser.RobotFileParser(path)
        visited = set()
        try:
            for _ in range(6):
                if path in visited:
                    raise Unavailable('robots redirect loop')
                visited.add(path)
                code, loc, data = self._raw(path, 1024*1024, 1.3, 12)
                if code in REDIRECTS and loc:
                    path = clean(parse.urljoin(path, loc))
                    if not path or parse.urlsplit(path).hostname not in self.hosts:
                        raise Unavailable('robots redirect outside canonical hosts')
                    continue
                if code in (404, 410):
                    rule.allow_all = True
                elif code == 200:
                    body = data.decode('utf-8-sig', 'replace')
                    if re.search(r'<(?:!doctype|html|head|body)\b', body, re.I):
                        raise Unavailable('robots HTML instead of policy')
                    rule.parse(body.splitlines())
                else:
                    raise Unavailable(f'robots HTTP {code}')
                self.rules[host] = rule
                return rule
            raise Unavailable('robots redirect limit')
        finally:
            self.stage = previous

    def get(self, link, limit):
        # The base client checks the policy of each requested host again after redirects.
        return super().get(link, limit=limit, allowed=self.hosts)

    def evaluate(self, row):
        import research
        site = clean(row['website'])
        domain = row['domain']
        self.hosts = {domain, 'www.' + domain}
        self.trace = []
        self.stage = 'home'
        self.until = time.monotonic() + 100
        result = dict(trace=self.trace, verdict='unproven', recovered=False)
        if not site or parse.urlsplit(site).hostname not in self.hosts:
            raise ValueError('Frozen site/domain mismatch')
        try:
            try:
                home = research.page(self, site)
            except Unavailable as exc:
                if classify(exc) not in {'tls_hostname', 'tls_sni', 'tls_handshake',
                                         'tls_version', 'tls_certificate', 'tls_expired',
                                         'tls_self_signed', 'dns', 'refused', 'timeout'}:
                    raise
                alternate = next(h for h in self.hosts if h != parse.urlsplit(site).hostname)
                self.stage = 'canonical_retry'
                home = research.page(self, parse.urlsplit(site)._replace(netloc=alternate).geturl())
                result['recovered'] = True
            result['canonical'] = home.base
            proof = home
            match = research.identity(row, research.visible(home))
            if not match:
                legal = next((u for u, t in home.links if parse.urlsplit(u).hostname in self.hosts
                              and re.search('impressum|imprint|legal.notice', u+' '+t, re.I)), None)
                if legal:
                    self.stage = 'imprint'
                    proof = research.page(self, legal)
                    match = research.identity(row, research.visible(proof))
            if match:
                result.update(verdict='verified', basis=match, proof=proof.base)
            else:
                result['reason'] = 'Identity could not be verified'
        except (Unavailable, ValueError) as exc:
            result.update(verdict='error', category=classify(exc), reason=str(exc)[:350])
        return result


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def frozen(folder, db_path=None):
    rows = read_csv(folder/'sample.csv')
    digest = hashlib.sha256('\n'.join(r['lei'] for r in rows).encode()).hexdigest()
    summary = json.loads((folder/'summary.json').read_text(encoding='utf-8-sig'))
    if digest != DIGEST or summary['frame']['digest'] != digest or len(rows) != 1000:
        raise ValueError('Expected original V3 sample in frozen order')
    pilot = [r for r in read_csv(folder/'checks.csv') if r['mode']=='pilot']
    checks = {(r['lei'], r['domain']):r for r in pilot}
    candidates = [r for r in rows if r['decision']=='candidate']
    keys = '\n'.join(r['lei']+' '+r['domain']+' '+r['website'] for r in candidates)
    if len(pilot) != 144 or len(checks) != 144 or hashlib.sha256(keys.encode()).hexdigest() != PAIRS:
        raise ValueError('Expected original 144 pilot pairs')
    for r in candidates:
        check = checks.get((r['lei'], r['domain']))
        if not check or any(r[k] != check[k] for k in ('verdict', 'reason')):
            raise ValueError('V3 pilot mismatch')
    for r in rows:
        r.update(namekey=norm(r['name']), reg_no='', street='', brand='', parent='')
    if db_path:
        with closing(sqlite3.connect(db_path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            db.row_factory = sqlite3.Row
            for r in rows:
                data = db.execute('select reg_no,street,brand,parent,name from company where lei=?',
                                  (r['lei'],)).fetchone()
                if not data or data['name'] != r['name']:
                    raise ValueError('Registry/sample mismatch')
                r.update(dict(data))
    return rows


def arguments(description, destination):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('folder', type=Path, nargs='?', default=Path('output/benchmark'))
    parser.add_argument('--db', type=Path, help='optional read-only Atlas registry')
    parser.add_argument('--out', type=Path, default=Path(destination))
    return parser


def run(rows, out, client=None):
    out.mkdir(parents=True, exist_ok=True)
    before, after, errors, changes = Counter(), Counter(), Counter(), Counter()
    live_errors = Counter()
    recovered = 0
    mode = 'live' if client else 'offline'
    with (out/(mode+'.jsonl')).open('x', encoding='utf8') as stream:
        for r in rows:
            if r['decision'] != 'candidate':
                continue
            before[r['verdict']] += 1
            old = dict(verdict=r['verdict'], reason=r['reason'], proof=r['identity_url'])
            if r['verdict'] == 'error':
                old['category'] = classify(r['reason'])
                errors[old['category']] += 1
            new = None
            if client:
                new = dict(verdict='veto') if r['correct']=='0' else client.evaluate(r)
                after[new['verdict']] += 1
                if new['verdict'] == 'error':
                    live_errors[new.get('category', 'other')] += 1
                changes[r['verdict']+'->'+new['verdict']] += 1
                recovered += int(new.get('recovered', False))
            record = {k:r[k] for k in ('ordinal','lei','domain','website','source','proof','correct')}
            record.update(v3=old, v4=new, stamp=datetime.now(timezone.utc).isoformat())
            print(json.dumps(record, ensure_ascii=False), file=stream, flush=True)
    summary = dict(mode=mode, digest=DIGEST, v3=before, errors=errors,
                   v4=after or None, v4_errors=live_errors if client else None,
                   transitions=changes or None,
                   canonical_recoveries=recovered if client else None, promoted=0)
    with (out/(mode+'.json')).open('x', encoding='utf8') as stream:
        json.dump(summary, stream, indent=2)
    print(json.dumps(summary))


if __name__ == '__main__':
    parser = arguments(__doc__, 'output/v4')
    parser.add_argument('--live', action='store_true', help='contact candidate sites for identity checks')
    args = parser.parse_args()
    rows = frozen(args.folder, args.db)
    config = json.loads(Path(__file__).with_name('settings.json').read_text(encoding='utf8'))
    run(rows, args.out, Probe(config) if args.live else None)
