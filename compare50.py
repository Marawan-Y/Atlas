"""Blind sector review and paired offline baselines. No training or production writes."""
import hashlib
import heapq
import json
from collections import Counter

from language import IDF, infer, tokens
from taxonomy import COMPILED, SECTORS

METHODS = ('first_rule', 'unambiguous_rule', 'tfidf', 'agreement')


def predict(text):
    matches = [sector for sector, pattern in COMPILED if pattern.search(text)]
    first = matches[0] if matches else None
    single = first if len(matches) == 1 else None
    # infer requires two distinct terms from its dictionary.
    signal = infer(text) if len(tokens(text).keys() & IDF.keys()) >= 2 else None
    model = signal[0] if signal else None
    return dict(first_rule=first, unambiguous_rule=single, tfidf=model,
                agreement=single if single == model else None)


def ratio(num, den):
    return round(num / den, 6) if den else None


def scores(pairs):
    """Treat abstention as a miss for recall. Macro average over the same supported classes for all methods."""
    actual, predicted, right = Counter(), Counter(), Counter()
    for truth, guess in pairs:
        actual[truth] += 1
        if guess:
            predicted[guess] += 1
            right[guess] += int(guess == truth)
    n, calls, hits = sum(actual.values()), sum(predicted.values()), sum(right.values())
    labels = sorted(actual)
    f1 = [2 * right[k] / (actual[k] + predicted[k]) for k in labels]
    return dict(reviewed=n, calls=calls, correct=hits, precision=ratio(hits, calls),
                coverage=ratio(calls, n), recall=ratio(hits, n),
                macro_f1=ratio(sum(f1), len(f1)), supported_classes=len(actual))


class Trial:
    """Fixed bottom-k hash sample for each input population, independent of predictions."""
    def __init__(self, frame, size=300):
        self.frame, self.size = frame, size
        self.sample = []
        self.rows = self.conflicts = 0
        self.calls = Counter()

    def add(self, lei, name, text, sources=()):
        guesses = predict(text)
        self.rows += 1
        self.calls.update(k for k, v in guesses.items() if v)
        if guesses['first_rule'] and guesses['tfidf'] and guesses['first_rule'] != guesses['tfidf']:
            self.conflicts += 1
        data = dict(frame=self.frame, lei=lei, name=name, text=text, sources=list(sources))
        key = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        rank = int.from_bytes(hashlib.sha256(('atlas50/' + self.frame + '/' + lei).encode()).digest(), 'big')
        heapq.heappush(self.sample, (-rank, key, data, guesses))
        if len(self.sample) > self.size:
            heapq.heappop(self.sample)
        return guesses

    def finish(self, stream, labels, external=None):
        paired = []
        external_calls = 0
        for _, key, data, guesses in sorted(self.sample, reverse=True):
            stream.write(json.dumps(dict(data, key=key, sector='', source='', reviewer=''),
                                    ensure_ascii=False) + '\n')
            if external is not None:
                if key not in external:
                    raise ValueError('Missing model prediction. Supply null for abstention.')
                guesses = dict(guesses, external=external.pop(key))
                external_calls += int(guesses['external'] is not None)
            if key in labels:
                paired.append((labels.pop(key), guesses))
        methods = {m: dict(calls=self.calls[m], coverage=ratio(self.calls[m], self.rows),
                           evaluation=scores((y, p[m]) for y, p in paired)) for m in METHODS}
        if external is not None:
            methods['external'] = dict(calls=None, coverage=None, sample_calls=external_calls,
                                       evaluation=scores((y, p['external']) for y, p in paired))
        return dict(rows=self.rows, review_sample=len(self.sample), disagreements=self.conflicts,
                    multiple_rules=self.calls['first_rule'] - self.calls['unambiguous_rule'],
                    methods=methods)


def read_predictions(raw):
    predictions = {}
    for line in raw.decode('utf-8-sig').split("\n"):
        if not line.strip():
            continue
        item = json.loads(line)
        key, guess = item['key'], item['prediction']
        if key in predictions or (guess is not None and guess not in SECTORS):
            raise ValueError('Duplicate key or unknown sector prediction')
        predictions[key] = guess
    return predictions


def read_labels(raw):
    labels, seen, by_lei = {}, set(), {}
    for line in raw.decode('utf-8-sig').split("\n"):
        if not line.strip():
            continue
        item = json.loads(line)
        key = item['key']
        data = {k: item[k] for k in ('frame', 'lei', 'name', 'text', 'sources')}
        if key in seen or hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest() != key:
            raise ValueError('Duplicate or edited review input')
        seen.add(key)
        if item['sector'] == '':
            continue
        if item['sector'] not in SECTORS or not all(isinstance(item[k], str) and item[k].strip()
                                                     for k in ('source', 'reviewer')):
            raise ValueError('Expected an Atlas sector, independent source and reviewer')
        if by_lei.setdefault(item['lei'], item['sector']) != item['sector']:
            raise ValueError('Conflicting primary sectors for the same LEI')
        labels[key] = item['sector']
    return labels
