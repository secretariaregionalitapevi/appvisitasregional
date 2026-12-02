import os,sys,json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch
from collections import Counter
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from django.test import RequestFactory
from ColorAdminApp.modules import music_ministry as m
from ColorAdminApp.modules.music_ministry_reports import build_pdf,ordered_event_rows
event_key='legado:c552a209-3655-4a3f-a30a-dc150994b96e'
sources=m._sources(2026,refresh=True,event_id=event_key)
r=RequestFactory().get('/',{'ano':2026,'evento':event_key,'cargo':'ENCARREGADO_LOCAL'})
r.session={'user_id':'codex','user_profile':{'full_name':'Codex'}}
with patch.object(m,'_sources',return_value=sources),patch.object(m,'user_scope',return_value={'level':'regional'}):
 data=m.dashboard_data(r)
rows=ordered_event_rows(data)
print('COUNTS',len(rows),Counter(row[-1] for row in rows),flush=True)
Path('tmp/justifications_2811_report_data.json').write_text(json.dumps(data,ensure_ascii=False,default=str),encoding='utf-8')
out=Path('output/pdf');out.mkdir(parents=True,exist_ok=True)
pdf=out/'Relatorio_Reuniao_Tecnica_28_11_2026.pdf'
pdf.write_bytes(build_pdf(data,'Codex',datetime.now(ZoneInfo('America/Sao_Paulo'))))
import fitz
document=fitz.open(pdf)
render=Path('tmp/pdfs/justificativas_2811');render.mkdir(parents=True,exist_ok=True)
for i,page in enumerate(document):
 page.get_pixmap(matrix=fitz.Matrix(1.2,1.2)).save(str(render/('page_%02d.png'%(i+1))))
print('PDF',pdf,'PAGES',len(document),flush=True)
for i,page in enumerate(document):
 text=page.get_text()
 assert 'CONGREGA' in text and 'Impresso por:' in text and 'Secretaria Regional da' in text,(i,text)
 print('PAGE',i+1,len(text),'tables',text.count('Minist\u00e9rio / Cargo'),flush=True)
names=[row[2] for row in rows]
alltext='\n'.join(p.get_text() for p in document)
for n in names:assert n in alltext,n
print('VERIFIED_ALL_NAMES',len(names),flush=True)
