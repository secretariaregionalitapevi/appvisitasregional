import os,sys,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules.music_events import _read
for table,field in [('musica_evento_presencas','nome'),('musica_ministerio_participacoes','nome')]:
 try:
  rows=_read(table,select='*',**{field:'ilike.*JOSIAS*'})
  print(table,len(rows))
  for row in rows:print({k:row.get(k) for k in ('evento_id','event_id','nome','comum_informada','comum','cargo','roles','situacao','source')})
 except Exception as e:print(table,type(e).__name__,str(e)[:130])
