"""End-to-end browser probe. Read-only, loopback, exits on success or timeout."""
import sys,threading,webbrowser,subprocess,secrets
from urllib.parse import unquote
import atlas
from engine import run

def main(browser=None):
    run('init')
    path='/probe-'+secrets.token_urlsafe(16)+'/'
    event=threading.Event()
    passed=[]
    class Probe(atlas.Handler):
        def do_POST(self):self.reply({},403)
        def do_GET(self):
            if self.path.startswith(path):
                message=unquote(self.path[len(path):])
                print(message,flush=True)
                self.reply({})
                if message.startswith(('PASS','FAIL')):
                    passed.append(message.startswith('PASS'))
                    event.set()
            else:super().do_GET()
        def reply(self,body,code=200,mime='application/json'):
            if self.path=='/app.js':
                body+=b'\n'+(atlas.ROOT/'tests/browser.js').read_bytes().replace(b'PROBE_PATH',path.encode())
            super().reply(body,code,mime)
    with atlas.ThreadingHTTPServer(('127.0.0.1',0),Probe) as server:
        url='http://127.0.0.1:'+str(server.server_port)
        print(url,flush=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        if browser:subprocess.Popen([*browser,url])
        else:webbrowser.open(url)
        event.wait(90)
        server.shutdown()
    return 0 if passed and passed[0] else 1

if __name__=='__main__': raise SystemExit(main(sys.argv[1:]))
