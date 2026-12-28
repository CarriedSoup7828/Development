"""Temporary practice site. Use a strict allowlist instead of copying any user data."""
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import sys
import tempfile
import webbrowser
import argparse

ROOT=Path(__file__).resolve().parent
SITE=ROOT.parent/'NewDeisgn'
sys.path.insert(0,str(SITE))
from server import create_server
from storage import apply_import


@contextmanager
def practice(folder):
    with tempfile.TemporaryDirectory(prefix='training-') as temp:
        dest=Path(temp).resolve()
        (dest/'docs').mkdir()
        (dest/'fonts').mkdir()
        for name in ['app.js','site.js','site.css','style.css','fonts/geologica.ttf','fonts/jetbrainsmono.ttf']:
            shutil.copyfile(SITE/name,dest/name)
        lines=(SITE/'index.html').read_text(encoding='utf8').splitlines()
        html='\n'.join(lines).replace('class="workbook" title=', 'class="workbook" hidden title=')
        html=html.replace('Ручная проверка','Учебная проверка').replace('Внутренние материалы от 18.12.2026',
                 'Учебная база · изменения удалятся после остановки сервера').replace('Ответы по исходным позициям сохраняйте в «Решения.xlsx».','')
        (dest/'index.html').write_text(html,encoding='utf8')
        db=dest/'cards.json'
        db.write_text('[]')
        for package in sorted((folder/'import').glob('S*.zip')):
            content=package.read_bytes()
            check=apply_import(dest,content,'zip',False)
            saved=apply_import(dest,content,'zip',True)
            assert saved['count']==check['count']
        cards=json.loads(db.read_bytes())
        if not cards:
            raise ValueError('Пакеты не найдены.')
        print('Training cards:',len(cards),flush=True)
        with create_server(dest) as server:
            yield server


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',nargs='?',type=Path,default=ROOT/'pilot')
    parser.add_argument('--no-browser',action='store_true')
    options=parser.parse_args()
    with practice(options.folder) as server:
        url='http://'+server.address+'/'
        print(url,'  Ctrl+C to stop. All changes are temporary.',flush=True)
        if not options.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
