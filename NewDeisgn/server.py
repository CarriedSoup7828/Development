"""Loopback-only server for the review application. No external Python packages."""
import argparse
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import socket
from pathlib import Path
from urllib.parse import unquote, urlsplit
import webbrowser

from storage import apply_import, document_path, LIMIT

ROOT = Path(__file__).resolve().parent
PUBLIC = {'fonts/geologica.ttf','fonts/jetbrainsmono.ttf',
          'index.html','app.js','site.js','style.css','site.css','cards.json',
          'Решения.xlsx','Начать.html','Инструкция.md'}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def valid_host(self):
        return self.headers.get('Host') == self.server.address

    def reply(self, status, data, mime='application/json; charset=utf-8'):
        if isinstance(data,dict):
            data = json.dumps(data, ensure_ascii=False).encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        if mime.startswith('text/html'):
            self.send_header('Content-Security-Policy',
                "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
                "style-src 'self' 'unsafe-inline'; form-action 'none'")
        if mime.startswith('image/svg'):
            self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; sandbox")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.valid_host():
            return self.reply(403,{})
        path = unquote(urlsplit(self.path).path[1:]) or 'index.html'
        if path == 'api/status':
            return self.reply(200,{'app':'vendor-list'})
        root = self.server.root
        try:
            if path in PUBLIC:
                target = root/path
            elif path.startswith('docs/'):
                target = document_path(root,path)
            else:
                return self.reply(404,{})
            data = target.read_bytes()
        except (ValueError,OSError):
            return self.reply(404,{})
        mime = {'.ttf':'font/ttf','.js':'text/javascript','.json':'application/json','.svg':'image/svg+xml',
                '.css':'text/css','.html':'text/html; charset=utf-8','.pdf':'application/pdf'}
        self.reply(200,data,mime.get(target.suffix.lower()) or mimetypes.guess_type(path)[0] or 'application/octet-stream')

    def do_POST(self):
        if (not self.valid_host() or self.headers.get('Origin')!='http://'+self.server.address
                or self.headers.get('X-Card-Import')!='1'):
            return self.reply(403,{'error':'Импорт доступен из локальной версии сайта.'})
        if self.path not in ('/api/preview','/api/save'):
            return self.reply(404,{})
        kind = self.headers.get('X-Format')
        try:
            length = int(self.headers.get('Content-Length',0))
            if not 0<length<=LIMIT or kind not in ('json','manual','zip'):
                raise ValueError('Проверьте формат и размер файла (до 100 МБ).')
            self.connection.settimeout(45)
            body = self.rfile.read(length)
            if len(body)!=length:
                raise ValueError('Данные загружены не полностью.')
            result = apply_import(self.server.root,body,kind,self.path=='/api/save')
        except (UnicodeError,json.JSONDecodeError,TypeError,RecursionError):
            return self.reply(400,{'error':'Проверьте формат данных и кодировку JSON.'})
        except ValueError as exc:
            return self.reply(400,{'error':str(exc)})
        except Exception:
            return self.reply(500,{'error':'Операция не выполнена. Проверьте базу, права записи и формат файла.'})
        self.reply(200,result)


class LocalServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR can admit a second writer on the same port.
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()


def create_server(root=ROOT,port=0):
    server = LocalServer(('127.0.0.1',port),Handler)
    server.root = root.resolve()
    server.address = f'127.0.0.1:{server.server_port}'
    return server


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--port',type=int,default=8064)
    args = parser.parse_args()
    try:
        server = create_server(port=args.port)
    except OSError:
        connection = HTTPConnection('127.0.0.1',args.port,timeout=2)
        try:
            connection.request('GET','/api/status')
            if connection.getresponse().read(100) == b'{"app": "vendor-list"}':
                url = f'http://127.0.0.1:{args.port}/'
                print(url)
                if not args.no_browser:
                    webbrowser.open(url)
                raise SystemExit(0)
        except (HTTPException,OSError):
            pass
        finally:
            connection.close()
        raise SystemExit('Port unavailable. Use python server.py --port 8065')
    with server:
        url = 'http://'+server.address+'/'
        print(url, '  Ctrl+C to stop',flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
