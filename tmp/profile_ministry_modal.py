import os, sys, time, django
sys.path.insert(0,os.getcwd())
os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
django.setup()
from ColorAdminApp.modules import music_ministry as m
original=m.music_events._read
def timed(table,**kw):
 t=time.monotonic()
 try:return original(table,**kw)
 finally:print(table,round(time.monotonic()-t,2),flush=True)
m.music_events._read=timed
legacy,own=m._event_catalog(2026)
recent=sorted([('legado:'+str(e['id']),str(e['data_evento'])) for e in legacy]+[(str(e['id']),str(e['data_evento'])) for e in own],key=lambda x:x[1])[-1][0]
t=time.monotonic()
m._sources(2026,False,recent)
print('total',round(time.monotonic()-t,2),flush=True)
