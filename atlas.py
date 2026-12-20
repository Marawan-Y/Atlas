"""Atlas CLI and loopback dashboard. No remote writes or external UI assets."""
import argparse,json,secrets,threading,webbrowser,traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qsl
from contextlib import closing
from engine import DATA,ROOT,run,connect,lock
import api

TOKEN=secrets.token_urlsafe(32)
class Control:
    def __init__(self):
        self.guard=threading.Lock()
        self.stop=threading.Event()
        self.active=''
        self.note='Ready'
    def launch(self,kind):
        with self.guard:
            if kind=='pause':
                self.stop.set()
                return
            if self.active:raise RuntimeError('Busy')
            if kind not in ('initial','due','retry','gaps','offline','export','all'):raise ValueError('Unknown action')
            self.stop.clear()
            self.active=kind
            self.note='Working'
            threading.Thread(target=self.worker,args=(kind,),daemon=False).start()
    def worker(self,kind):
        try:
            if kind=='export':
                with lock(DATA),closing(connect(DATA/'atlas.db')) as db:api.export(db)
                self.note='Saved to output/'
            else:
                self.note='Finished' if run(kind,self.stop) else 'Paused or source issues • see events'
        except Exception as e:
            self.note=str(e)
            traceback.print_exc()
        finally:self.active=''
control=Control()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,body,code=200,mime='application/json'):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)
    def allowed(self):
        return self.headers.get('Host')=='127.0.0.1:'+str(self.server.server_port)
    def do_POST(self):
        if not self.allowed() or self.headers.get('X-Atlas')!=TOKEN or not self.path.startswith('/control/'):
            return self.reply({},403)
        try:control.launch(self.path[9:])
        except (ValueError,RuntimeError) as e:return self.reply({'error':str(e)},409)
        self.reply({'accepted':True},202)
    def do_GET(self):
        if not self.allowed():return self.reply({},403)
        parts=urlsplit(self.path)
        q=dict(parse_qsl(parts.query,keep_blank_values=True))
        path=parts.path
        assets={'/':'index.html','/app.js':'app.js','/style.css':'style.css','/map.json':'map.json'}
        if path in assets:
            file=ROOT/'web'/assets[path]
            return self.reply(file.read_bytes().replace(b'__TOKEN__',TOKEN.encode()),200,
                {'.js':'text/javascript','.css':'text/css','.html':'text/html','.json':'application/json'}[file.suffix])
        try:
            with closing(connect(DATA/'atlas.db')) as db:
                db.execute('pragma query_only=ON')
                db.execute('begin')
                if path=='/api/v1/summary':data=api.counts(db,q)
                elif path=='/api/v1/companies':data=api.rows(db,q)
                elif path.startswith('/api/v1/companies/'):data=api.profile(db,path.split('/')[-1])
                elif path=='/api/v1/progress':
                    data=dict(api.progress(db),active=control.active,note=control.note)
                elif path=='/api/v1/filters':
                    data={k:[r[0] for r in db.execute(f'select distinct {k} from company order by {k}')] for k in ('form','sector','state','provider','scope')}
                else:raise KeyError(path)
            self.reply(data)
        except (ValueError,OverflowError):self.reply({'error':'Bad parameter'},400)
        except KeyError:self.reply({'error':'Not found'},404)
        except (ConnectionResetError,BrokenPipeError):pass
        except Exception:
            traceback.print_exc()
            self.reply({'error':'Read failed. See terminal.'},500)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['serve','initial','offline','due','retry','gaps','all','export','init'],default='serve',nargs='?')
    parser.add_argument('--port',type=int,default=8787)
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    if args.mode not in ('serve','export'):return 0 if run(args.mode) else 2
    if args.mode=='serve' and (DATA/'atlas.db').exists():
        from registry import get
        with closing(connect(DATA/'atlas.db')) as db:
            ready=db.execute("select 1 from sqlite_master where name='meta'").fetchone() and get(db,'seeded')
        if not ready:run('init')
        else:
            from registry import bootstrap
            with closing(connect(DATA/'atlas.db')) as db:bootstrap(db)
    else:run('init')
    if args.mode=='export':
        with lock(DATA),closing(connect(DATA/'atlas.db')) as db:api.export(db)
        return 0
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        url='http://127.0.0.1:'+str(server.server_port)
        print(url,'• Ctrl+C to stop',flush=True)
        if not args.no_browser:webbrowser.open(url)
        try:server.serve_forever()
        except KeyboardInterrupt:control.stop.set()
    return 0
if __name__=='__main__':raise SystemExit(main())
