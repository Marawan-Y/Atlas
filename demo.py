"""Portable demo with real aggregate counts and a completely isolated synthetic trace."""
import json,tempfile,threading,webbrowser
from pathlib import Path
from contextlib import closing
from engine import prepare,connect,settings,enqueue,process,DATA,ROOT,lock
import api
from tests.fixtures import Mock,add,PAGES,SITE,FEED

def simulations():
    pages=[PAGES,dict(PAGES,**{SITE+'impressum':'Demo Robotics GmbH 10115 Berlin'}),
           {k:v for k,v in PAGES.items() if k!=FEED},{}]
    results=[]
    for p in pages:
        with closing(connect(':memory:',True)) as db:
            add(db)
            client=Mock(p)
            process(db,enqueue(db,'initial'),dict(settings(),retry_seconds=0),client,threading.Event())
            r=api.profile(db,'DEMO')
            results.append(dict(outcome=r['result'],reason=r['reason'],facts=r['facts'],calls=client.calls))
    return results

def build(db,output):
    summary=api.counts(db,{})
    examples={}
    for city in list(summary['city'])[:35]+['Regensburg']:
        examples[city]=[dict(r) for r in db.execute("""select name,form,status,sector,city,postcode,lei from company
            where city=? order by length(website) desc,length(board) desc,name limit 12""",(city,))]
    content=dict(count=summary['total'],cities={k:summary['city'][k] for k in examples},
                 samples=examples,geometry=json.loads((ROOT/'web/map.json').read_text(encoding='utf8')),traces=simulations())
    page=(ROOT/'docs/demo.in').read_text(encoding='utf8')
    output.write_text(page.replace('___DATA___',json.dumps(content).replace('<','\\u003c')),encoding='utf8')

if __name__=='__main__':
    dest=ROOT/'Atlas-Demo.html'
    with lock(DATA),closing(connect(DATA/'atlas.db',True)) as db:
        prepare(db)
        build(db,dest)
    webbrowser.open(dest.as_uri())
