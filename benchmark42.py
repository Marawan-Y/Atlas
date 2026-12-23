"""Private V4.2.4 console. Launch with python benchmark42.py from the pilot worktree."""
import argparse
import json
import threading
import webbrowser

from atlas import Handler, TOKEN, ThreadingHTTPServer
from engine import lock, settings
from identity42 import Verifier
from registry import ROOT
from resolution42 import Runner, load


class Console(Handler):
    def do_GET(self):
        if not self.allowed():
            return self.reply({},403)
        if self.path in ('/','/console42.js'):
            name, mime = ('console42.html','text/html') if self.path=='/' else ('console42.js','text/javascript')
            return self.reply((ROOT/'web'/name).read_bytes().replace(b'__TOKEN__', TOKEN.encode()),200,mime)
        if self.path.startswith('/pending/'):
            try:
                return self.reply(self.server.runner.preview(self.path[9:]))
            except ValueError as exc:
                return self.reply(dict(error=str(exc)),400)
        if self.path=='/status':
            return self.reply(self.server.runner.status())
        if self.path=='/diagnostics.json':
            return self.reply(self.server.runner.status(full=True))
        self.reply({},404)

    def do_POST(self):
        if not self.allowed() or self.headers.get('X-Atlas') != TOKEN:
            return self.reply({},403)
        runner = self.server.runner
        try:
            if self.path=='/pause':
                runner.stop.set()
            elif self.path.startswith('/retry/'):
                runner.retry(self.path[7:])
            elif self.path.startswith('/run/'):
                length = int(self.headers.get('Content-Length',0))
                if not 0<length<=8192:
                    raise ValueError('Invalid request size')
                data = json.loads(self.rfile.read(length))
                if not isinstance(data,dict) or not isinstance(data.get('tokens'),list):
                    raise ValueError('Select candidates first')
                runner.start(self.path[5:],data['tokens'],data.get('limit'))
            elif self.path.startswith('/review/'):
                action,_,token = self.path[8:].partition('/')
                runner.annotate(token,action.replace('-',' '))
            elif self.path in ('/start/P3','/start/Redirects'):
                raise ValueError('Preview and select candidates first')
            elif self.path.startswith('/start/'):
                runner.start(self.path[7:])
            else:
                return self.reply({},404)
        except ValueError as exc:
            return self.reply(dict(error=str(exc)),409)
        self.reply(dict(accepted=True),202)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8792)
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--offline',action='store_true',help='validate and print status without serving')
    args = parser.parse_args()
    folder = ROOT/'output/v42'
    with lock(folder):
        if not args.offline:
            print('Checking the frozen pilot, registry and graph…',flush=True)
        runner = Runner(load(),folder,Verifier(settings()))
        if args.offline:
            print(json.dumps(runner.status(),indent=2))
            return
        with ThreadingHTTPServer(('127.0.0.1',args.port),Console) as server:
            server.runner = runner
            url = f'http://127.0.0.1:{server.server_port}/'
            print(url,flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                runner.stop.set()
                if runner.thread:
                    runner.thread.join()


if __name__=='__main__':
    main()
