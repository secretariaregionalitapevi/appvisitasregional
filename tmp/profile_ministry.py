import os,sys,time,collections,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules import music_ministry as m
from django.core.cache import cache
original=m.music_events._read; logs=[]
def timed(table,**kw):
 t=time.monotonic();rows=original(table,**kw);logs.append((table,round(time.monotonic()-t,2),len(rows)));return rows
m.music_events._read=timed
start=time.monotonic();sources=m._sources(2026,True,'legado:missing')
print('total',round(time.monotonic()-start,2),'tables',sorted(logs,key=lambda x:-x[1])[:12])
