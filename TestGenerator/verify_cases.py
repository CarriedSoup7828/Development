"""Run the pilot against the site's real import logic and independent auto-layout."""
from collections import Counter
from pathlib import Path
import json
from threading import Thread
from zipfile import ZipFile
import xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright,expect
from generate import generate
from layout import read_document
from practice import ROOT, practice, apply_import

pilot=ROOT/'pilot'
answers=json.loads((pilot/'answers.json').read_text(encoding='utf8'))
counts=Counter(row['source'] for row in answers)
with practice(pilot) as server:
    db=server.root/'cards.json'
    cards=json.loads(db.read_bytes())
    assert len(cards)==len(answers)
    assert len(set(c['j'] for c in cards))==len(counts)
    for row,answer in zip(cards,answers):
        assert row['loc']==answer['id']
        assert all(row[k]==v for k,v in answer['draft'].items())
        assert all((server.root/name).exists() for name in [row['source']]+row['images'])
    try:
        apply_import(server.root,(pilot/'import'/'S01.zip').read_bytes(),'zip',True)
    except ValueError as exc:
        assert 'уже загружен' in str(exc)
    else:
        raise AssertionError('Duplicate package accepted')
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.set_default_timeout(4500)
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto('http://'+server.address+'/')
        for index,card in enumerate(cards):
            expect(page.locator('#code')).to_have_text(card['num'])
            expect(page.locator('#picture img')).to_have_count(len(card['images']))
            for image in page.locator('#picture img').all():
                image.evaluate("el=>el.decode()")
            if index+1<len(cards):
                page.locator('#next').click()
        page.reload()
        page.locator('#search').fill('S16.6')
        expect(page.locator('#count')).to_have_text('1 из 1')
        assert not errors,errors
        browser.close()
    server.shutdown()
for pat in ('*.xlsx','*.docx'):
    for name in (pilot/'sources').glob(pat):
        with ZipFile(name) as doc:
            assert doc.testzip() is None
            for member in doc.namelist():
                if member.endswith('.xml'):
                    ET.fromstring(doc.read(member))

report=['# Автоматическая разметка учебных PDF','',
        'В эталоне указано число карточек для проверки. Дочерняя строка комплекта не всегда требует отдельной карточки. Авторазметка показывает, сколько товарных строк TestGenerator сгенерировал без ручных исправлений. Последняя графа показывает, сколько из них получили роль цены. Это не проверка точности чисел.','',
        '|Источник|Чтение|Эталон|Авторазметка|С полем цены|','|---|---|---:|---:|---:|']
matches=total=prices=0
for file,target in counts.items():
    auto=[]
    modes=set()
    for index,(page,_) in enumerate(read_document(pilot/'sources'/file),1):
        auto.extend(generate(page,'1',index,False)[1])
        modes.add('OCR' if page.scanned else 'текст')
    assigned=sum(row['price'] is not None for row in auto)
    matches+=int(target==len(auto))
    prices+=assigned
    total+=len(auto)
    report.append(f"|{file}|{', '.join(sorted(modes))}|{target}|{len(auto)}|{assigned}|")
report+=['',f'Ожидается {len(answers)} карточек. Автоматически сформировано {total}, из них с полем цены — {prices}. Число строк совпало для {matches} из {len(counts)} документов. Совпадение количества не означает совпадения полей.',
         '',f'Отдельный тест импорта готовых ZIP прошёл. Сохранено и просмотрено в браузере {len(cards)} карточек из {len(counts)} пакетов. Временная база удалена.']
(pilot/'benchmark.md').write_text('\n'.join(report),encoding='utf8')
print(report[-3],report[-1])
