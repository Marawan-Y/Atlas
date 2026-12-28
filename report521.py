"""Private, local development diagnostics. Never distribute with the blind packet."""
from html import escape

from report52 import NAMES, page, pct, table
from diagnostics521 import ENCODERS


def dashboard(path,s,data):
    sample = data['sample']
    cards = [('Development',s['development']),('Excluded evaluation',s['excluded_evaluation']),
             ('Pilot groups',sample['unique_groups']),('Pilot labels',sample['resolved'])]
    body = '<main>'+''.join(f'<article>{k}<strong>{n:,}</strong></article>' for k,n in cards)+'</main>'
    body += ('<section><h2>Development only</h2>Both encoders reproduce every original decision at 0.03. '
             'Coverage measures how often a model answers. Agreement cannot establish correctness. '
             'Pilot metrics are exploratory. No threshold or winner selected.</section>')
    body += '<section><h2>Independent pilot</h2>'+table(['Stratum','Target','Actual'],
        [[k,v,sample['actual'].get(k,0)] for k,v in sample['target'].items()]+
        [['Reserve',0,sample['actual'].get('reserve',0)]])
    body += '<p>Give reviewers only <a href="review.html">review.html</a>. Keep the report and diagnostics private.</p></section>'
    methods = sorted(data['models'])
    body += '<section><h2>Prediction coverage</h2>'+table(
        ['Method','Calls','Coverage','Rated','Pilot precision','Pilot F1','Random F1'],
        [[m+' · '+NAMES[m],v['calls'],pct(v['calls']/s['development']),v['labelled']['reviewed'],
          pct(v['labelled']['precision']),pct(v['labelled']['macro_f1']),pct(v['random']['macro_f1'])]
         for m,v in sorted(data['models'].items())])+'</section>'
    body += '<section><h2>Paired decisions</h2><a href="cases.html">Inspect company comparisons</a> · Agreement uses companies where both methods answered.'+table(
        ['Left / right','Same','Different','Left only','Right only','Neither','Agreement'],
        [[k.replace('_',' / '),v['same'],v['different'],v['left_only'],v['right_only'],v['neither'],pct(v['agreement'])]
         for k,v in data['pairs'].items()])+'</section>'
    for m in ENCODERS:
        d = data['models'][m]
        body += (f'<section><h2>{NAMES[m]} · thresholds</h2>Top two cosine scores and their difference. '
                 f'{d["at_limit"]} texts reached the token limit. A dash means no denominator.')
        probe = d.get('named_descriptions')
        if probe:
            body += (f'<p>Adding sector names to the descriptions changes {probe["changed_top"]} top choices '
                     f'and produces {probe["calls"]} calls at 0.03. Accuracy of this variation is unknown.</p>')
        body += table(['Score','P10','Median','P90'],
                      [[k,v['p10'],v['p50'],v['p90']] for k,v in d['distributions'].items()])
        body += table(['Margin','Calls','Coverage','Pilot precision','Pilot recall','Pilot F1','Random F1'],
                     [[f"{x['threshold']:.3f}",x['calls'],pct(x['coverage']),
                       *[pct(x['labelled'][k]) for k in ('precision','recall','macro_f1')],
                       pct(x['random']['macro_f1'])] for x in d['grid']])+'</section>'
    for field in ('language','length'):
        body += f'<section><h2>Coverage by {field}</h2>'+table(['Slice','Rows']+methods,
            [[name,v['n'],*[pct(v['coverage'][m]) for m in methods]] for name,v in data[field].items()])+'</section>'
    body += '<section><h2>Sector disagreements</h2>Each disputed company may involve multiple sectors.'+table(
        ['Suggested sector','Involved','Disputed']+methods,
        [[name,v['involved'],v['disputed'],*[v['calls'][m] for m in methods]]
         for name,v in sorted(data['sectors'].items(),key=lambda x:-x[1]['disputed'])])+'</section>'
    body += '<small>V5.2 freeze · '+escape(s['freeze'])+'</small>'
    page(path,'Classification diagnostics',body,version='5.2.1')


def cases_page(path,rows,predictions):
    """Local identity drilldown, deliberately separate from the review packet."""
    body = ('<section>Analyst only · Development companies. Blank predictions appear as a dash. '
            'Use the company identifier to check the original evidence. Never give this page to reviewers.</section>')
    for rule in ('M02','M01'):
        body += '<h2>'+NAMES[rule]+' and MiniLM</h2>'
        groups = {s:[] for s in ('Different sectors','MiniLM only','Rules only','Neither','Same sector')}
        for k,r in sorted(rows.items()):
            left,right = predictions[rule][k],predictions['M05'][k]
            if left and right:
                group = 'Same sector' if left==right else 'Different sectors'
            else:
                group = 'Rules only' if left else 'MiniLM only' if right else 'Neither'
            groups[group].append([r['name'],r['lei'],left or '—',right or '—',predictions['M06'][k] or '—'])
        for title,items in groups.items():
            body += f'<details><summary>{title} · {len(items):,}</summary>'
            body += table(['Company','LEI',rule,'MiniLM','E5'],items)+'</details>'
    page(path,'Company comparisons',body,version='5.2.1')
