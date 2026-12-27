"""Offline primary industry challengers. Inputs are V5.1 company text only."""
import time
import tracemalloc

from cohort52 import require, indexed
from language import CORPUS, DESCRIPTIONS, infer, tokens
from profile51 import digest
from taxonomy import COMPILED, SECTORS, classify
from weights52 import MODELS


def weighted(text):
    words = tokens(text).keys()
    weights = {}
    for sector, pattern in COMPILED:
        matches = {m.group().casefold() for m in pattern.finditer(text)}
        score = 2*len(matches) + len(words & CORPUS[sector].keys())
        if score >= 2:
            weights[sector] = score
    order = sorted(weights, key=lambda s: (-weights[s], s))
    if not order or len(order)>1 and weights[order[0]]==weights[order[1]]:
        return None, weights
    return order[0], weights


def folds(rows, keys):
    groups = sorted({rows[k]['group'] for k in keys})
    bucket = {g:i%min(len(groups),5) for i,g in enumerate(groups)}
    for number in sorted(set(bucket.values())):
        yield [k for k in keys if bucket[rows[k]['group']]==number]


def sparse(rows, train, method):
    import sklearn
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import FeatureUnion
    from sklearn.svm import LinearSVC

    def fit(keys, targets):
        features = FeatureUnion([
            ('words',TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True)),
            ('chars',TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),sublinear_tf=True))
        ])
        model = (LogisticRegression(max_iter=1000,random_state=52,class_weight='balanced')
                 if method=='M03' else LinearSVC(random_state=52,class_weight='balanced',max_iter=5000))
        matrix = features.fit_transform([rows[k]['text'] for k in keys])
        model.fit(matrix,[train[k] for k in keys])
        test = features.transform([rows[k]['text'] for k in targets])
        return {k:str(label) if test.indptr[i+1]>test.indptr[i] else None
                for i,(k,label) in enumerate(zip(targets,model.predict(test),strict=True))}

    oof = {}
    for valid in folds(rows, sorted(train)):
        fitting = sorted(train.keys()-set(valid))
        require(len({train[k] for k in fitting})>=2, 'Need two classes in every training fold')
        oof.update(fit(fitting, valid))
    # All unlabelled rows use the final fit. Only OOF predictions enter the development ranking.
    results = fit(sorted(train),sorted(rows.keys()-train.keys()))
    return dict(results,**oof), {'sklearn':sklearn.__version__, 'folds':len(list(folds(rows,train)))}


def embeddings(rows, root, method, trace=None):
    """Trusted local encoder export with final hidden state, never a remote model ID."""
    import numpy as np
    import tokenizers
    import onnxruntime as ort
    from tokenizers import Tokenizer
    e5 = method=='M06'
    identifier, expected = MODELS['e5' if e5 else 'minilm']
    hashes = {name:digest(root/name) for name in expected}
    require(hashes==expected, 'Wrong encoder or tokenizer for '+identifier)
    tokenizer = Tokenizer.from_file(str(root/'tokenizer.json'))
    limit = 512 if e5 else 128
    if hasattr(tokenizer,'compile'):
        tokenizer.truncation = tokenizers.Truncation(max_length=limit)
        tokenizer.padding = None
        tokenizer = tokenizer.compile()
    else:
        tokenizer.enable_truncation(max_length=limit)
        tokenizer.no_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(root/'model.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
    names = {i.name for i in session.get_inputs()}
    require({'attention_mask','input_ids'}<=names<=
            {'input_ids','attention_mask','token_type_ids'}, 'Unexpected ONNX inputs')

    def embed(text, key=None):
        enc = tokenizer.encode(('query: ' if e5 else '')+text)
        if trace is not None and key is not None:
            trace[key] = dict(tokens=len(enc.ids), at_limit=len(enc.ids)==limit)
        inputs = dict(input_ids=enc.ids, attention_mask=enc.attention_mask, token_type_ids=enc.type_ids)
        batch = {name:np.asarray([inputs[name]],dtype=np.int64) for name in names}
        hidden = session.run(['last_hidden_state'],batch)[0]
        require(hidden.shape==(1,len(enc.ids),384),'Expected multilingual encoder hidden states')
        vec = np.average(hidden[0], axis=0, weights=enc.attention_mask)
        norm = np.linalg.norm(vec)
        require(np.isfinite(norm) and norm>0,'Invalid embedding')
        return vec/norm

    prototypes = np.stack([embed(d) for d in DESCRIPTIONS])
    if trace is not None:
        named = np.stack([embed(s+' '+d) for s,d in zip(SECTORS,DESCRIPTIONS,strict=True)])
    guesses = {}
    for k,row in rows.items():
        guesses[k] = None
        if row['text']:
            vector = embed(row['text'],k)
            sims = prototypes @ vector
            top, runner = np.argsort(-sims)[:2]
            if trace is not None:
                alternate = named @ vector
                i,j = np.argsort(-alternate)[:2]
                trace[k].update(named_top=list(SECTORS)[i],named_margin=float(alternate[i]-alternate[j]))
                trace[k].update(top=list(SECTORS)[top], runner=list(SECTORS)[runner],
                                first=float(sims[top]), second=float(sims[runner]),
                                margin=float(sims[top]-sims[runner]))
            if sims[top]-sims[runner]>=0.03:
                guesses[k] = list(SECTORS)[top]
    return guesses, dict(onnxruntime=ort.__version__, tokenizers=tokenizers.__version__,
                         model=identifier, files=hashes)


def external(path, seal, rows):
    items = indexed(path)
    require(items.keys()==rows.keys(),'Supply every non-held prediction exactly once')
    require(all(v['snapshot']==seal and (v['primary'] is None or v['primary'] in SECTORS)
                for v in items.values()),'Invalid external prediction or snapshot')
    return {k:v['primary'] for k,v in items.items()}, {'input_sha256':digest(path)}


def run_models(rows, seal, train, minilm=None, e5=None, llm=None):
    outputs, status, signals = {}, {}, {}

    def run(name, fn):
        tracemalloc.start()
        start = time.perf_counter()
        try:
            predictions, meta = fn()
            require(predictions.keys()==rows.keys(), 'Unpaired model results')
            outputs[name] = predictions
            status[name] = dict(state='ran', seconds=round(time.perf_counter()-start,5),
                                python_peak_bytes=tracemalloc.get_traced_memory()[1],
                                calls=sum(v is not None for v in predictions.values()), **meta)
        finally:
            tracemalloc.stop()

    def simple(fn):
        return {k:fn(r['text']) for k,r in rows.items()}, {}

    def rules():
        predictions = {}
        for k,r in rows.items():
            predictions[k], signals[k] = weighted(r['text'])
        return predictions, {}

    run('M01',lambda:simple(lambda t:None if (v:=classify(t))=='Unknown' else v))
    run('M02',rules)
    run('B00',lambda:simple(lambda t:(infer(t) or (None,))[0]))
    sufficient = len(set(train.values()))>=2 and all(
        len({train[k] for k in train.keys()-set(valid)})>=2 for valid in folds(rows,train))
    for method in ('M03','M04'):
        if not sufficient:
            status[method] = dict(state='needs development labels across groups')
            continue
        try:
            run(method,lambda:sparse(rows,train,method))
        except ImportError:
            status[method] = dict(state='needs scikit-learn')
    for method, root in [('M05',minilm),('M06',e5)]:
        if root:
            run(method,lambda:embeddings(rows,root,method))
        else:
            status[method] = dict(state='needs local encoder')
    encoder = 'M06' if e5 else 'M05'
    if encoder in outputs:
        run('M07', lambda:({k:v if v==outputs[encoder][k] else None
                            for k,v in outputs['M02'].items()},dict(encoder=encoder)))
    else:
        status['M07'] = dict(state='needs local encoder')
    if llm:
        run('M08',lambda:external(llm,seal,rows))
    else:
        status['M08'] = dict(state='needs frozen external predictions')
    return outputs, status, signals
