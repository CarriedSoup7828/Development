"""Synthetic fixtures only. No writes to the user's site, cards or workbook."""
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
from unittest import TestCase, main
from zipfile import ZipFile
from unittest.mock import patch

import pymupdf
from PIL import Image

from example import make_sample
from generate import bundle, generate
from layout import read_document

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT/'NewDeisgn'))
from storage import apply_import


class Workflow(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        (self.root/'docs').mkdir()
        self.db = self.root/'cards.json'
        self.db.write_bytes(b'[]')

    def test_mixed_pdf_and_zip(self):
        path = self.root/'original.pdf'
        make_sample(path)
        original = path.read_bytes()
        layouts = [p for p, _ in read_document(path)]
        self.assertEqual([p.scanned for p in layouts], [False,True])
        key = 'abcdefabcdef1234'
        with ZipFile(BytesIO(bundle(layouts,key,False,whole=True))) as whole:
            overview = json.loads(whole.read('cards.json'))
            self.assertEqual(len(overview),1)
            self.assertEqual(len(overview[0]['images']),2)
            self.assertNotIn('price',overview[0])
        data = bundle(layouts,key,True)
        self.assertEqual(path.read_bytes(),original)
        with ZipFile(BytesIO(data)) as archive:
            self.assertEqual(len(archive.namelist()),4)
            raw = archive.read('cards.json')
            rows = json.loads(raw)
            self.assertEqual(len(rows),5)
            self.assertNotIn('Электродвигатель',raw.decode())
            self.assertNotIn(b'sample-private',raw)
            for row in rows:
                self.assertEqual(round(row['price']*row['quantity'],2),row['total'])
            for i,layout in enumerate(layouts,1):
                preview,_ = generate(layout,key,i,True)
                with Image.open(BytesIO(archive.read(f'docs/tg-{key}-{i}.png'))) as exported:
                    self.assertEqual(exported.tobytes(),preview.tobytes())
                    self.assertFalse(exported.getexif())
            document = archive.read(rows[0]['source'])
            with pymupdf.open(stream=document,filetype='pdf') as pdf:
                self.assertEqual(pdf.embfile_count(),0)
                self.assertFalse(pdf.metadata.get('author'))
                self.assertTrue(all(not page.get_text().strip() and not page.get_links() for page in pdf))
        preview = apply_import(self.root,data,'zip',False)
        self.assertEqual(preview['count'],5)
        self.assertFalse(list((self.root/'docs').iterdir()))
        self.assertEqual(self.db.read_bytes(),b'[]')
        apply_import(self.root,data,'zip',True)
        self.assertEqual(len(json.loads(self.db.read_bytes())),5)
        self.assertEqual(len(list((self.root/'docs').iterdir())),3)
        with self.assertRaises(ValueError):
            apply_import(self.root,data,'zip',True)

    def test_validation(self):
        for row in [dict(name=''),dict(name='X',num='<x>'),dict(name='X',price='NaN'),
                    dict(name='X',images=['https://example.invalid']),
                    dict(name='X',source='docs/../a.pdf'),dict(name='X',web=[{'url':'javascript:1'}])]:
            with self.assertRaises(ValueError):
                apply_import(self.root,json.dumps([{'name':'ok'},row]).encode(),'json',True)
        buf = BytesIO()
        with ZipFile(buf,'w') as z:
            z.writestr('../etc.pdf',b'%PDF-')
            z.writestr('cards.json','[]')
        with self.assertRaises(ValueError):
            apply_import(self.root,buf.getvalue(),'zip',True)
        self.assertEqual(self.db.read_bytes(),b'[]')

    def test_rollback(self):
        with patch('storage.os.replace', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                apply_import(self.root,b'{"row":{"name":"Test"},"blob":"JVBERi0=","ext":"pdf"}','manual',True)
        self.assertFalse(list((self.root/'docs').iterdir()))
        self.assertEqual(self.db.read_bytes(),b'[]')

    def test_manual_and_json(self):
        payload = b'{"row":{"name":"Test","price":"10,25","quantity":2}}'
        self.assertEqual(apply_import(self.root,payload,'manual',True)['first'],'P001')
        self.assertEqual(json.loads(self.db.read_bytes())[0]['total'],20.5)
        with self.assertRaises(ValueError):
            apply_import(self.root,b'{"name":"Duplicate","num":"P001"}','json',True)
        self.assertEqual(apply_import(self.root,b'[{"name":"B"}]','json',True)['first'],'P002')


if __name__=='__main__':
    main()
