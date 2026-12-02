import os,sys,json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from ColorAdminApp.modules.music_ministry_reports import build_pdf
d=json.loads(Path('tmp/justifications_2811_report_data.json').read_text(encoding='utf-8'))
p=Path('output/pdf')/'[RELAT\u00d3RIO] REUNI\u00c3O_T\u00c9CNICA_28_11_2026.pdf'
p.write_bytes(build_pdf(d,'Codex',datetime.now(ZoneInfo('America/Sao_Paulo'))))
import pymupdf as fitz
from PIL import Image,ImageDraw
doc=fitz.open(p)
contact=Image.new('RGB',(4*505,4*357),'#e0e5ec')
for i,page in enumerate(doc):
 pix=page.get_pixmap(matrix=fitz.Matrix(1.2,1.2))
 image=Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
 image.save('tmp/pdfs/justificativas_2811/page_%02d.png'%(i+1))
 thumb=image.copy();thumb.thumbnail((505,357))
 contact.paste(thumb,((i%4)*505,(i//4)*357))
 assert 'Minist\u00e9rio / Cargo' in page.get_text()
 for b in page.get_text('blocks'):
  assert b[0]>=10 and b[2]<=page.rect.width-10,(i,b)
contact.save('tmp/pdfs/justificativas_2811/contact.png')
print('PDF verified',len(doc),'pages')
