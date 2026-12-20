"""Non-authoritative signals. Order matters only for the primary browsing bucket."""
import re
SECTORS={
'Robotics & automation':r'robot|automatisierung|automation|mechatron',
'Software & IT':r'software|informatik|datentechnik|computer|digital solutions|it.service|cloud computing|information technolog|cybersecurity',
'Energy & utilities':r'energie|energy|solar|windkraft|stadtwerke|windpark|wasserkraft|photovoltaik',
'Real estate':r'immobilien|real estate|grundstück|wohnungs|grundbesitz|wohninvest|property management',
'Finance & insurance':r'bank\b|sparkasse|finanz|insurance|versicherung|investment|vermögens|capital management|asset management',
'Health & life sciences':r'klinik|apotheke|pharma|medical|gesundheit|mediz|pflege|biotech|health|dental|hospital',
'Automotive & mobility':r'automobil|automotive|fahrzeug|autohaus|mobility|kfz\b|e.mobility',
'Transport & logistics':r'logisti|transport|spedition|schiff|reederei|fracht|luftfahrt|flugzeug|aviation|aerospace',
'Industrial & engineering':r'maschinen|engineering|ingenieur|metall|technik|mechanik|elektroni|industrial|manufacturing|fertigung|sensor|semiconductor|werkzeug|stahl',
'Construction':r'\bbau|bau\b|architekt|construction|handwerk|bedachung',
'Food & agriculture':r'agrar|landwirt|hofladen|lebensmittel|food|brauerei|bäckerei|molkerei|getränke|gastronom|restaurant|weingut',
'Research & education':r'universit|schule|hochschul|forschung|akademie|bildung|research|education|institute of',
'Commerce':r'handel|e.commerce|vertrieb|retail|großmarkt|einzelhandel',
'Media & telecom':r'verlag|telekom|media\b|medien|marketing|telecom|kommunikation',
'Professional services':r'consult|beratung|anwalt|anwälte|steuerberater|wirtschaftsprüf|accounting',
'Environment & materials':r'chemie|chemical|kunststoff|recycling|entsorgung|umwelt|papier',
'Hospitality':r'hotel|touristik|tourism|reisen\b',
'Holding & management':r'beteiligung|holding|verwaltung|management',
}
COMPILED=[(k,re.compile(v,re.I)) for k,v in SECTORS.items()]
def classify(text):
    if text in SECTORS:return text
    return next((k for k,p in COMPILED if p.search(text or '')), 'Unknown')
def footprint(country):
    if not country:return 'Unknown'
    return 'German parent' if country.upper() in ('DE','DEU','GERMANY','DEUTSCHLAND') else 'Foreign parent'
def city_name(raw):
    name=re.sub(r'^\s*(?:D-)?\d{5}\s+','',raw).strip()
    return {'munich':'München','muenchen':'München','münchen':'München','berlin':'Berlin',
            'hamburg':'Hamburg','cologne':'Köln','frankfurt/main':'Frankfurt am Main',
            'dusseldorf':'Düsseldorf','duesseldorf':'Düsseldorf','nuremberg':'Nürnberg',
            'koeln':'Köln'}.get(name.casefold(),name or 'Unknown')
