import os,sys,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules.music_events import _read
ids='dcd5192e-c7a8-442d-8e1d-608cad553c6d,0c00b334-0ab6-4175-b759-028aef44161f,30cbb12b-2fc0-4b3d-8488-32533bcc3596,d6959524-8a12-41d6-aa07-ab035ec9190b'
for x in _read('musica_eventos',select='id,titulo,data_evento,tipo',id='in.('+ids+')'):print(x)
