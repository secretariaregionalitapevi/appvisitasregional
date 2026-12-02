import os,sys,django
sys.path.insert(0,os.getcwd())
os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules.music_events import _read
from ColorAdminApp.modules.access_control import common_catalog
r=_read('musica_eventos',select='*',id='eq.c552a209-3655-4a3f-a30a-dc150994b96e')
print('event',r)
s=_read('musica_evento_locais',select='id,nome,municipio',evento_id='eq.c552a209-3655-4a3f-a30a-dc150994b96e')
print('sites',s)
for c in common_catalog():
 if any(x in c['comum'] for x in ('BR-22-3911','BR-22-4006')):print('common',c)


