import os,json,subprocess,sys
from pathlib import Path
import pymupdf as fitz
sys.path.insert(0,str(Path.cwd()))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django
django.setup()
from ColorAdminApp.modules.darpe_inscricoes_pdf import build_pdf

script="const {payload,COMMONS}=require('../APP_FICHA_DARPE/tests/fixtures');const {validate}=require('../APP_FICHA_DARPE/src/domain');console.log(JSON.stringify({dados:validate(payload(),COMMONS),cidade:'ITAPEVI'}));"
record=json.loads(subprocess.check_output(['node','-e',script],encoding='utf-8'))
out=Path('tmp/darpe-modelo/root-final.pdf');out.write_bytes(build_pdf(record))
source=fitz.open(next((Path.home()/'Downloads').glob('*LUIZ CARLOS SILVA*.pdf')))
clip=fitz.Rect(20,484,581,583)
expected=source[0].get_pixmap(matrix=fitz.Matrix(2,2),clip=clip).samples
for label,path in [('app',Path('../APP_FICHA_DARPE/artifacts/ficha-darpe-validacao.pdf')),('painel',out)]:
    pdf=fitz.open(path)
    assert len(pdf)==1
    assert pdf[0].rect==source[0].rect
    actual=pdf[0].get_pixmap(matrix=fitz.Matrix(2,2),clip=clip).samples
    assert actual==expected, label+' alterou a região de consentimento manuscrito'
    spans=[s for b in pdf[0].get_text('dict')['blocks'] for l in b.get('lines',[]) for s in l['spans']]
    name=next(s for s in spans if s['text']=='JOÃO DA SILVA')
    assert 'Arial-BoldMT' in name['font'] and name['size']==12
    minister=next(s for s in spans if s['text']=='ANCIÃO DE TESTE')
    assert 'Arial-BoldMT' in minister['font'] and minister['size']==11
    assert 'LUIZ CARLOS SILVA' not in pdf[0].get_text()
    pdf[0].get_pixmap(matrix=fitz.Matrix(1.2,1.2)).save('tmp/darpe-modelo/final-'+label+'.png')
    print(label+': area manuscrita identica ao aprovado; Arial 12/11 negrito; maiusculas; uma pagina.')
