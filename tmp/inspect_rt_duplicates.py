import os,django
os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules.music_events import _read
rows=_read('musica_eventos',select='id,titulo,data_evento,tipo,familia,status,created_at',data_evento='eq.2026-11-21')
for r in rows:
 if r['tipo']=='REUNIAO_TECNICA':print({k:r[k] for k in ('id','titulo','data_evento','tipo','familia','status','created_at')})
