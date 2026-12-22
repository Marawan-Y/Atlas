"""One fixed public Overpass query per region. Never send cohort data."""
import csv
import gzip
import hashlib
import io
import json
import time
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlencode

from engine import settings
from network import Client
from sources43 import checksum

HOST = 'overpass-api.de'
REGIONS = {'bremen': ('HB', 'Bremen', 3600062718),
           'berlin': ('BE', 'Berlin', 3600062422),
           'hamburg': ('HH', 'Hamburg', 3600062782)}
MAX_BYTES = 50_000_000
TAGS = ('official_name', 'name', 'operator', 'addr:city', 'addr:postcode', 'addr:country',
        'website', 'contact:website')


def endpoint(region):
    code = REGIONS[region][0]
    query = ('[out:json][timeout:60][maxsize:134217728];'
             f'area["ISO3166-2"="DE-{code}"]["boundary"="administrative"]->.region;'
             '.region out ids;(nwr(area.region)["website"];'
             'nwr(area.region)["contact:website"];);out tags;out count;')
    return 'https://' + HOST + '/api/interpreter?' + urlencode({'data': query})


def extract(raw, region, path):
    """Refuse partial responses, wrong areas and error pages with HTTP 200."""
    if len(raw) > MAX_BYTES or not raw.lstrip().startswith(b'{'):
        raise ValueError('Expected bounded Overpass JSON. No extract accepted.')
    data = json.loads(raw)
    items = data.get('elements', [])
    if ('remark' in data or len(items) < 3 or items[0].get('type') != 'area'
            or items[0].get('id') != REGIONS[region][2] or items[-1].get('type') != 'count'):
        raise ValueError('Incomplete extract or unexpected area')
    stamp = data['osm3s']['timestamp_osm_base']
    datetime.strptime(stamp, '%Y-%m-%dT%H:%M:%SZ')
    counts, seen = Counter(), set()
    tmp = path.with_suffix('.partial')
    try:
        # Keep only matching fields. A fixed gzip header makes replays reproducible.
        with tmp.open('xb') as f, gzip.GzipFile(filename='', mode='wb', fileobj=f, mtime=0) as gz, \
                io.TextIOWrapper(gz, encoding='utf8', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(('@type', '@id', *TAGS))
            for obj in items[1:-1]:
                kind, key, tags = obj['type'], obj['id'], obj['tags']
                if (kind not in ('node', 'way', 'relation') or type(key) is not int or key <= 0
                        or (kind, key) in seen or not {'website','contact:website'}.intersection(tags)
                        or any(not isinstance(tags.get(k,''), str) for k in TAGS)):
                    raise ValueError('Invalid or duplicate OSM object')
                seen.add((kind,key))
                counts[kind+'s'] += 1
                writer.writerow((kind, key, *(tags.get(k,'') for k in TAGS)))
        counts['total'] = len(seen)
        if any(items[-1]['tags'].get(k) != str(counts[k])
               for k in ('nodes','ways','relations','total')):
            raise ValueError('OSM count mismatch')
        tmp.rename(path)
    finally:
        tmp.unlink(missing_ok=True)
    return dict(objects=len(seen), osm_timestamp=stamp, response_bytes=len(raw),
                response_sha256=hashlib.sha256(raw).hexdigest(), sha256=checksum(path))


def acquire(folder, region):
    """Reuse a completed local snapshot. Leave a failed attempt visible."""
    folder = folder / region
    path = folder / (region+'.osm.csv.gz')
    receipt = folder / 'receipt.json'
    url = endpoint(region)
    if folder.exists():
        if not receipt.exists():
            raise ValueError('Incomplete acquisition. Inspect and archive the regional folder first.')
        info = json.loads(receipt.read_text(encoding='utf8'))
        if info['url'] != url or checksum(path) != info['sha256']:
            raise ValueError('Changed OSM cache. Preserve for inspection.')
        return path, dict(info, cached=True, requests=0, seconds=0)
    folder.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    client = Client(settings())
    client.until = start + 120
    info = dict(url=url, region=region, started=datetime.now(timezone.utc).isoformat(),
                cost_eur=0, cached=False)
    try:
        raw, final = client.get(url, limit=MAX_BYTES, api=True, timeout=115, allowed={HOST})
        if final != url:
            raise ValueError('Unexpected API endpoint')
        info.update(extract(raw, region, path))
    except Exception as exc:
        info.update(error=type(exc).__name__, reason=str(exc)[:200], requests=client.calls,
                    seconds=round(time.monotonic()-start, 4))
        (folder/'failure.json').write_text(json.dumps(info, indent=2), encoding='utf8')
        raise
    info.update(requests=client.calls, seconds=round(time.monotonic()-start, 4))
    receipt.write_text(json.dumps(info, indent=2), encoding='utf8')
    return path, info
