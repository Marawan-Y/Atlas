"""Private audit indexes. A collision never reassigns an LEI or inherits evidence."""
import json
from collections import Counter

AUTHORITY = "authority not in ('','RA999999')"
REGISTER = "register_type!='' and register_number not in ('','0')"
POSTAL = "postcode glob '[0-9][0-9][0-9][0-9][0-9]'"
RULES = {
    'authority_register': ('authority,register_type,register_number', REGISTER+" and "+AUTHORITY),
    'court_register': ('court,register_type,register_number', REGISTER+" and court!=''"),
    'euid': ('euid', "euid!=''"),
    'name': ('namekey', "namekey!=''"),
    'name_city': ('namekey,city_key', "namekey!='' and city_key not in ('','unknown')"),
    'name_postcode': ('namekey,postcode', "namekey!='' and "+POSTAL),
    'name_address': ('namekey,postcode,street_key', "namekey!='' and street_key!='' and "+POSTAL),
    'address': ('postcode,street_key', "street_key!='' and "+POSTAL),
}
STRONG = {'authority_register','court_register','euid'}


def scalar(db, sql):
    return db.execute(sql).fetchone()[0]


def index_groups(db):
    """Use key groups, never an address-only Cartesian join."""
    stats = {}
    db.execute("""create table membership(rule text, group_lei text references identity,
        lei text references identity, primary key(rule,group_lei,lei)) without rowid""")
    for rule,(columns,condition) in RULES.items():
        db.execute(f"""insert into membership
            select ?,leader,lei from (
                select lei,min(lei) over block as leader,count(*) over block as n
                from identity where {condition} window block as (partition by {columns})
            ) where n>1""",(rule,))
        groups, members, largest, active_only, mixed = db.execute("""
            select count(*),coalesce(sum(n),0),coalesce(max(n),0),
                   coalesce(sum(a=n),0),coalesce(sum(a>0 and a<n),0)
            from (select group_lei,count(*) n,sum(i.status='active') a
                  from membership m join identity i using(lei)
                  where rule=? group by group_lei)""",(rule,)).fetchone()
        stats[rule] = dict(groups=groups, members=members, largest=largest,
                           active_only_groups=active_only, mixed_active_groups=mixed)
    return stats


def review(db, out):
    """Collapse overlapping signals into one pair. No transitive or fuzzy merges."""
    db.execute("""create table review(
        first_lei text references identity, second_lei text references identity,
        priority text, reasons text, primary key(first_lei,second_lei),check(first_lei<second_lei))""")
    pairs = db.execute("""select a.lei,b.lei,group_concat(a.rule),x.status,y.status
        from membership a join membership b on a.rule=b.rule and a.group_lei=b.group_lei
        join identity x on x.lei=a.lei join identity y on y.lei=b.lei
        where a.rule not in ('address','name') and a.lei<b.lei
        group by a.lei,b.lei order by a.lei,b.lei""")
    counts, active = Counter(), Counter()
    for left,right,reasons,s1,s2 in pairs:
        flags = set(reasons.split(','))
        if STRONG & flags:
            priority = '1_register_conflict'
        elif s1==s2=='active':
            priority = '2_active_address' if 'name_address' in flags else '3_active_locality'
        else:
            priority = '4_history_or_unknown'
        counts[priority] += 1
        db.execute('insert into review values(?,?,?,?)',
                   (left,right,priority,','.join(sorted(flags))))
    details = ('lei','uuid','name','status','lei_status','authority','court','reg_no',
               'street','postcode','city','register_type','register_number','successor','registry_url','part','ordinal')
    def describe(lei):
        row = db.execute('select '+','.join(details)+' from identity where lei=?',(lei,)).fetchone()
        return dict(zip(details,row))
    with (out/'review.jsonl').open('x',encoding='utf8') as stream:
        for left,right,priority,reasons in db.execute('select * from review order by priority,1,2'):
            a,b = describe(left),describe(right)
            if set(reasons.split(',')) & STRONG:
                action = 'register collision'
            elif a['successor']==right or b['successor']==left:
                action = 'recorded succession'
            elif all(x['authority'] not in ('','RA999999') and x['register_type']
                     and x['register_number'] not in ('','0') for x in (a,b)):
                action = 'different register keys'
            else:
                action = 'incomplete register keys'
            if a['status']==b['status']=='active':
                active[action] += 1
            record = dict(priority=priority,reasons=reasons.split(','),assessment=action,
                          left=a,right=b)
            print(json.dumps(record,ensure_ascii=False),file=stream)
    return dict(pairs=sum(counts.values()),by_priority=dict(sorted(counts.items())),
                active_pairs=sum(active.values()),active_assessment=dict(active))


def analyse(db,out):
    groups = index_groups(db)
    cases = review(db,out)
    db.execute("""create view succession as
        select a.lei predecessor,a.successor,coalesce(b.status,'outside_snapshot') target_status
        from identity a left join identity b on b.lei=a.successor where a.successor!=''""")
    db.execute("""create view exceptions as
        select lei,name,status,lei_status,checksum_ok,authority,reg_no,part,ordinal
        from identity where checksum_ok=0 or lei_status in ('DUPLICATE','ANNULLED','UNPARSED')
        or register_number='0'""")
    sizes = {k:scalar(db,'select count(*) from '+k) for k in ('canonical','history','quarantine')}
    if sum(sizes.values())!=scalar(db,'select count(*) from identity'):
        raise ValueError('Identity accounting mismatch')
    coverage = dict(zip(('register_usable','missing_register','zero_register','missing_postcode',
                         'nonstandard_postcode','missing_euid','direct_parent_ids','ultimate_parent_ids'),
        db.execute(f"""select sum({REGISTER} and {AUTHORITY}),sum(register_number=''),
            sum(register_number='0'),sum(postcode=''),sum(postcode!='' and not ({POSTAL})),
            sum(euid=''),sum(direct_parent!=''),sum(ultimate_parent!='') from identity""").fetchone()))
    layers = dict(zip(('brand_labels','parent_labels','websites','board_links'),
        db.execute("""select count(nullif(brand,'')),count(nullif(parent_name,'')),
            count(nullif(website,'')),count(nullif(board,'')) from signals""").fetchone()))
    coverage['active_register_usable'] = scalar(db,
        f'select count(*) from canonical where {REGISTER} and {AUTHORITY}')
    return dict(partition=sizes, coverage=coverage, local_signals=layers, collisions=groups,
                review=cases, registered_cities=scalar(db,'select count(distinct city) from identity'),
                registration_status=dict(db.execute(
                    'select lei_status,count(*) from identity group by lei_status')),
                checksum_exceptions=dict(db.execute(
                    'select lei_status,count(*) from identity where checksum_ok=0 group by lei_status')),
                successors=dict(db.execute(
                    'select target_status,count(*) from succession group by target_status')))
