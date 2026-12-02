from pathlib import Path
from io import BytesIO
import pymupdf as fitz,json,hashlib
from pypdf import PdfReader,PdfWriter
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
assets=Path('ColorAdminApp/assets/darpe');source=next((Path.home()/'Downloads').glob('*LUIZ CARLOS SILVA*.pdf'))
doc=fitz.open(source);page=doc[0];labels=[]
for b in page.get_text('dict')['blocks']:
 for line in b.get('lines',[]):
  for s in line['spans']:
   if (s['font']=='Arial-BoldMT' and s['size']>=11) or (s['font']=='ArialMT' and s['size']==12):
    page.add_redact_annot(fitz.Rect(s['bbox']),fill=False)
   if s['font']=='ArialMT' and s['size']==8 and 108<s['bbox'][1]<305 and s['text'].strip():
    labels.append(s);page.add_redact_annot(fitz.Rect(s['bbox']),fill=False)
page.add_redact_annot(fitz.Rect(20,66,582,83),fill=False)
page.apply_redactions(images=0,graphics=0)
base=doc.tobytes(garbage=4,deflate=True); height=page.rect.height;doc.close()
pdfmetrics.registerFont(TTFont('DarpePaddedLabel',str(assets/'Arial.ttf')))
stream=BytesIO();c=canvas.Canvas(stream,pagesize=(595.32,height));c.setFont('DarpePaddedLabel',8)
for s in labels:c.drawString(s['origin'][0]+3,height-s['origin'][1]-1,s['text'])
c.save();reader=PdfReader(BytesIO(base));reader.pages[0].merge_page(PdfReader(BytesIO(stream.getvalue())).pages[0]);writer=PdfWriter();writer.add_page(reader.pages[0]);writer.add_metadata({'/Title':'PEDIDO DE INSCRIÇÃO NO D.A.R.P.E','/Subject':'Modelo aprovado DARPE'})
with (assets/'modelo.pdf').open('wb') as f:writer.write(f)
p=assets/'source.json';s=json.loads(p.read_text(encoding='utf-8'));s['template_sha256']=hashlib.sha256((assets/'modelo.pdf').read_bytes()).hexdigest();p.write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf-8')
