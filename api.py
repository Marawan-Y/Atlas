"""Read-only contract for Atlas, matching and vacancy consumers."""
import csv,json,os,time
from resilience import grade
from datetime import datetime,timezone
from pathlib import Path
from registry import norm,OUT
FIELDS='lei,uuid,name,city,state,postcode,status,form,sector,industry,scope,parent_country,result,verified,website,readable,board,provider,checked,site_basis,board_basis,reason,registry_url,raw_state,raw_city'
FILTERS='city state status sector form scope result provider'.split()
def where(q):
    parts=['1']
    values=[]
    for field in FILTERS:
        if q.get(field):
            parts.append(field+'=?')
            values.append(q[field])
    if q.get('parent')=='other':parts.append("parent_country not in ('','DE','DEU','Germany','Deutschland')")
    if q.get('parent')=='de':parts.append("parent_country in ('DE','DEU','Germany','Deutschland')")
    if q.get('parent')=='unknown':parts.append("parent_country=''")
    proof={'site':'verified=1','board':'readable=1','source':"industry!=''",'hint':"sector!='Unknown' and industry=''",
           'unlinked':"website=''","candidate":"website!='' and verified=0","inferred":"raw_state='' and state!='Unknown'"}
    if q.get('proof') in proof:parts.append(proof[q['proof']])
    if q.get('q'):
        term=norm(q['q'][:160])
        parts.append("""(instr(search,?) or instr(lower(industry),?) or lei=? or uuid=? or postcode=? or
         instr(lower(website),?) or lei in (select lei from fact where instr(lower(value),?)))""")
        values.extend((term,term,q['q'].upper(),q['q'],q['q'],q['q'].lower(),q['q'].lower()))
    return ' and '.join(parts),values

def counts(db,q):
    cond,args=where(q)
    stat=dict(db.execute(f"""select count(*) total,count(case when status='active' then 1 end) active,
        coalesce(sum(verified),0) verified,coalesce(sum(readable),0) readable,
        count(case when industry!='' then 1 end) sourced from company where {cond}""",args).fetchone())
    for col in ('state','city','sector'):
        stat[col]=dict(db.execute(f'select {col},count(*) n from company where {cond} group by {col} order by n desc,{col}',args))
    return stat

def rows(db,q):
    cond,args=where(q)
    size=max(1,min(250,int(q.get('limit',30))))
    start=max(0,int(q.get('offset',0)))
    if q.get('after'):
        cond+=' and lei>?'
        args.append(q['after'])
    order='lei' if 'after' in q else 'namekey,lei'
    data=[dict(r) for r in db.execute(f'select {FIELDS} from company where {cond} order by {order} limit ? offset ?',args+[size+1,start])]
    return {'items':data[:size],'more':len(data)>size,'next':data[size-1]['lei'] if len(data)>size else None}

def profile(db,key):
    r=db.execute('select * from company where lei=?',(key,)).fetchone()
    if not r:raise KeyError(key)
    obj=dict(r)
    for k in ('detail','search','namekey'):obj.pop(k)
    for k,table in [('facts','fact'),('links','evidence'),('attempts','attempt')]:
        obj[k]=[dict(r) for r in db.execute(f'select * from {table} where lei=? order by rowid desc'+(' limit 30' if k=='attempts' else ''),(key,))]
    obj['quality']=grade(obj,obj['facts'])
    return obj

def progress(db):
    row=db.execute('select * from runs order by id desc limit 1').fetchone()
    result=dict(db.execute("select result,count(*) from company where status='active' group by result"))
    remaining=dict(db.execute('select phase,count(*) from task group by phase'))
    coverage=dict(db.execute('''select count(*) active, sum(website!='') candidates,sum(verified) matched,
        sum(board!='') career_links,sum(readable) readable, sum(industry!='') industry,
        sum(scope!='Unknown') operations,sum(parent_country!='') parent from company where status='active' ''').fetchone())
    rate=0
    if row and not row['finished']:
        latest=list(db.execute("select stamp from attempt where run=? and outcome not in ('retry','paused') order by rowid desc limit 101",(row['id'],)))
        if len(latest)>1:
            elapsed=(datetime.fromisoformat(latest[0][0])-datetime.fromisoformat(latest[-1][0])).total_seconds()
            if elapsed>0:rate=round(3600*(len(latest)-1)/elapsed,1)
    sources=[]
    if db.execute("select 1 from sqlite_master where name='health'").fetchone():
        sources=[dict(x) for x in db.execute('''select * from health
          order by until>? desc,errors desc,ok desc limit 20''',(time.time(),))]
    lanes=dict(db.execute('''select case when priority>=2 then 'sites' else 'discovery' end,count(*)
                        from task group by 1'''))
    gaps=dict(db.execute('''select kind,count(distinct lei) from fact join company using(lei)
         where status='active' and kind in ('Product','Project','Role','Technology','Team') group by kind'''))
    return dict(sources=sources,lanes=lanes,signals=gaps,rate=rate,coverage=coverage,run=dict(row) if row else None,remaining=remaining,outcomes=result,
                events=[dict(r) for r in db.execute('select * from event order by rowid desc limit 10')])

def safe(v):
    if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')):return "'"+v
    return v

def export(db,folder=OUT):
    folder.mkdir(exist_ok=True,parents=True)
    for name,query in [('companies',f'select {FIELDS} from company'),('facts','select * from fact'),
                       ('evidence','select * from evidence'),('attempts','select * from attempt'),
                       ('exceptions',"""select lei,name,city,result,reason from company where
                          status='active' and result not in ('pending','complete')""")]:
        tmp=folder/(name+'.tmp')
        cur=db.execute(query)
        with tmp.open('w',encoding='utf-8-sig',newline='') as stream:
            out=csv.writer(stream)
            out.writerow([c[0] for c in cur.description])
            out.writerows([safe(x) for x in r] for r in cur)
        os.replace(tmp,folder/(name+'.csv'))
    tmp=folder/'summary.tmp'
    tmp.write_text(json.dumps(progress(db),indent=2),encoding='utf8')
    os.replace(tmp,folder/'summary.json')
