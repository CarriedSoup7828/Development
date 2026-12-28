"""Local card imports. Only validated records and fixed document formats are written."""
import base64
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
from tempfile import NamedTemporaryFile
from threading import Lock
from urllib.parse import urlsplit
from zipfile import ZipFile, BadZipFile, ZIP_STORED, ZIP_DEFLATED

LIMIT = 100_000_000
LOCK = Lock()
TG_FILE = re.compile(r'docs/tg-[0-9a-f]{16}(?:\.pdf|-[1-9][0-9]?\.png)')
SIGNATURES = {'pdf': b'%PDF-', 'png': b'\x89PNG\r\n\x1a\n', 'jpg': b'\xff\xd8\xff'}
TEXT = ('topic','name','vendor','question','note','unit','currency','date','delivery',
        'vat','specs','proposed','fragment','filename','loc')


def text(value, length=5000):
    if value is None:
        return ''
    if not isinstance(value, str) or len(value)>length or '\0' in value:
        raise ValueError('Некорректное текстовое поле.')
    value.encode('utf8')
    return value.strip()


def amount(value):
    if value is None or value == '':
        return None
    try:
        num = Decimal(str(value).replace(',', '.').replace(' ', '').replace('\xa0',''))
    except InvalidOperation:
        raise ValueError('Некорректное число.')
    if not num.is_finite() or num<0 or num>10**13 or num.as_tuple().exponent < -10:
        raise ValueError('Число вне допустимого диапазона.')
    return float(num)


def document_path(root, name):
    name = text(name, 300)
    if (not name.startswith('docs/') or not re.fullmatch(r'[\w./ ()-]+', name)
            or any(part in ('', '.', '..') or part.endswith(('.', ' ')) for part in name.split('/'))
            or Path(name).suffix.lower() not in ('.pdf','.png','.jpg','.jpeg','.webp','.svg')):
        raise ValueError('Для документа нужен локальный путь docs/… к PDF или изображению.')
    target = (root/name).resolve()
    if not target.is_relative_to(root/'docs'):
        raise ValueError('Документ вне папки docs.')
    return target


def read_json(raw):
    if len(raw)>12_000_000:
        raise ValueError('JSON больше 12 МБ.')
    try:
        return json.loads(raw.decode('utf-8-sig'))
    except (ValueError, RecursionError):
        raise ValueError('Некорректный JSON. Проверьте формат и кодировку UTF-8.')


def verify_file(ext, content):
    if ext not in SIGNATURES or not content.startswith(SIGNATURES[ext]):
        raise ValueError('Ожидается PDF, PNG или JPEG соответствующего формата.')


def unpack(body, kind):
    assets = {}
    if kind=='zip':
        try:
            with ZipFile(BytesIO(body)) as archive:
                entries = archive.infolist()
                if (len(entries)>32 or len(set(archive.namelist())) != len(entries)
                        or sum(e.file_size for e in entries)>LIMIT
                        or 'cards.json' not in archive.namelist()):
                    raise ValueError('Нужен пакет TestGenerator до 100 МБ.')
                for e in entries:
                    if e.flag_bits & 1 or e.compress_type not in (ZIP_DEFLATED, ZIP_STORED):
                        raise ValueError('Зашифрованный или неподдерживаемый архив.')
                    if e.filename=='cards.json':
                        continue
                    if not TG_FILE.fullmatch(e.filename):
                        raise ValueError('Неизвестный файл в пакете TestGenerator.')
                    blob = archive.read(e)
                    verify_file(e.filename.split('.')[-1], blob)
                    assets[e.filename] = blob
                rows = read_json(archive.read('cards.json'))
                sources = [name for name in assets if name.endswith('.pdf')]
                if len(sources)!=1 or not all(k.startswith(sources[0][:-4]) for k in assets):
                    raise ValueError('В пакете нужен один PDF с соответствующими страницами.')
        except (BadZipFile, OSError, EOFError, RuntimeError):
            raise ValueError('Повреждённый ZIP.')
    elif kind=='manual':
        payload = json.loads(body.decode('utf-8'))
        if not isinstance(payload, dict) or not isinstance(payload.get('row'),dict):
            raise ValueError('Неверный формат карточки.')
        row = payload['row']
        if payload.get('blob'):
            ext = text(payload.get('ext')).lower()
            if ext=='jpeg':
                ext = 'jpg'
            data = base64.b64decode(payload['blob'], validate=True)
            if len(data)>20_000_000:
                raise ValueError('Документ больше 20 МБ.')
            verify_file(ext,data)
            name = 'docs/file-'+secrets.token_hex(10)+'.'+ext
            assets[name] = data
            row.update(source=name, images=[] if ext=='pdf' else [name], filename=Path(name).name)
        rows = [row]
    else:
        rows = read_json(body)
        if isinstance(rows, dict):
            rows = [rows]
    if not isinstance(rows, list) or not 1<=len(rows)<=2000:
        raise ValueError('Нужна карточка или массив из 1–2000 карточек.')
    return rows, assets


def normalize(root, row, assets, kind):
    if not isinstance(row,dict):
        raise ValueError('Ожидается объект карточки.')
    item = {k:text(row.get(k), 50000 if k=='fragment' else 5000) for k in TEXT}
    if not item['name']:
        raise ValueError('Укажите наименование товара.')
    if item['date']:
        try:
            item['date'] = date.fromisoformat(item['date']).isoformat()
        except ValueError:
            raise ValueError('Дата должна иметь формат ГГГГ-ММ-ДД.')
    item['topic'] = item['topic'] or 'Проверка документа'
    item['question'] = item['question'] or 'Соответствуют ли данные позиции документу?'
    for key in ('price','quantity','total'):
        item[key] = amount(row.get(key))
    if kind=='manual' and item['total'] is None and None not in (item['price'],item['quantity']):
        product = Decimal(str(item['price']))*Decimal(str(item['quantity']))
        if product>10**13:
            raise ValueError('Сумма строки слишком велика.')
        item['total'] = float(product.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))

    def local(value):
        name = text(value, 300)
        if name:
            path = document_path(root,name)
            if name not in assets and (kind=='zip' or not path.is_file()):
                raise ValueError('Отсутствует документ. Проверьте docs или импортируйте ZIP.')
        return name

    item['source'] = local(row.get('source'))
    item['extra'] = local(row.get('extra'))
    images = row.get('images', [])
    if not isinstance(images,list) or len(images)>100:
        raise ValueError('Поле images должно быть массивом путей.')
    item['images'] = [local(img) for img in images]
    if any(not path or path.lower().endswith('.pdf') for path in item['images']):
        raise ValueError('Для предпросмотра нужны изображения.')
    if kind=='zip' and (not item['source'].endswith('.pdf') or not item['images']):
        raise ValueError('У позиции нет документа или страницы.')
    if not item['source'] and item['images']:
        item['source'] = item['images'][0]
    if item['source'] and not item['filename']:
        item['filename'] = Path(item['source']).name
    item['web'] = []
    links = row.get('web',[])
    if not isinstance(links,list) or len(links)>20:
        raise ValueError('Поле web должно быть массивом ссылок.')
    for link in links:
        if not isinstance(link,dict):
            raise ValueError('Некорректная ссылка.')
        href = text(link.get('url'),2000)
        if not href.startswith('docs/'):
            parsed = urlsplit(href)
            if parsed.scheme!='https' or not parsed.hostname or parsed.username or '\\' in href:
                raise ValueError('Для внешних ссылок требуется HTTPS.')
        else:
            local(href)
        item['web'].append({'title':text(link.get('title')) or 'Открыть источник','url':href})
    return item


def prepare(root, rows, existing, assets, kind):
    if any(document_path(root, path).exists() for path in assets):
        raise ValueError('Пакет уже загружен или файл с таким именем существует.')
    used = {str(c['num']).upper() for c in existing}
    groups = {c['source']:c.get('j') for c in existing if c.get('source')}
    n = max((int(k[1:]) for k in used if re.fullmatch(r'P\d{1,10}',k)),default=0)
    result = []
    for index,row in enumerate(rows, 1):
        try:
            card = normalize(root,row,assets,kind)
            code = text(row.get('num'),30).upper()
            if code and not re.fullmatch(r'[A-ZА-ЯЁ0-9][A-ZА-ЯЁ0-9_-]{0,29}', code):
                raise ValueError('Код должен состоять из букв, цифр, дефиса или подчёркивания.')
            if not code:
                n += 1
                code = f'P{n:03}'
            if code in used:
                raise ValueError(f'Код {code} уже используется.')
            used.add(code)
            card['num'] = code
            group = 'doc-'+secrets.token_hex(12)
            card['j'] = groups.setdefault(card['source'],group) if card['source'] else group
            card['added'] = True
            result.append(card)
        except ValueError as exc:
            raise ValueError(f'Позиция {index}. {exc}') from None
    return result


def apply_import(root, body, kind, commit):
    rows, assets = unpack(body,kind)
    with LOCK:
        database = root/'cards.json'
        original = database.read_bytes()
        existing = json.loads(original.decode('utf-8-sig'))
        if not isinstance(existing,list):
            raise ValueError('В cards.json должен быть массив.')
        cards = prepare(root, rows, existing, assets, kind)
        if commit:
            created = []
            tmp = None
            try:
                with NamedTemporaryFile('w', encoding='utf8', dir=root,delete=False) as out:
                    tmp = Path(out.name)
                    json.dump(existing+cards,out,ensure_ascii=False,indent=4,allow_nan=False)
                    out.write('\n')
                for name,blob in assets.items():
                    target = document_path(root,name)
                    with target.open('xb') as f:
                        created.append(target)
                        f.write(blob)
                if database.read_bytes()!=original:
                    raise ValueError('База изменилась. Повторите импорт.')
                os.replace(tmp,database)
            except Exception:
                for path in created:
                    path.unlink(missing_ok=True)
                raise
            finally:
                if tmp:
                    tmp.unlink(missing_ok=True)
    return {'count':len(cards),'preview':cards[:10],'first':cards[0]['num']}
