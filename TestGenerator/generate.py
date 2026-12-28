"""Render exclusively from layout geometry and a closed vocabulary of test values."""
from functools import lru_cache
from io import BytesIO
import json
import random
import secrets
from zipfile import ZipFile, ZIP_STORED

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont, ImageFilter

LABELS = {
    'h_number': '№', 'h_item': 'Наименование', 'h_unit': 'Ед.', 'h_model': 'Код',
    'h_qty': 'Кол-во', 'h_price': 'Цена', 'h_sum': 'Сумма',
    'title': 'Тестовый документ № 042', 'date': '17.04.2026',
    'offer': 'КОММЕРЧЕСКОЕ ПРЕДЛОЖЕНИЕ № 042', 'receipt': 'КАССОВЫЙ ЧЕК · УЧЕБНЫЙ ОБРАЗЕЦ',
    'invoice': 'Счёт на оплату № 042', 'contract': 'ДОГОВОР ПОСТАВКИ № 042',
    'buyer': 'Заказчик · Демо Бета', 'bank': 'ИНН 0000000000  КПП 000000000',
    'person': 'Тестов Т. Т.', 'address': 'г. Пример, ул. Тестовая, 10',
    'contact': 'demo@example.invalid', 'tax': 'Без НДС', 'logo': 'ДЕМО',
}
PRODUCTS = ('Кран шаровой', 'Профиль стальной', 'Затвор дисковый', 'Хомут', 'Кабель',
            'Вентиль', 'Муфта', 'Переходник', 'Угольник', 'Датчик давления')
FILLERS = ('Срок поставки по заявке', 'Самовывоз', 'Только для теста', 'Условия согласованы',
           'Склад № 2', 'Срок действия 10 дней', 'Заявка на поставку', 'Тестовые данные')


@lru_cache(maxsize=160)
def font(size, bold):
    return ImageFont.truetype('arialbd.ttf' if bold else 'arial.ttf', size)


def fit(draw, box, value, bold=False, ink='#242931'):
    x, y, right, bottom = box
    height = min(100, max(4, bottom-y))
    width = max(4, right-x)
    size = int(height)
    face = font(size, bold)
    size = max(4, min(size, int(size*width/max(1, face.getlength(value)))))
    draw.text((x, (y+bottom)//2), value, fill=ink, font=font(size, bold), anchor='lm')


def money(cents):
    return f'{cents//100},{cents%100:02d}'


def rows(cells):
    current = []
    for cell in sorted(cells, key=lambda c: c.box[1]+c.box[3]):
        _, y, _, b = cell.box
        mid = (y+b)/2
        if current and mid-center > max(5, (b-y)*.6):
            yield current
            current = []
        if not current:
            center = mid
        current.append(cell)
    if current:
        yield current


def generate(layout, key, page, grain):
    rng = random.Random(key + str(page))
    vendor = 'Демо · ' + random.Random(key).choice(('Ротор', 'Спектр', 'Модуль', 'Проект'))
    w, h = layout.size
    band = max(30, int(w*.036))
    image = Image.new('RGB', (w, h + band), 'white')
    draw = ImageDraw.Draw(image)
    for rule in layout.lines:
        draw.line(rule, fill='#626870', width=max(1, w//900))
    fields = {**LABELS, 'vendor': vendor}
    total = 0
    cards = []
    for line in rows(layout.cells):
        roles = {c.role for c in line}
        price = rng.randrange(5000, 149000)
        qty = rng.randint(1, 24) if 'qty' in roles else 1
        amount = price*qty
        index = len(cards) + 1
        code = f'M-{rng.randint(100, 999)}'
        product = rng.choice(PRODUCTS) + ' ' + code
        if 'item' in roles:
            if 'price' in roles or 'sum' in roles:
                total += amount
            fragment = ['Товар', 'Артикул', 'Количество', 'Ед.', 'Цена', 'Сумма']
            values = [product, code if 'model' in roles else '', str(qty) if 'qty' in roles else '',
                      'шт.' if 'unit' in roles else '', money(price) if 'price' in roles else '',
                      money(amount) if 'sum' in roles else '']
            cards.append(dict(
                name=product, vendor=vendor, topic='Проверка документа', unit=values[3],
                question='Совпадают ли данные позиции с документом?',
                note='Учебная копия. Проверьте наименование, количество и стоимость по строке.',
                date='2026-04-17', currency='RUB', vat='Без НДС', quantity=qty if 'qty' in roles else None,
                price=price/100 if 'price' in roles else None, total=amount/100 if 'sum' in roles else None,
                loc=f'стр. {page}, позиция {index}', source=f'docs/tg-{key}.pdf',
                images=[f'docs/tg-{key}-{page}.png'], filename=f'tg-{key}.pdf',
                fragment=' | '.join(fragment)+'\n'+' | '.join(values)
            ))
        data = dict(fields, number=str(index), qty=str(qty), price=money(price), sum=money(amount),
                    item=product, unit='шт.', model=code, total='Итого ' + money(total))
        ordered = sorted(line, key=lambda c:c.box[0])
        for i, cell in enumerate(ordered):
            box, role = cell.box, cell.role
            if role == 'skip':
                continue
            if role == 'stamp':
                draw.ellipse(box, outline='#2552a1', width=3)
                fit(draw, box, '  ДЕМО  ', True, '#2552a1')
                continue
            if role in ('item','price','sum','qty','model','total'):
                x, y, right, bottom = box
                stop = ordered[i+1].box[0] if i+1<len(ordered) else w
                for a,b,c,d in layout.lines:
                    if a==c and b<y<d and right<=a<stop:
                        stop = a
                box = (x,y,max(right,stop-6),bottom)
            value = data.get(role, rng.choice(FILLERS))
            if role == 'text':
                length = min(180, int(1.9*(box[2]-box[0])/max(1,box[3]-box[1])))
                while len(value)+20 < length:
                    value += '. ' + rng.choice(FILLERS)
            fit(draw, box, value, role.startswith('h_') or role in
                ('title','total','logo','contract','offer','invoice','receipt'))
    draw.rectangle((0, h, w, h+band), fill='#e6ebf3')
    fit(draw, (8, h+5, w-8, h+band-5),
        f'ТЕСТ · {vendor} · 17.04.2026 · RUB · Без НДС · стр. {page}', True, '#304665')
    if grain:
        # Only simulated imperfections. No background samples from the original.
        image = image.filter(ImageFilter.GaussianBlur(.65))
        gray = np.asarray(image.convert('L'), dtype=np.int16)
        noise = np.random.default_rng(rng.randrange(2**32)).normal(-5, 8, gray.shape).astype(np.int16)
        image = Image.fromarray(np.clip(gray + noise, 0, 255).astype(np.uint8))
        image = image.rotate(rng.uniform(-.6, .6), resample=Image.Resampling.BILINEAR,
                             expand=True, fillcolor=250)
    return image, cards


def new_key():
    return secrets.token_hex(8)


def bundle(layouts, key, grain, whole=False):
    """Rebuild the PDF using only freshly drawn pixels. Never attach input objects."""
    cards = []
    buf = BytesIO()
    with ZipFile(buf, 'w', compression=ZIP_STORED) as archive, pymupdf.open() as pdf:
        for page, layout in enumerate(layouts, 1):
            image, page_cards = generate(layout, key, page, grain)
            cards.extend(page_cards)
            png = BytesIO()
            image.save(png, format='PNG')
            archive.writestr(f'docs/tg-{key}-{page}.png', png.getvalue())
            sheet = pdf.new_page(width=image.width/2, height=image.height/2)
            sheet.insert_image(sheet.rect, stream=png.getvalue())
            if buf.tell() > 45_000_000:
                raise ValueError('Слишком большой пакет. Разделите документ или выключите имитацию скана.')
        if whole:
            cards = [dict(name='Учебный документ № 042', topic='Проверка документа',
                          question='Какие условия указаны в документе?',
                          note='Карточка на весь документ. Проверьте все страницы.',
                          loc=f'Страниц: {len(layouts)}', source=f'docs/tg-{key}.pdf',
                          images=[f'docs/tg-{key}-{i+1}.png' for i in range(len(layouts))])]
        if not cards:
            raise ValueError('Нет позиций. Отметьте хотя бы одно поле «Товар» на странице.')
        archive.writestr(f'docs/tg-{key}.pdf', pdf.tobytes(deflate=True, garbage=4))
        archive.writestr('cards.json', json.dumps(cards, ensure_ascii=False, indent=2))
    if len(buf.getbuffer()) > 100_000_000:
        raise ValueError('Пакет превышает 100 МБ. Разделите документ на части.')
    return buf.getvalue()
