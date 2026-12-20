import json,network
SITE='https://demo.example/'
BOARD='https://jobs.ashbyhq.com/demo'
FEED='https://api.ashbyhq.com/posting-api/job-board/demo'
HOME="""<h1>We build industrial robots</h1><a href="/impressum">Impressum</a>
<a href="/products">Products</a><a href="/projects">Projects</a>
<a href="/team">Team</a><a href="/career">Careers</a>"""
IMPRINT='Demo Robotics GmbH • D-93047 Regensburg'
PAGES={SITE:HOME,SITE+'impressum':IMPRINT,SITE+'products':'Python ROS 2 warehouse robot. We operate in 4 countries. B2B.',
 SITE+'projects':'Autonomous fleet optimization in German logistics.',
 SITE+'team':'Meet our engineering team in Regensburg.',
 SITE+'career':'careers@demo.example <a href="'+BOARD+'">Open jobs</a>',
 FEED:json.dumps({'jobs':[{'title':'Junior Robotics Engineer','jobUrl':BOARD+'/one','descriptionPlain':'English required, MQTT'}]})}

class Mock:
    def __init__(self,pages=None):
        self.pages=PAGES if pages is None else pages
        self.calls=[]
    def get(self,url,*args,**kwargs):
        self.calls.append(url)
        if url not in self.pages:raise network.Unavailable('HTTP 503')
        return self.pages[url].encode(),url

def add(db,key='DEMO',site=SITE,status='active'):
    with db:
        db.execute("""insert into company(lei,uuid,name,namekey,search,city,state,postcode,status,website,reg_no,board,board_basis,site_basis,industry,sector,scope,parent_country)
            values(?,?,'Demo Robotics GmbH','demo robotics gmbh','demo robotics gmbh','Regensburg','Bayern','93047',?,?,'HRB 33','','','snapshot','','Robotics & automation','Unknown','')""",(key,'uid'+key,status,site))

