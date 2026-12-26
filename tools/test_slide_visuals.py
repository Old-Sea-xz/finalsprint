import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import subprocess
from PIL import ImageDraw
from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'finalsprint/scripts'))
import inspect_inputs
import slide_visuals


def make_pdf(pdf,n):
    page=Image.new('RGB',(72,72),'white')
    ImageDraw.Draw(page).text((5,25),'abc',fill='black')
    page.save(pdf,resolution=72,save_all=True,append_images=[page.copy() for _ in range(n-1)])


class SlideTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/'course.pptx'
        self.out=self.root/'out'
        deck=Presentation()
        image=self.root/'pic.png'
        Image.new('RGB',(40,40),'blue').save(image)
        for n in range(2):
            slide=deck.slides.add_slide(deck.slide_layouts[6])
            slide.shapes.add_textbox(0,0,100000,100000).text=f'lesson-{n}'
            if n:
                slide.shapes.add_picture(str(image),0,0)
                for x in range(6):
                    slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,x,0,99999,99999)
        deck.save(self.src)
        self.original=self.src.read_bytes()

    def run_case(self):
        self.assertEqual(inspect_inputs.inspect(self.src,self.out),0)
        self.assertEqual(self.src.read_bytes(),self.original)
        return json.loads((self.out/'001-001.json').read_text('utf8'))['parts']

    @patch.object(slide_visuals,'office',return_value=None)
    def test_no_office(self,_):
        first,last=self.run_case()
        self.assertEqual(first['visual'],'text')
        self.assertEqual(last['visual'],'partial')
        self.assertEqual(last['text'],'lesson-1')
        self.assertTrue((self.out/last['media'][0]['png']).exists())

    @patch.object(slide_visuals,'office',return_value='soffice')
    def test_conversion(self,_):
        def convert(args,**kw):
            self.assertIn('--headless',args)
            self.assertTrue(args[1].startswith('-env:UserInstallation=file:'))
            pdf=kw['cwd']/'deck.pdf'
            if mode=='corrupt':
                pdf.write_bytes(b'corrupt')
                return
            make_pdf(pdf,1 if mode=='missing' else 2)
        for mode in ['timeout','error','missing','corrupt','ok']:
            effect={'timeout':subprocess.TimeoutExpired('soffice',1),'error':subprocess.CalledProcessError(1,'soffice')}.get(mode,convert)
            # 只替换转换进程，避免拦截 PDFium 初次加载时的 Windows 系统查询。
            mock=Mock(side_effect=effect)
            proxy=SimpleNamespace(run=mock,DEVNULL=subprocess.DEVNULL,SubprocessError=subprocess.SubprocessError)
            with patch.object(slide_visuals,'subprocess',proxy):
                units=self.run_case()
                self.assertFalse(mock.call_args.kwargs['cwd'].exists())
                if mode=='ok':
                    for unit in units:
                        with Image.open(self.out/unit['png']) as image:
                            self.assertEqual(image.size,(200,200))
                else:
                    self.assertEqual(units[1]['visual'],'partial')

    @patch.object(slide_visuals,'office',return_value=None)
    def test_pdf_pair(self,_):
        pdf=self.src.with_suffix('.pdf')
        for n in [0,1,2]:
            if n:
                make_pdf(pdf,n)
            else:
                pdf.write_bytes(b'broken')
            self.assertEqual(inspect_inputs.inspect(self.root,self.out),0)
            records=json.loads((self.out/'index.json').read_text('utf8'))
            used=[r for r in records if r['parts'] and r['source'].startswith('course.')]
            self.assertEqual(len(used),1)
            self.assertEqual(used[0]['source'],'course.pdf' if n==2 else 'course.pptx')
            self.assertEqual(used[0]['units'],2)
            self.assertTrue(any(('replaced_by' if n==2 else 'not_used') in r for r in records))

    def test_legacy_pdf(self):
        import sqlite3
        import migrate_legacy_sqlite as legacy
        pdf=self.root/'sample.pdf'
        make_pdf(pdf,2)
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE document_previews(document_id,media_type,content)')
            db.execute('INSERT INTO document_previews VALUES(?,?,?)',(self.src.name,'application/pdf',pdf.read_bytes()))
            db.execute('CREATE TABLE page_previews(document_id,page_number,content)')
            inputs=[dict(id=self.src.name,filename=self.src.name,file_format='.pptx',page_count=2)]
            self.out.mkdir()
            pages,_=legacy.write_source_images(db,inputs,self.root,self.out)
            self.assertEqual(len(pages),2)
            with Image.open(next(self.out.glob('page-*.webp'))) as img:
                self.assertEqual(img.size,(144,144))
