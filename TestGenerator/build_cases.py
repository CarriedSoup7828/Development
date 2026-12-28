"""Generate independent synthetic source files and one compatible ZIP per source."""
from pathlib import Path
from io import BytesIO
import argparse
import datetime
from html import escape
import json
import random
from zipfile import ZipFile, ZIP_DEFLATED

from docx import Document
from docx.shared import Pt, Mm
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import numpy as np
from PIL import Image, ImageFilter
from playwright.sync_api import sync_playwright
import pymupdf
import xlsxwriter

from cases import cases, money

ROOT=Path(__file__).resolve().parent
CSS="""
*{box-sizing:border-box}body{margin:0;background:white;color:#232c33;font:17px/1.52 Arial,sans-serif}
main{padding:50px 54px;display:flow-root}
header,footer{display:flex;align-items:center;justify-content:space-between;gap:18px;color:#276382;font: bold 14px Arial;padding:20px 0;border-top:4px solid}
footer{margin-top:45px;font-size:13px;border-top:1px solid #9ab1bb;letter-spacing:1px}
h1{font-size:28px;line-height:1.14;margin:22px 0 32px}
table{border-collapse:collapse;width:100%;font:16px/1.35 Arial;margin:20px 0 28px}
td,th{border:1px solid #92a5b0;padding:10px 8px;text-align:left}
th{background:#e6eef5}td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.scan{font-family:'Times New Roman';font-size:19px;color:#222}
.scan td,.scan th{border-color:#333;font-family:'Times New Roman';background:white}
.scan header,.scan footer{color:#222}.scan h1{border-bottom:2px solid;padding-bottom:14px}
.offer th{background:#155987;color:white}.offer h1{color:#144b72}
.mail header{border-top:30px solid #edf2f7;color:#4e6776}.mail p:last-of-type{color:#637884;border-left:3px solid #89afda;padding-left:16px}
.foreign td,.foreign th{border-color:#222;text-align:center}.foreign th{background:white}
.web header{color:#067369}.web th{background:#087e88;color:white}.web td:first-child{color:#007077;text-decoration:underline}
.xlsx{font:15px Calibri,Arial;padding:26px}.xlsx table{font-size:15px}
.xlsx th{background:#deedd9}.xlsx tr:nth-child(odd) td{background:#f0f4f5}
.receipt{padding:32px 26px;font:bold 17px/1.23 'Courier New';color:#111}
.receipt h1{font-size:22px;text-align:center}.receipt header,.receipt footer{display:block;color:#222;border-top:dashed 1px}
.receipt p:nth-last-of-type(4){border-top:1px dashed #222;font-size:21px;padding-top:12px}
.dense,.engineering{padding:35px 42px;font-size:16px;color:#111}
.dense table,.engineering table{font:14px/1.15 Arial}
.dense td,.engineering td,.dense th,.engineering th{padding:6px;border-color:#32393d}
.dense td:first-child{width:48px}.dense td:nth-child(2){width:52%}
.dense tr:nth-child(7n+2){background:#cbe6f1;font-weight:700}
.engineering tr:nth-child(4n+2),.engineering tr:nth-child(4n+3){background:#eff1f6}
.engineering th{background:#cbd6e5}.engineering td{white-space:nowrap}
"""
def fmt(x):
    return money(x) if isinstance(x,(int,float)) and (isinstance(x,float) or x>=1000) else str(x)

def page_html(z,i):
    content=''
    for block in z.pages[i]:
        if isinstance(block,str):
            content+='<p>'+escape(block)+'</p>'
            continue
        content+='<table>'
        for j,row in enumerate(block):
            tag='td' if j else 'th'
            content+='<tr>'
            for v in row:
                cls='num' if isinstance(v,(int,float)) else ''
                content+=f'<{tag} class="{cls}">{escape(fmt(v))}</{tag}>'
            content+='</tr>'
        content+='</table>'
    date='.'.join(reversed(z.date.split('-'))) or 'Дата отсутствует'
    return f'''<!doctype html><html lang="ru"><meta charset="utf-8"><title>{z.title}</title>
<style>{CSS}</style><main class="{z.kind}"><header><span>{z.vendor or 'Служба комплектации'}</span> <span>{date}</span></header>
<h1>{z.title}</h1>{content}<footer><span>УЧЕБНЫЙ ОБРАЗЕЦ · ВСЕ ДАННЫЕ ВЫМЫШЛЕНЫ</span> <span>{i+1} / {len(z.pages)}</span></footer></main></html>'''


def sheet(z,path):
    with xlsxwriter.Workbook(path,{'strings_to_urls':False}) as wb:
        ws=wb.add_worksheet('Сводка')
        ws.hide_gridlines(2)
        ws.set_landscape()
        ws.fit_to_pages(1,1)
        ws.set_footer('&CУчебный пример  /  &P')
        title=wb.add_format({'bold':True,'font_size':16,'font_color':'#FFFFFF','bg_color':'#15556A','valign':'vcenter','indent':1})
        sub=wb.add_format({'text_wrap':True,'font_color':'#375668','bg_color':'#EAF2F6','valign':'vcenter','indent':1})
        style={'text_wrap':True,'valign':'vcenter','border':1,'border_color':'#C5D4DA','font_size':11}
        head=wb.add_format(dict(style,bold=True,bg_color='#D4E9DD'))
        normal=wb.add_format(style)
        calc=wb.add_format(dict(style,num_format='#,##0',bg_color='#EDF6FF'))
        r=1
        table=next(b for b in z.pages[0] if isinstance(b,list))
        last=len(table[0])-1
        for j,col in enumerate(zip(*table)):
            ws.set_column(j,j,max(14,min(43,max(len(str(s)) for s in col)+5)))
        ws.merge_range(0,0,0,last,z.title+'   /   УЧЕБНЫЙ ПРИМЕР   '+z.date,title)
        ws.set_row(0,38)
        for b in z.pages[0]:
            if isinstance(b,str):
                ws.merge_range(r,0,r,last,b,sub)
                ws.set_row(r,39)
                r+=1
                continue
            ws.freeze_panes(r+1,1)
            ws.autofilter(r,0,r+len(b)-1,last)
            for i,row in enumerate(b):
                ws.set_row(r,35)
                for j,v in enumerate(row):
                    if i and row is not None and b[0][j]=='Всего':
                        ws.write_formula(r,j,f'=D{r+1}*E{r+1}',calc,v)
                    else:
                        ws.write(r,j,v,normal if i else head)
                r+=1


def letter(z,path):
    doc=Document()
    section=doc.sections[0]
    section.page_width,section.page_height=Mm(210),Mm(297)
    section.left_margin=section.right_margin=Mm(23)
    base=doc.styles['Normal']
    base.font.name='Arial'
    base.font.size=Pt(11)
    base.paragraph_format.line_spacing=1.22
    doc.add_heading(z.title,0)
    doc.add_paragraph(z.vendor+'     /     '+z.date).runs[0].bold=True
    for b in z.pages[0]:
        if isinstance(b,str):
            doc.add_paragraph(b)
        else:
            t=doc.add_table(rows=0,cols=len(b[0]))
            t.style='Table Grid'
            t.autofit=False
            for col,w in zip(t.columns,[85,43,36]):
                col.width=Mm(w)
            for j,row in enumerate(b):
                cells=t.add_row().cells
                for cell,v in zip(cells,row):
                    cell.text=str(v)
                    para=cell.paragraphs[0]
                    para.paragraph_format.space_after=Pt(4)
                    para.paragraph_format.space_before=Pt(4)
                    if j==0:
                        para.runs[0].bold=True
                        shading=OxmlElement('w:shd')
                        shading.set(qn('w:fill'),'DFEBF1')
                        cell._tc.get_or_add_tcPr().append(shading)
            doc.add_paragraph()
    section.footer.paragraphs[0].text='Учебный пример. Все значения вымышлены.'
    doc.save(path)


def render(z,tab,path,seed):
    pages=[]
    with pymupdf.open() as doc:
        for i in range(len(z.pages)):
            html=page_html(z,i)
            if z.kind in ('web','mail'):
                path.with_suffix('.html').write_text(html,encoding='utf8')
            w={'xlsx':1150,'receipt':440,'web':1010,'dense':920,'engineering':1170}.get(z.kind,860)
            tab.set_viewport_size({'width':w,'height':1300})
            tab.set_content(html)
            h=tab.locator('main').evaluate('el=>el.offsetHeight')+4
            assert tab.evaluate('document.documentElement.scrollWidth <= innerWidth')
            tab.set_viewport_size({'width':w,'height':h})
            if z.kind in ('scan','receipt','web','mail','dense'):
                image=Image.open(BytesIO(tab.screenshot())).convert('RGB')
                if z.kind in ('scan','receipt','dense'):
                    noise=np.random.default_rng(seed+i)
                    arr=np.asarray(image.convert('L'),dtype=np.int16)
                    arr=np.clip(arr+noise.normal(-7,7,arr.shape),0,255).astype('uint8')
                    image=Image.fromarray(arr).filter(ImageFilter.GaussianBlur(.42))
                    image=image.rotate(-.55,expand=True,fillcolor=248,resample=Image.Resampling.BICUBIC)
                buf=BytesIO()
                image.save(buf,format='PNG')
                png=buf.getvalue()
                s=doc.new_page(width=image.width*.75,height=image.height*.75)
                s.insert_image(s.rect,stream=png)
            else:
                pdf=tab.pdf(width=f'{w}px',height=f'{h}px',print_background=True)
                with pymupdf.open(stream=pdf,filetype='pdf') as part:
                    if len(part)!=1:
                        raise RuntimeError('Проверьте переносы страниц '+z.title)
                    doc.insert_pdf(part)
                    png=part[0].get_pixmap(matrix=pymupdf.Matrix(1.6,1.6)).tobytes('png')
            pages.append(png)
            path.with_name(path.stem+f'-{i+1}.png').write_bytes(png)
        doc.save(path,garbage=4,deflate=True)
    return pages


def generate(dest,seed):
    dest.mkdir(exist_ok=False,parents=True)
    sources=dest/'sources'
    packs=dest/'import'
    sources.mkdir()
    packs.mkdir()
    answers=[]
    entries=[]
    rng=random.Random(seed)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        tab=browser.new_page()
        tab.route('**/*',lambda r:r.abort())
        for n,z in enumerate(cases(seed),1):
            label=f'S{n:02d}'
            path=sources/(label+'.pdf')
            if z.kind=='xlsx':
                sheet(z,path.with_suffix('.xlsx'))
            if z.kind=='docx':
                letter(z,path.with_suffix('.docx'))
            images=render(z,tab,path,seed+n*10)
            base=f'docs/tg-{rng.getrandbits(64):016x}'
            names=[f'{base}-{k+1}.png' for k in range(len(images))]
            cards=[]
            for j,r in enumerate(z.rows,1):
                tag=f'{label}.{j}'
                facts=r['expected']
                fragment=f"{facts['name']}\\n{facts['specs']}"
                if facts['price']!=None:
                    fragment+=f"\\n{money(facts['price'])} {facts['currency']} / {facts['unit']}"
                if facts['vat']:
                    fragment+='\\n'+facts['vat']
                cards.append(dict(**r['draft'],filename=path.name,source=base+'.pdf',images=names,
                                  loc=tag,topic='Учебные · '+r['level'],question=z.lesson,
                                  note='Сверьте с документом. В черновике возможны ошибки.',
                                  fragment=fragment))
                answers.append(dict(id=tag,source=path.name,**r))
            with ZipFile(packs/(label+'.zip'),'w',compression=ZIP_DEFLATED) as archive:
                archive.writestr('cards.json',json.dumps(cards,ensure_ascii=False,indent=2))
                archive.writestr(base+'.pdf',path.read_bytes())
                for name,png in zip(names,images):
                    archive.writestr(name,png)
            links=' '.join(f'<a href="sources/{s.name}">{s.suffix[1:].upper()}</a>' for s in sorted(sources.glob(label+'.*')))
            entries.append(f'<article><a href="sources/{label}.pdf"><img alt="" src="sources/{label}-1.png"></a><div><small>{label} · {len(cards)} поз.</small><h2>{z.title}</h2><p>{z.lesson}</p>{links} <a class="zip" href="import/{label}.zip" download>ZIP для сайта</a></div></article>')
        browser.close()
    (dest/'answers.json').write_text(json.dumps(answers,ensure_ascii=False,indent=2),encoding='utf8')
    (dest/'answers.md').write_text('# Ключ к учебным карточкам\\n\\n|Позиция|Товар|Решение|Обоснование|\\n|---|---|---|---|\\n'+
        ''.join(f"|{a['id']}|{a['expected']['name']}|{a['action']}|{a['reason']}|\\n" for a in answers),encoding='utf8')
    index='''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Практикум по закупкам</title>
<style>body{background:#f0f4f6;color:#14334a;max-width:1160px;margin:5vh auto;padding:0 4vw;font:16px/1.45 "Segoe UI",sans-serif}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(480px,100%),1fr));gap:18px;margin:30px 0}
article{display:flex;gap:18px;background:white;border-radius:12px;overflow:hidden;padding:20px;border:1px solid #dfe8ed}
article>a{flex:0 0 30%;background:#e5ebf0;padding:8px}img{width:100%;max-height:205px;object-fit:contain;object-position:top}
small{color:#007063;font-weight:bold}h1,h2{margin:6px 0;line-height:1.14}h2{font-size:20px}a{color:#125493;margin-right:8px;font-size:14px}p{font-size:15px}.zip{display:inline-block;padding:6px 10px;border-radius:6px;background:#075d57;color:white;text-decoration:none;margin:6px 0}</style>
<small>ВЕНДОР-ЛИСТ  /  УЧЕБНЫЙ НАБОР</small><h1>Предложения и закупки</h1>'''
    index+=f'<p>Документов — {len(entries)}, карточек — {len(answers)}. Все значения вымышлены. Импортируйте отдельные ZIP через раздел «Добавление карточек» в тестовой копии сайта. <a href="answers.md">Ответы</a></p><main>'+''.join(entries)+'</main></html>'
    (dest/'index.html').write_text(index,encoding='utf8')
    print(dest, len(entries),len(answers),seed)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',type=int,default=random.randrange(1000000))
    parser.add_argument('--name',default='set-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    opts=parser.parse_args()
    if Path(opts.name).name!=opts.name or opts.seed<0:
        parser.error('Нужно имя новой папки и неотрицательное число.')
    generate(ROOT/opts.name,opts.seed)
