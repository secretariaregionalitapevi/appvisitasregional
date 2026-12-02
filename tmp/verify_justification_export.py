import os,sys,re,time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from django.test import RequestFactory
from ColorAdminApp.modules import music_justification_reports as report
from ColorAdminApp.modules import music_justification_portal as portal
r=RequestFactory().get('/musica/justificativas/exportar-pdf/')
r.session={'user_id':'codex','user_profile':{'full_name':'Codex'}}
start=time.monotonic()
with patch.object(portal.events,'_allowed',return_value=True),patch.object(portal,'user_scope',return_value={'level':'global'}):
 response=report.export(r,'pdf')
print('HTTP',response.status_code,'TYPE',response['Content-Type'],'SECONDS',round(time.monotonic()-start,2),flush=True)
if response.status_code!=200:print(response.content.decode(),flush=True);raise SystemExit(1)
assert response.content.startswith(b'%PDF-')
name=unquote(re.search(r"filename\*=UTF-8''([^;]+)",response['Content-Disposition']).group(1))
out=Path('output/pdf');out.mkdir(parents=True,exist_ok=True)
path=out/name;path.write_bytes(response.content)
import pymupdf
d=pymupdf.open(path)
render=Path('tmp/pdfs/justifications_export');render.mkdir(parents=True,exist_ok=True)
for i,p in enumerate(d):
 p.get_pixmap(matrix=pymupdf.Matrix(1.2,1.2)).save(str(render/('page_%02d.png'%(i+1))))
 assert 'CONGREGA' in p.get_text() and 'Impresso por:' in p.get_text()
print('PDF',str(path.resolve()),'PAGES',len(d),flush=True)
Path('tmp/justifications_export_path.txt').write_text(str(path.resolve()),encoding='utf-8')
