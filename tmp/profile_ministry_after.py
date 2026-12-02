import os,sys,time,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules import music_ministry as m
legacy,own=m._event_catalog(2026);ids=['legado:'+str(e['id']) for e in sorted(legacy,key=lambda e:e['data_evento'],reverse=True)[:2]]
for event_id in ids:
 t=time.monotonic();sources=m._sources(2026,False,event_id);print(event_id[:12],round(time.monotonic()-t,2),len(sources['legacy_events']))
