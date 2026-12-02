import os,sys,json
from pathlib import Path
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from ColorAdminApp.modules import music_events as m
from django.conf import settings
from ColorAdminApp.modules.access_control import service_headers
import requests
event='c552a209-3655-4a3f-a30a-dc150994b96e'
for table,select,field in [('musica_evento_encarregados','id,evento_id,comum_chave,encarregado_nome,situacao,observacoes','evento_id'),('musica_ministerio_legado_conferencias','event_id,person_key,nome,comum,municipio,roles,situacao,observacoes,version','event_id')]:
 r=requests.get(settings.SUPABASE_URL+'/rest/v1/'+table,headers=service_headers(),params={'select':select,field:'eq.'+event},timeout=20)
 print(table,'HTTP',r.status_code,flush=True)
 if r.ok:
  rows=r.json();print('ROWS',len(rows),'STATES',[(x.get('nome') or x.get('encarregado_nome'),x['situacao']) for x in rows],flush=True)
  Path('tmp/'+table+'_2811.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
 else: print(r.text[:1200],flush=True)
