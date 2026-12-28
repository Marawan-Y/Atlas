"""Atlas development taxonomy. Phrase families describe activities, not official economic codes."""
import re

# Strong activity phrases and weaker contextual evidence. Keep raw features for inspection.
ACTIVITIES = {
    'Software & IT': (
        r'saas|softwareentwicklung|software development|managed it services|it-dienstleistungen|'
        r'remote management|softwarelösungen|cloud software|cybersecurity services|'
        r'we (?:develop|build) software|wir entwickeln software|software as a service|it consulting',
        r'software|remote support|reasoning engine|cloud transformation|datenbanken|ai suite|it-support|platform'),
    'Energy & utilities': (
        r'stromtarife?|gastarife?|strompreis\w*|stromkennzeichnung|stromversorgung|energieversorgung|'
        r'stromlieferung|naturstrom|wir liefern strom|electricity supply|electricity tariffs?|power generation',
        r'strom|gas|wasser|erneuerbare energien|energienetze|energy supply|anlagenoptimierung|gasversorgung'),
    'Real estate': (
        r'immobilienverwaltung|hausverwaltung|wohnungsvermietung|mietwohnungen|real estate management|'
        r'property management|residential lettings|vermietung von (?:immobilien|wohnungen)',
        r'immobilien|grundstücke|wohnungsbau|vermietung|real estate'),
    'Finance & insurance': (
        r'girokont(?:o\w*|en)|online[- ]?banking|privatbank|privatgiro\w*|kreditkarte\w*|chiptan|'
        r'pensionskasse|unterstützungskasse|zahlungsdienst\w*|zahlungs- & finanzlösungen|'
        r'we invest in|venture capital|banking services|insurance policies|versicherungsverträge',
        r'banking|privatkunden|altersvorsorge|finanzlösungen|kredite|versicherte|firmenkunden'),
    'Health & life sciences': (
        r'krankenhausaufenthalt|patientenversorgung|notaufnahme|wir behandeln|patient care|clinical care|'
        r'we treat patients|arztpraxis|arzneimittelhersteller|pharmaceutical manufacturing|ambulante pflege',
        r'behandlung|diagnostik|patienten|therapie|notfall|pharmazeutische produkte'),
    'Automotive & mobility': (
        r'automobilhersteller|fahrzeugbau|autohaus|automotive supplier|car dealership|fahrzeughersteller|'
        r'we manufacture vehicles|autovermietung|gebrauchtwagenhandel',
        r'neuwagen|gebrauchtwagen|automotive|elektrofahrzeuge|motorräder'),
    'Transport & logistics': (
        r'fluggesellschaft|airline services|frachttransport|spedition|warehousing services|'
        r'freight forwarding|gütertransport|logistikdienstleister|we transport|passenger transport',
        r'flotte|werksshuttle|supply chain management|lagerlogistik|verpackungsdienstleistung|transportpaletten'),
    'Industrial & engineering': (
        r'maschinenbau|maschinenhersteller|leiterplattenhersteller|schleifspindeln|power tools|'
        r'industrial manufacturing|we (?:make|build|manufacture|design) (?:sensors|machines|robots|electronics)|'
        r'wir (?:fertigen|produzieren|entwickeln) (?:sensoren|maschinen|roboter)|'
        r'roboterhersteller|automatisierungstechnik|unfallinstandsetzung|industrial automation systems',
        r'frässpindeln|komponenten|sensoren|maschinen|pcb-lösungen|spindelservice|manufacturing|fertigung'),
    'Construction': (
        r'bauwerks-instandsetzung|bauunternehmen|bauleistungen|hochbau|tiefbau|construction contractor|'
        r'building construction|we build (?:bridges|roads|houses)|wir bauen (?:straßen|brücken|häuser)',
        r'modernes bauen|bahntechnik|gussasphalt|baustellen|sanierung'),
    'Food & agriculture': (
        r'sektherstellung|braukunst|brauerei|weingut|getränkehersteller|food processing|'
        r'landwirtschaftlicher betrieb|dairy products|bäckerei|molkerei',
        r'getränke|lebensmittelproduktion|nahrungsmittel|agricultural products'),
    'Research & education': (
        r'wir (?:unterrichten|erforschen)|forschungsstelle|forschungsinstitut|wissenschaftliche kommission|'
        r'meisterlehrgänge|weiterbildungen|voksenundervisning|we (?:teach|conduct research)|'
        r'study programmes|degree programs|international school|research institute|vocational training provider',
        r'lehrgänge|ausbildungsangebote|unterricht|fachrichtung|lernangebot|lernform|prüfungs\w*|studium|courses'),
    'Commerce': (
        r'möbelhaus|einzelhandel|großhandel|onlineshop|online shop|online store|retail stores|'
        r'wholesale trade|versandhandel|we sell (?:goods|furniture)',
        r'sortiment|warenkorb|küchenplanung|kundenkarte|einkaufswagen|checkout'),
    'Media & telecom': (
        r'telekommunikationsanbieter|internet service provider|telecommunications services|'
        r'publishing house|verlagshaus|zeitungsverlag|rundfunkanstalt',
        r'glasfasertarife|breitband|telefonie|redaktion|medienproduktion'),
    'Professional services': (
        r'wir beraten|we advise|unternehmensberatung|steuerberatung|rechtsanwaltskanzlei|'
        r'management consulting|business consulting|auditing services|consultancy services',
        r'prozessoptimierung|beratung|consulting|reorganisation|consultancy'),
    'Environment & materials': (
        r'chemikalien|oberflächenbehandlung\w*|glasuren und engoben|naturschutz|'
        r'abfallentsorgung|recycling services|chemical products|industrial chemicals|biodiversity conservation',
        r'kunststoffe|spezialchemie|recycling|beschichtungen|ackerwildkräutern|abfallwirtschaft'),
    'Hospitality': (
        r'hotelbuchung|hotelzimmer|hotel reservations|zimmer buchen|book a room|hotel accommodation|'
        r'hotelbetrieb|übernachtungen|we operate hotels',
        r'hotels|gruppenbuchung|geschäftsreisen|hotel services|übernachtung'),
    'Holding & management': (
        r'beteiligungsgesellschaft|beteiligungsstruktur|holding company|we (?:own|manage) subsidiaries|'
        r'unternehmenskauf|verwaltung von beteiligungen',
        r'holding|konzernstruktur|unsere töchter|akquisitionsfokus|portfolio companies'),
    'Social services': (
        r'sozialberatung|soziale arbeit|altenpflege|seniorenhilfe|wohnungslosenhilfe|'
        r'armutsbekämpfung|hilfe für kinder|jugendhilfe|social work|elder care|homeless support|food bank',
        r'altersarmut|lebensmittelspende|sozialarbeit|bahnhofsmission|freiwilligendienste'),
    'Advocacy & civic action': (
        r'chancengerechtigkeit|wir machen uns stark für|fight against corruption|injustice of corruption|'
        r'civil rights advocacy|we advocate|menschenrechtsarbeit|bürgerinitiative',
        r'unsere initiativen|advocacy|menschenrechte|politische arbeit|campaigns'),
    'Professional representation': (
        r'interessen[s]?vertretung|tarifverhandlungen|wir vertreten|we represent|collective bargaining|'
        r'arbeitgeberverband|berufsverband|branchenvertretung',
        r'mitgliedsunternehmen|mitgliedschaft|fachgremien|landesverbände|tarifrecht|branchenförderung|our members'),
    'Public administration': (
        r'bürgeramt|einwohnermeldeamt|kommunalverwaltung|gemeindeverwaltung|stadtverwaltung|'
        r'municipal administration|citizen services|rathaus',
        r'kommunal\w*wahl|bundestagswahl|gemeinderat|ortsplan|wahlbüro'),
    'Culture & heritage': (
        r'museumsinsel|museum|konzerte|eröffnungskonzert|orchester|kulturveranstaltungen|'
        r'performing arts|art gallery|theatre performances|denkmalpflege',
        r'archiv|übersetzerpreis|ausstellungen|konzertprogramm|musikalische leitung'),
    'Sports & recreation': (
        r'sportverein|sportkurse|trainingsbetrieb|sports club|we coach|fitnessstudio',
        r'faustball|bundesliga|turniere|trainingszeiten|sports training'),
    'Philanthropy & grants': (
        r'grant recipients|we award grants|grant funding|wir fördern projekte|stipendienvergabe|'
        r'förderantrag|förderarbeit|stiftungsförderung',
        r'spenden|fördermöglichkeiten|förderpartner|förderprojekte|stipendium|forschungspreis|sponsoren|funding portfolio'),
    'Emergency & rescue services': (
        r'rettungshundeeinsätze|rettungsdienst|search and rescue|disaster search|katastrophenschutz|wasserrettung',
        r'mantrailing|avalanche search|rettungshunde|einsatzstaffel'),
}

# An organizational role can coexist with a legal form, e.g. a hospital GmbH.
FORMS = {
    'Cooperative': r'\be\.?\s*g\.?$|genossenschaft\b|\bcooperative\b',
    'Association': r'\be\.?\s*v\.?($|\s)|\bverein\b|eingetragener verein|\bassociation\b',
    'Foundation': r'stiftung\b|\bfoundation\b',
    'Public body': r'^(?:gemeinde|landkreis|stadt|municipality of)\s|\b(?:anstalt|körperschaft) des öffentlichen rechts\b|\baö[rR]\b',
    'Partnership': r'\bgbr\b|partg\b|partnerschaftsgesellschaft|gesellschaft bürgerlichen rechts',
    'Sole trader': r'\be\.k\.',
    'Mutual insurer': r'versicherungsverein auf gegenseitigkeit',
    'Company': r'\b(?:g?gmbh|g?ag|kg|se|ohg|ug|ltd|inc|kgaa|aktiengesellschaft)\b',
}
ROLES = {
    'Professional association': r'\b(?:bundesverband|arbeitgeberverband|berufsverband|handelsverband|'
                                r'industry association|trade association|bar association)|anwaltverein\b',
    'Educational institution': r'\b(?:fachschule|universität|hochschule|international school|technical college|university)\b',
    'Healthcare institution': r'\b(?:klinikum|krankenhaus|klinik|hospital|arztpraxis)\b',
    'Nonprofit signal': r'\b(?:ggmbh|gag|gemeinnützig\w*|non[- ]?profit)\b',
}

OUTSIDE = (r'we (?:operate a church|conduct worship|operate a funeral home|operate a casino)|'
           r'wir feiern gottesdienste|gottesdienstzeiten|seelsorge und gottesdienste|'
           r'bestattungsunternehmen|bestattungsinstitut|funeral services|spielbankbetrieb')
DIMENSIONS = {
    'business_model': {'B2B':r'b2b', 'B2C':r'b2c', 'Subscription':r'subscription|abonnement',
                       'SaaS':r'saas|software as a service', 'Wholesale':r'großhandel|wholesale'},
    'technical_capabilities': {'Automation':r'automatisierung\w*|automation', 'Robotics':r'robotics|robotik|roboter\w*',
        'Embedded systems':r'embedded systems?|firmware', 'AI & ML':r'machine learning|künstliche intelligenz|artificial intelligence',
        'Computer vision':r'computer vision|bildverarbeitung', 'Control systems':r'steuerungstechnik|regelungstechnik'},
}
STATUSES = ('classified','ambiguous','insufficient_evidence','outside_taxonomy')


def pattern(s):
    return re.compile(r'(?<!\w)(?:'+s+r')(?!\w)',re.I)


RULES = {label:tuple(pattern(p) for p in pair) for label,pair in ACTIVITIES.items()}
TAGS = {dim:{label:pattern(p) for label,p in terms.items()} for dim,terms in DIMENSIONS.items()}
