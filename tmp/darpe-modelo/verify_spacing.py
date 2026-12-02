from pathlib import Path
import os,sys,json,subprocess,hashlib
import pymupdf as f
sys.path.insert(0,str(Path.cwd()));os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from ColorAdminApp.modules.darpe_approved_pdf import build_pdf
script="const {payload,COMMONS}=require('../APP_FICHA_DARPE/tests/fixtures');const {validate}=require('../APP_FICHA_DARPE/src/domain');console.log(JSON.stringify({dados:validate({...payload(),bairro:'Alphaville Industrial'},COMMONS),cidade:'ITAPEVI'}));"
r=json.loads(subprocess.check_output(['node','-e',script],encoding='utf-8'));p=Path('tmp/darpe-modelo/spacing-painel.pdf');p.write_bytes(build_pdf(r))
a=Path('ColorAdminApp/assets/darpe');b=Path('../APP_FICHA_DARPE/assets/darpe')
for name in ('modelo.pdf','fields.json','style.json'):
 assert (a/name).read_bytes()==(b/name).read_bytes(),name
base=f.open(a/'modelo.pdf');reference=f.open(next((Path.home()/'Downloads').glob('*LUIZ CARLOS SILVA*.pdf')))
for tag,path in [('painel',p),('app',Path('../APP_FICHA_DARPE/artifacts/ficha-darpe-validacao.pdf'))]:
 doc=f.open(path);page=doc[0]
 for clip,expected in [(f.Rect(20,484,581,583),reference),(f.Rect(20,382.6,580,383.5),base)]:
  assert page.get_pixmap(matrix=f.Matrix(3,3),clip=clip).samples==expected[0].get_pixmap(matrix=f.Matrix(3,3),clip=clip).samples,(tag,'border/handwritten')
 page.get_pixmap(matrix=f.Matrix(1.8,1.8)).save('tmp/darpe-modelo/spacing-'+tag+'.png')
 assert len(doc)==1 and 'ALPHAVILLE INDUSTRIAL' in page.get_text()
 print(tag+': uma pagina, texto longo completo, borda intacta, consentimento em branco e modelos sincronizados.')
