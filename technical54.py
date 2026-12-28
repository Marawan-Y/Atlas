"""Bilingual concept vocabulary. Domain hits do not imply organizational ownership."""
import re
import unicodedata

# Mixed-case short tokens can be ordinary words. Keep ambiguous abbreviations
# case sensitive and prefer specific phrases over overlapping substrings.
DOMAINS = {
    'AI & machine learning': {
        'AI': r'(?-i:AI|KI)|artificial intelligence|künstlich(?:e|en|er) intelligenz',
        'Machine learning': r'machine[- ]learning|maschinell\w* lernen|(?-i:ML)(?!\s*(?:Flasche|Liter))',
        'Deep learning': r'deep[- ]learning|neural networks?|neuronale\w* netz\w*',
        'Generative AI': r'gen[- ]?ai|generativ\w* (?:ai|ki)|large language models?|(?-i:LLMs?)|sprachmodelle?',
        'NLP': r'natural language processing|sprachverarbeitung|(?-i:NLP)',
        'PyTorch': r'pytorch', 'TensorFlow': r'tensorflow', 'LangChain': r'langchain',
    },
    'Data engineering & analytics': {
        'Data engineering': r'data[- ]engineer\w*|data[- ]pipelines?|datenpipelines?|datenintegration|(?-i:ETL|ELT)',
        'Data platforms': r'data[- ](?:warehouse\w*|lakes?|lakehouse)|datenbank\w*|databases?',
        'Analytics': r'data[- ](?:analytics|analys\w*|scien\w*)|datenanalys\w*|business intelligence',
        'SQL': r'sql(?:server)?', 'PostgreSQL': r'postgres(?:ql)?', 'MySQL': r'mysql',
        'Snowflake': r'(?-i:Snowflake)', 'Kafka': r'apache kafka', 'Spark': r'apache spark',
        'Power BI': r'power ?bi', 'Databricks': r'databricks',
    },
    'Software engineering': {
        'Software engineering': r'software[- ]?(?:entwick\w*|engineer\w*|develop\w*|programmier\w*|architekt\w*)|'
                                r'software as a service|saas|'
                                r'(?:front[- ]?end|back[- ]?end|full[- ]?stack)[- ]?(?:entwick\w*|develop\w*|engineer\w*)',
        'Python': r'python(?:3)?', 'C++': r'c\+\+(?:11|14|17|20|23)?', 'C#': r'c#',
        'Java': r'java', 'JavaScript': r'javascript', 'TypeScript': r'typescript', '.NET': r'\.net',
        'Web APIs': r'rest(?:ful)?[- ]?apis?|graphql|fastapi', 'Microservices': r'microservices?',
        'Rust': r'(?-i:Rust)(?= (?:programming|developer|engineer|entwickl\w*|software))|rust-lang',
    },
    'Robotics': {
        'Robotics': r'robots?|robotics?|robotik\w*|roboter\w*|cobots?|industrial robots?',
        'Mobile robots': r'autonomous mobile robots?|fahrerlose\w* transpor\w*|automated guided vehicles?|(?-i:AGVs?|AMRs?)',
        'ROS': r'robot operating system|(?-i:ROS)(?:[- ]?2| noetic)?',
        'LiDAR': r'lidar',
    },
    'Industrial automation': {
        'Automation': r'industrial automation|automation|automatisierung(?:stechnik|ssystem\w*|slösung\w*)?|'
                      r'prozessautomatisierung|fabrikautomation|regelungstechnik|steuerungstechnik|control systems?',
        'PLC': r'(?-i:PLC|SPS)s?|speicherprogrammierbare\w* steuerung\w*',
        'SCADA': r'scada', 'TIA Portal': r'tia[- ]portal', 'Siemens SIMATIC': r'simatic',
        'MES': r'manufacturing execution systems?|(?-i:MES)', 'OPC UA': r'opc[- ]?ua',
    },
    'Embedded systems': {
        'Embedded': r'embedded(?:[- ](?:systems?|software|engineer\w*))?|eingebettete\w* system\w*',
        'Firmware': r'firmware\w*', 'Microcontrollers': r'mi[ck]ro[ck]ontroller\w*|stm32\w*|(?-i:MCUs?)',
        'RTOS': r'(?:free)?rtos|echtzeitbetriebssystem\w*', 'FPGA': r'fpgas?',
        'AUTOSAR': r'autosar', 'CAN bus': r'can[- ]?bus',
    },
    'Computer vision': {
        'Computer vision': r'computer[- ]vision|machine vision|bildverarbeitung\w*|bilderkennung|image (?:processing|recognition)',
        'Visual inspection': r'automated visual inspection|automatische\w* sichtprüfung|object detection|objekterkennung',
        'OpenCV': r'opencv',
    },
    'Electrical engineering': {
        'Electronics': r'electronics engineering|elektronikentwick\w*|elektrotechnik\w*|electrical engineer\w*',
        'Power electronics': r'leistungselektronik\w*|power electronics',
        'PCB': r'leiterplatten\w*|printed circuit boards?|(?-i:PCBs?)',
        'Sensors': r'sensors?|sensoren|sensorik\w*|sensortechnik\w*',
    },
    'Mechanical engineering': {
        'Mechanical design': r'maschinenbau\w*|mechanical (?:design|engineer\w*)|konstruktionsingenieur\w*',
        'CAD': r'(?-i:CAD)|computer[- ]aided design|solidworks|autocad|catia',
        'CNC': r'cnc|zerspanung\w*', 'Additive manufacturing': r'3d[- ](?:druck\w*|printing)|additive fertigung|additive manufacturing',
        'Manufacturing engineering': r'fertigungstechnik\w*|produktionstechnik\w*|manufacturing engineer\w*',
    },
    'Cloud & infrastructure': {
        'Cloud': r'cloud(?:[- ]?(?:computing|infrastruktur|infrastructure|engineer\w*|plattform\w*|services?))?',
        'AWS': r'amazon web services|(?-i:AWS)', 'Azure': r'(?:microsoft )?azure',
        'Google Cloud': r'google cloud|(?-i:GCP)', 'Docker': r'docker', 'Kubernetes': r'kubernetes|k8s',
        'DevOps': r'devops|ci/cd|terraform', 'IT security': r'cyber[- ]?security|it[- ]sicherheit|informationssicherheit',
    },
    'Digitalization & IoT': {
        'IoT': r'internet (?:of things|der dinge)|i?iot', 'MQTT': r'mqtt',
        'Digital twin': r'digital twins?|digitale\w* zwilling\w*',
        'Industry 4.0': r'industr(?:y|ie) 4[.,]0', 'ERP': r'(?-i:ERP|SAP)|enterprise resource planning',
        'Digital transformation': r'digital transformation|digitale transformation|digitalisierung(?:sprojekte?)?',
    },
    'Research & development': {
        'R&D': r'research (?:&|and) development|forschung (?:&|und) entwicklung|(?-i:R&D|F&E)|forschungsabteilung\w*',
        'Prototyping': r'prototyping|prototypenbau|rapid prototyping',
        'Simulation': r'(?:numerical|engineering|multiphysics) simulation|simulations(?:technik|ingenieur\w*)|'
                      r'finite element\w*|matlab|simulink|ansys',
    }
}
LEVELS = {
    'mention': 'Term only or context too weak for attribution',
    'product': 'Explicit product or service offered',
    'operational': 'Explicit use in operations',
    'internal': 'Internal team or development described',
    'role_link': 'Dated career link only',
    'historical_role': 'Dated listing on a supported board',
}
SCOPED = ('product', 'operational', 'internal')
RULES = [(domain, term, re.compile(r'(?<![\w+#])(?:' + expr + r')(?![\w+#])', re.I))
         for domain, terms in DOMAINS.items() for term, expr in terms.items()]


def normalize(text):
    return ' '.join(unicodedata.normalize('NFKC', text).translate(
        str.maketrans('‐‑‒–—', '-----')).split())


def concepts(text):
    hits = [(m.start(), m.end(), domain, term) for domain, term, rule in RULES
            for m in rule.finditer(text)]
    # Keep the action outside the match and preserve nested AI/embedded terms.
    for m in re.finditer(r'\bsoftware\b', text, re.I):
        if re.search(r'\b(?:develop|build|entwickeln|programmieren) (?:\w+ ){0,2}$',
                     text[:m.start()], re.I):
            hits.append((m.start(), m.end(), 'Software engineering', 'Software engineering'))
    end = 0
    for hit in sorted(hits, key=lambda x: (x[0], -x[1])):
        if hit[0] >= end:
            yield hit
            end = hit[1]
