"""Read originals in memory. Only geometry and role IDs can cross into generation."""
from dataclasses import dataclass
from pathlib import Path
import asyncio
import re

import numpy as np
import pymupdf
from PIL import Image, ImageOps, ImageSequence

MAX_PAGES = 30
MAX_EDGE = 2000
# Each label also appears in the manual correction menu.
ROLES = {
    'item': 'Товар', 'qty': 'Количество', 'unit': 'Единица', 'price': 'Цена',
    'sum': 'Сумма строки', 'number': 'Номер строки', 'model': 'Артикул',
    'vendor': 'Поставщик', 'buyer': 'Покупатель', 'date': 'Дата', 'title': 'Заголовок',
    'tax': 'НДС', 'total': 'Итог', 'bank': 'Реквизиты', 'address': 'Адрес',
    'contact': 'Контакт', 'person': 'ФИО', 'text': 'Прочий текст',
    'stamp': 'Печать', 'logo': 'Логотип', 'skip': 'Убрать',
    'offer': 'Заголовок КП', 'contract': 'Заголовок договора',
    'receipt': 'Заголовок чека', 'invoice': 'Заголовок счёта',
    'h_item': 'Заголовок товара', 'h_price': 'Заголовок цены',
    'h_qty': 'Заголовок количества', 'h_sum': 'Заголовок суммы',
    'h_unit': 'Заголовок единицы', 'h_model': 'Заголовок артикула',
    'h_number': 'Заголовок номера'
}


@dataclass(frozen=True)
class Cell:
    box: tuple[int, int, int, int]
    role: str


@dataclass
class Layout:
    size: tuple[int, int]
    lines: list
    cells: list[Cell]
    scanned: bool


async def ocr(image):
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
    from winrt.windows.storage.streams import DataWriter
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    engine = OcrEngine.try_create_from_language(Language('ru'))
    if not engine:
        raise ValueError('Не установлен русский язык распознавания Windows.')
    writer = DataWriter()
    writer.write_bytes(image.convert('L').tobytes())
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.GRAY8, *image.size)
    result = await engine.recognize_async(bitmap)
    for line in result.lines:
        for word in line.words:
            r = word.bounding_rect
            yield (r.x, r.y, r.x + r.width, r.y + r.height, word.text)


async def scan(image):
    return [word async for word in ocr(image)]


def grid(image):
    """Approximate long straight table rules, never copy bitmap patches or paths."""
    gray = image.convert('L')
    gray.thumbnail((950, 950))
    dark = np.asarray(gray) < 166
    scale = image.width / gray.width
    lines = []
    for vertical, mask in enumerate((dark, dark.T)):
        minimum = max(48, int(mask.shape[1] * .12))
        previous = set()
        for i in np.where(mask.sum(axis=1) >= minimum)[0]:
            edges = np.flatnonzero(np.diff(np.r_[False, mask[i], False]))
            for a, b in edges.reshape(-1, 2):
                if b - a < minimum:
                    continue
                key = (i // 3, a // 6, b // 6)
                if key in previous:
                    continue
                previous.add(key)
                pts = (i, a, i, b) if vertical else (a, i, b, i)
                lines.append(tuple(round(v * scale) for v in pts))
                if len(lines) >= 350:
                    return lines
    return lines


def grouped(words):
    """Split reading lines at large gaps to recover likely columns."""
    rows = []
    for x, y, x1, y1, text in sorted(words, key=lambda w: (w[1]+w[3], w[0])):
        if not text.strip() or y1 <= y or x1 <= x:
            continue
        center = (y + y1) / 2
        if not rows or abs(center - rows[-1][0]) > max(4, (y1-y)*.55):
            rows.append((center, []))
        rows[-1][1].append((x, y, x1, y1, text))
    for _, row in rows:
        cells = []
        for x, y, x1, y1, text in sorted(row):
            if cells and x - cells[-1][2] < (y1-y)*.85:
                c = cells[-1]
                c[1:4] = min(y, c[1]), max(x1, c[2]), max(y1, c[3])
                c[4] += ' ' + text
            else:
                cells.append([x, y, x1, y1, text])
        yield [(tuple(map(round, c[:4])), c[4].casefold()) for c in cells]


HEADERS = [
    (r'наимен|номенклат|товар|описание|продукц|позици|работы', 'item'),
    (r'кол[\W_]*во|колич|к-во|кол\.', 'qty'),
    (r'ед\.?|шт\.?|единиц', 'unit'),
    (r'цен|тариф', 'price'),
    (r'сумм|стоим|всего|итого', 'sum'),
    (r'код|артик|модел', 'model'),
    (r'№|п/п|n$', 'number'),
]
FIELDS = [
    (r'итого|всего|к оплате|итог\b', 'total'),
    (r'^(покупат|заказчик|получател)', 'buyer'),
    (r'поставщи|ооо|ао\b|ип\b|исполнител|продавец', 'vendor'),
    (r'инн|кпп|бик|огрн|банк|р/с|к/с|\d{9,}', 'bank'),
    (r'договор|коммерческ|предложен|сч[её]т|кассов|накладн|прайс|\bакт\b', 'title'),
    (r'адрес|улиц|г\.|офис', 'address'),
    (r'\bтел\b|телефон|почта|контакт|@|\+7', 'contact'),
    (r'менеджер|директор|кассир|бухгалтер|подпис', 'person'),
    (r'ндс', 'tax'),
    (r'дата|\d\d[./-]\d\d[./-]\d+', 'date')
]


def classify(words):
    cells, columns = [], []
    for row in grouped(words):
        headers = [next((k for p, k in HEADERS if re.match(p, s)), None) for _, s in row]
        if sum(bool(h) for h in headers) >= 2 and any(h in ('item', 'price', 'qty') for h in headers):
            columns = [((b[0]+b[2])/2, h) for (b, _), h in zip(row, headers) if h]
            cells.extend(Cell(b, 'h_'+h if h else 'text') for (b, _), h in zip(row, headers))
            continue
        first = row[0][1]
        title = next((role for p,role in [('кассов','receipt'),('коммерческ','offer'),
                     (r'сч[её]т\b','invoice'),(r'договор\b','contract')] if re.match(p, first)), None)
        if title:
            cells.append(Cell((row[0][0][0], row[0][0][1], row[-1][0][2], row[0][0][3]), title))
            columns = []
            continue
        is_total = re.match(r'итого|всего|к оплате|итог\b', first)
        if is_total:
            columns = []
        for i, (box, s) in enumerate(row):
            role = next((k for p, k in FIELDS if re.search(p, s)), None)
            if is_total:
                role = 'total' if i == len(row)-1 else 'skip'
            elif columns and len(row) > 1:
                role = min(columns, key=lambda c: abs(c[0] - (box[0]+box[2])/2))[1]
            elif role is None and len(row) >= 2 and re.search(r'\d', row[-1][1]):
                # Headerless receipts often use a product and a single line total.
                if i == 0 and re.search(r'[а-яa-z]{3}', s):
                    role = 'item'
                elif i == len(row)-1:
                    role = 'sum'
            cells.append(Cell(box, role or 'text'))
    return cells


def extract(image, words, force_ocr):
    if force_ocr or not words:
        words = asyncio.run(scan(image))
        scanned = True
    else:
        scanned = False
    return Layout(image.size, grid(image), classify(words), scanned)


def read_document(path, force_ocr=False):
    """Yield a layout and a downscaled, private UI preview for each page."""
    if Path(path).suffix.lower() == '.pdf':
        with pymupdf.open(path) as doc:
            if doc.needs_pass or not doc.is_pdf:
                raise ValueError('Нужен PDF без пароля.')
            if not 1 <= len(doc) <= MAX_PAGES:
                raise ValueError('Выберите документ от 1 до 30 страниц.')
            for page in doc:
                scale = MAX_EDGE / max(page.rect.width, page.rect.height)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False)
                image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
                words = []
                for w in page.get_text('words'):
                    rect = pymupdf.Rect(w[:4]) * page.rotation_matrix
                    words.append((*[v*scale for v in rect], w[4]))
                layout = extract(image, words, force_ocr)
                image.thumbnail((1100, 1350))
                yield layout, image
    else:
        with Image.open(path, formats=('JPEG', 'PNG', 'TIFF', 'BMP', 'WEBP')) as doc:
            if getattr(doc, 'n_frames', 1) > MAX_PAGES:
                raise ValueError('Разделите документ на части до 30 страниц.')
            for frame in ImageSequence.Iterator(doc):
                image = ImageOps.exif_transpose(frame).convert('RGB')
                image.thumbnail((MAX_EDGE, MAX_EDGE))
                layout = extract(image, [], True)
                image.thumbnail((1100, 1350))
                yield layout, image
