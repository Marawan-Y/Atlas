"""Small explainable text classifier. Pure Python TF-IDF against bilingual sector descriptions."""
from collections import Counter
import math
import re
from taxonomy import SECTORS

DESCRIPTIONS=[
 'autonomous robots automation fleet navigation intralogistics mobile robotics fahrerlose transportsysteme fahrzeuge automatisierung roboter steuerung',
 'software cloud applications security programming network application apps saas datacenter data analytics internet anwendungen datenbanken server hosting',
 'solar photovoltaic electricity energy power wind farms turbines renewable strom energie windkraft photovoltaik netze versorgung',
 'property buildings real estate residential housing rentals apartments homes rentals wohnungen grundstücke vermietung immobilien',
 'credit insurance financial assets funds banking risk investments pensions versicherungen kredite geld anlage kapital vorsorge',
 'medical drugs hospital diagnostics medicine clinical care healthcare patient therapy imaging pharmacy gesundheit medikamente patienten medizin therapie pflege',
 'cars vehicles mobility automotive engines drivetrains chassis automobile fahrzeuge antrieb fahrzeugtechnik karosserie elektrofahrzeuge',
 'freight warehousing cargo fleet rail shipping delivery transport logistics aerospace aircraft luftfahrt logistik güter lagerung lager transport',
 'manufacturing machinery engineering production industrial equipment electronics components mechanical semiconductor anlagen fertigung maschinen produktion entwicklung bauteile',
 'construction building architect civil infrastructure contracting buildings baustellen hochbau tiefbau sanierung bau architektur',
 'crops agriculture food farming drinks beverage dairy farms restaurant lebensmittel erzeugnisse landwirtschaft getränke nahrungsmittel',
 'education research science academic university students school training forschung wissenschaft studium schule hochschule weiterbildung',
 'wholesale commerce online retail stores goods trading retail distribution geschäfte einzelhandel großhandel vertrieb handel',
 'communications entertainment broadband mobile media video advertising publishing internet werbung verlag medien kommunikation telefonie',
 'professional advisory audit accounting consultancy tax legal law consulting beratung prüfung steuern steuerberatung recht kanzlei',
 'chemical plastics recycling materials waste sustainability pollution chemicals entsorgung umwelt chemie recycling kunststoff',
 'hotel resort travel tourism accommodation hospitality vacation urlaub reise hotel tourismus übernachtung',
 'holdings holding investment administration portfolio management beteiligungen verwaltung gesellschaften anteile'
]
def tokens(text):
    return Counter(re.findall(r'[a-zäöüß]{3,}',text.lower()))
CORPUS={k:tokens(v) for k,v in zip(SECTORS,DESCRIPTIONS,strict=True)}
DF=Counter(word for doc in CORPUS.values() for word in doc)
IDF={k:1+math.log((len(CORPUS)+1)/(v+1)) for k,v in DF.items()}
def vector(doc):
    vals={k:(1+math.log(v))*IDF[k] for k,v in doc.items() if k in IDF}
    length=math.sqrt(sum(v*v for v in vals.values()))
    return {k:v/length for k,v in vals.items()}
INDEX={k:vector(doc) for k,doc in CORPUS.items()}
def infer(text):
    query=vector(tokens(text))
    scores=sorted(((sum(v*query.get(w,0) for w,v in ref.items()),label)
                   for label,ref in INDEX.items()),reverse=True)
    score,label=scores[0]
    shared=sorted(set(INDEX[label]) & query.keys())
    if len(shared)<2 or score<.30 or score-scores[1][0]<.10:return None
    return label,round(score,3),shared
