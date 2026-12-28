"""Optional local browser test. Uses Playwright and installed Chrome, with a throwaway store."""
from pathlib import Path
import json
import shutil
import sys
import tempfile
import threading
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT/'NewDeisgn'
sys.path.insert(0,str(SITE))
from server import create_server

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    base = Path(tmp)
    for name in ('app.js','index.html','site.js','site.css','style.css'):
        shutil.copyfile(SITE/name,base/name)
    (base/'fonts').mkdir()
    for name in ('geologica.ttf','jetbrainsmono.ttf'):
        shutil.copyfile(SITE/'fonts'/name,base/'fonts'/name)
    (base/'docs').mkdir()
    (base/'cards.json').write_text('[]')
    server = create_server(base)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    browser = pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
    context = browser.new_context(viewport={'width':1440,'height':1024})
    url = 'http://'+server.address+'/'
    outgoing = []
    def intercepted(route):
        if route.request.url.startswith(url):
            return route.continue_()
        outgoing.append(route.request.url)
        return route.fulfill(status=200,content_type='text/plain',body='test')
    context.route('**/*', intercepted)
    page = context.new_page()
    page.set_default_timeout(6000)
    errors = []
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.on('console',lambda msg: print('console:', msg.text) if msg.type=='error' else None)
    page.goto(url)
    expect(page.locator('#count')).to_have_text('0 из 0')
    page.locator('a[href="#add"]').click()
    page.locator('#import').set_input_files(ROOT/'TestGenerator'/'example.zip')
    expect(page.locator('#result h2')).to_contain_text('5')
    assert (base/'cards.json').read_text()=='[]'
    page.locator('#result .main').click()
    expect(page.locator('#code')).to_have_text('P001')
    expect(page.locator('#picture img')).to_be_visible()
    page.locator('#zoom').click()
    expect(page.locator('#zoom')).to_have_text('По ширине')
    page.locator('#next').click()
    expect(page.locator('#code')).to_have_text('P002')
    page.keyboard.press('ArrowLeft')
    expect(page.locator('#code')).to_have_text('P001')
    page.locator('#search').fill('р005')
    expect(page.locator('#code')).to_have_text('P005')
    page.locator('#clear').click()
    page.locator('a[href="#add"]').click()
    page.locator('#import').set_input_files(ROOT/'TestGenerator'/'example.zip')
    expect(page.locator('#result')).to_contain_text('уже загружен')
    page.locator('#import').set_input_files({'name':'test.json','mimeType':'application/json',
                                             'buffer':b'[{"name":"<i>Text</i>","vendor":"+Demo","topic":"-Case"}]'})
    page.locator('#result .main').click()
    expect(page.locator('#code')).to_have_text('P006')
    expect(page.locator('#draft h1')).to_have_text('<i>Text</i>')
    expect(page.locator('#draft i')).to_have_count(0)
    page.locator('a[href="#online"]').click()
    page.locator('[name="term"]').fill('Public valve')
    page.locator('[name="format"]').select_option('pdf')
    assert not outgoing
    with context.expect_page() as new_tab:
        page.locator('#query button').click()
    new_tab.value.wait_for_load_state()
    query = urlsplit(outgoing[0])
    assert query.hostname=='yandex.ru' and parse_qs(query.query)['text']==['Public valve "коммерческое предложение" mime:pdf']
    new_tab.value.close()
    page.locator('[name="url"]').fill('https://example.invalid/file.pdf')
    page.locator('#found button').click()
    expect(page.locator('[name="name"]')).to_have_value('Public valve')
    page.locator('[name="price"]').fill('15.75')
    page.locator('[name="quantity"]').fill('2')
    page.locator('#document').set_input_files(ROOT/'TestGenerator'/'sample-0.png')
    page.locator('#manual button.main').click()
    page.locator('#result .main').click()
    expect(page.locator('#code')).to_have_text('P007')
    expect(page.locator('#draft')).to_contain_text('31,5')
    expect(page.locator('#appendix')).to_be_visible()
    with page.expect_download() as downloaded:
        page.locator('#appendix').click()
    csv_text = downloaded.value.path().read_text(encoding='utf-8-sig')
    assert "'+Demo" in csv_text and "'-Case" in csv_text
    assert len(json.loads((base/'cards.json').read_bytes()))==7
    for width in [1440,1024,390]:
        page.set_viewport_size({'width':width,'height':920})
        for tab in ['add','online','review']:
            page.locator('a[href="#'+tab+'"]').click()
            assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth'), (width,tab)
    assert not errors, errors
    browser.close()
    server.shutdown()
    server.server_close()
    print('OK: preview, save, reload, navigation, search query, attachments, 3 viewport widths')
