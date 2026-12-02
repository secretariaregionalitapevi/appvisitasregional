from pathlib import Path
import pymupdf as f,json,hashlib
p=Path('ColorAdminApp/assets/darpe/modelo.pdf');doc=f.open(p);doc.subset_fonts();doc.save('tmp/darpe-modelo/subset-model.pdf',garbage=4,deflate=True);doc.close();p.write_bytes(Path('tmp/darpe-modelo/subset-model.pdf').read_bytes())
p=p.parent/'source.json';s=json.loads(p.read_text(encoding='utf-8'));s['template_sha256']=hashlib.sha256((p.parent/'modelo.pdf').read_bytes()).hexdigest();p.write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf-8')
