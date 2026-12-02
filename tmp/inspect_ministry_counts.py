import os,sys,django,collections
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules.music_events import _read
rows=_read('musica_eventos',select='id,titulo,data_evento,tipo,familia,status',data_evento='eq.2026-11-28')
for e in rows:
 rec=_read('musica_evento_presencas',select='id,cargo,situacao',evento_id='eq.'+e['id'])
 print('event',e['id'],e['tipo'],e['familia'],e['status'],'records',len(rec),'situations',dict(collections.Counter(r['situacao'] for r in rec)))
