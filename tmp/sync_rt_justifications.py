import os,sys,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from django.core.cache import cache
from django.test import RequestFactory
from uuid import uuid4
from ColorAdminApp.modules import music_events as e
from ColorAdminApp.modules.music_events_review_store import save_grouped_review
from ColorAdminApp.modules.music_events_justifications import pack_metadata,individual_items
from ColorAdminApp.modules.music_events_import import norm
event_id='c552a209-3655-4a3f-a30a-dc150994b96e'
legacy=e._read('musica_ministerio_legado_conferencias',event_id='eq.'+event_id,situacao='eq.JUSTIFICOU')
assert 17 <= len(legacy) <= 200
assert not any('GABRIEL' in r['nome'] for r in legacy)
old=e._read('musica_evento_encarregados',evento_id='eq.'+event_id)
Path('tmp/rt_justifications_before_sync.json').write_text(json.dumps(old,ensure_ascii=False),encoding='utf-8')
saved=skipped=0
for row in legacy:
 key=e.code(row['comum'])
 current=e._read('musica_evento_encarregados',evento_id='eq.'+event_id,comum_chave='eq.'+key)
 items=individual_items(current,event_id)
 if any(norm(i['nome'])==norm(row['nome']) and norm(i['motivo'])==norm(row['observacoes']) for i in items):
  skipped+=1;continue
 metadata={'lote':'sync-acompanhamento-28112026','origem':'Acompanhamento - justificativas conferidas',
   'nome':row['nome'],'cargo':'Encarregado Local','motivo':row['observacoes'],'bloco':'Reuniao Tecnica - 28/11/2026'}
 payload={'municipio':row['municipio'],'comum_nome':row['comum'],'encarregado_nome':row['nome'],
   'situacao':'JUSTIFICOU','local_id':None,'observacoes':pack_metadata(metadata),
   'created_by_user_id':'codex:sincronizacao-justificativas','created_by_name':'Codex - sincronizacao solicitada pelo usuario',
   'updated_by_user_id':'codex:sincronizacao-justificativas','updated_by_name':'Codex - sincronizacao solicitada pelo usuario'}
 response=save_grouped_review(event_id,key,payload,current)
 assert response.status_code in (200,201)
 saved+=1
 print('SAVED',saved,flush=True)
e._invalidate_annual()
cache.set('music-ministry:version:2026',uuid4().hex,86400)
stored=e._read('musica_evento_encarregados',evento_id='eq.'+event_id)
items=individual_items(stored,event_id)
assert len(items)==len(legacy)
assert {norm(i['nome']) for i in items}=={norm(i['nome']) for i in legacy}
Path('tmp/rt_justifications_after_sync.json').write_text(json.dumps(stored,ensure_ascii=False),encoding='utf-8')
print('VERIFIED',len(items),'SAVED',saved,'UNCHANGED',skipped,flush=True)
r=RequestFactory().get('/',{'categoria':'REUNIAO_TECNICA','evento':event_id});r.session={}
with patch.object(e,'user_scope',return_value={'level':'regional'}):
 data=e.dashboard_data(r,include_history=False)
print('PANEL',data['conductors']['totals'],data['conductors'].get('individual_totals'),flush=True)
assert data['conductors']['individual_totals']['JUSTIFICOU']==len(legacy)
Path('tmp/rt_dashboard_verified.json').write_text(json.dumps(data,ensure_ascii=False,default=str),encoding='utf-8')
