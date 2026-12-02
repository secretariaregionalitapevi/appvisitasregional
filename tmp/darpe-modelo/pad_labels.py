from pathlib import Path
import pymupdf as fitz
import json,hashlib
assets=Path('ColorAdminApp/assets/darpe')
doc=fitz.open(assets/'modelo.pdf'); page=doc[0]; labels=[]
for b in page.get_text('dict')['blocks']:
 for line in b.get('lines',[]):
  for s in line['spans']:
   if s['font']=='ArialMT' and s['size']==8 and 108<s['bbox'][1]<305 and s['text'].strip():
    labels.append(s)
    page.add_redact_annot(fitz.Rect(s['bbox']),fill=False)
page.apply_redactions(images=0,graphics=0)
page.insert_font(fontname='DarpeLabel',fontfile=str(assets/'Arial.ttf'))
for s in labels:
 page.insert_text((s['origin'][0]+3,s['origin'][1]+1),s['text'],fontname='DarpeLabel',fontsize=8)
doc.save('tmp/darpe-modelo/padded-model.pdf',garbage=4,deflate=True)
doc.close()
(assets/'modelo.pdf').write_bytes(Path('tmp/darpe-modelo/padded-model.pdf').read_bytes())
p=assets/'source.json'; data=json.loads(p.read_text(encoding='utf-8')); data['template_sha256']=hashlib.sha256((assets/'modelo.pdf').read_bytes()).hexdigest(); data['spacing']='Margens internas dos rótulos e dados ajustadas; áreas brancas das marcações limitadas ao interior da linha.';p.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
