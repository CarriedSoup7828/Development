"""Make a fictional, mixed digital/scanned document for the offline demo and tests."""
from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont


def make_sample(path):
    with pymupdf.open() as doc:
        page = doc.new_page(width=595, height=710)
        arial = str(Path(ImageFont.truetype('arial.ttf', 16).path))
        def write(x, y, s, size=11):
            page.insert_text((x, y), s, fontfile=arial, fontname='demo', fontsize=size)
        write(34,45,'КОММЕРЧЕСКОЕ ПРЕДЛОЖЕНИЕ № 675',20)
        write(34,75,'Поставщик: ООО «Пример техники»',13)
        write(34,97,'Адрес: г. Вымышленный, ул. Учебная, д. 0')
        write(34,123,'Контакт: sample-private@example.invalid')
        write(34,155,'Покупатель: ООО «Условный заказчик»')
        write(34,185,'Дата: 01.01.2025')
        lines = [
            ['№','Наименование','Кол-во','Ед.','Цена','Сумма'],
            ['1','Электродвигатель ЭД-071','14','шт.','1030,50','14427,00'],
            ['2','Корпус вентилятора ВР-27','2','шт.','8200,00','16400,00'],
            ['3','Втулка уплотнительная ВП-48','7','шт.','1000,00','7000,00'],
        ]
        columns = [32,60,285,345,390,466,562]
        for i, row in enumerate(lines):
            for x, s in zip(columns,row):
                write(x+6,238+i*35,s)
        for x in columns:
            page.draw_line((x,215),(x,355),width=.8)
        for y in range(215,356,35):
            page.draw_line((32,y),(562,y),width=.8)
        write(320,390,'Итого к оплате: 37827,00 руб.',14)
        write(34,447,'Условия отгрузки по согласованию с заказчиком.')
        write(34,487,'Менеджер: Тестовый Т. Т.')
        write(34,645,'ВЫМЫШЛЕННЫЙ ОБРАЗЕЦ ДЛЯ ПРОВЕРКИ',12)
        second = Image.new('RGB',(980,760),'white')
        draw = ImageDraw.Draw(second)
        font = ImageFont.truetype('arial.ttf',32)
        draw.text((20,34),'КАССОВЫЙ ЧЕК · УЧЕБНЫЙ ПРИМЕР',fill='black',font=font)
        for y, row in [(135,['Наименование','Кол-во','Цена','Сумма']),
                       (210,['Вентиль','14','105','1470']),
                       (285,['Манометр','5','550','2750'])]:
            for x, word in zip([20,410,600,780],row):
                draw.text((x,y),word,'black',font=font)
        draw.text((20,408),'ИТОГО 4220',fill='black',font=font)
        draw.text((20,527),'Кассир: Тестовая А. Б.',fill='black',font=font)
        raw = BytesIO()
        second.save(raw,format='JPEG',quality=64)
        sheet = doc.new_page(width=490,height=380)
        sheet.insert_image(sheet.rect,stream=raw.getvalue())
        doc.set_metadata({'author':'Private-Synthetic-Author','title':'Original Example'})
        doc.embfile_add('hidden.txt',b'DO-NOT-COPY-RAW')
        doc.save(str(path))


if __name__ == '__main__':
    make_sample(Path(__file__).with_name('example.pdf'))
