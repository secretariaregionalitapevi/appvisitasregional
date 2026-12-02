import os,sys,django,requests
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules.music_events import _read
try:
 _read('musica_ministerio_presencas_excluidas',select='event_id',limit=1)
 print('tabela_disponivel')
except requests.HTTPError as exc:
 print('status',exc.response.status_code)
