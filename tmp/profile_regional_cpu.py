import os,sys,time,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from django.test import RequestFactory
from ColorAdminApp.modules import music_events as m
old=m._read
def read(table,**kw):
 t=time.monotonic()
 try:
  rows=old(table,**kw)
  print(table,round(time.monotonic()-t,2),len(rows),flush=True)
  return rows
 except Exception as exc:
  print(table,type(exc).__name__,flush=True)
  raise
m._read=read
r=RequestFactory().get('/',{'categoria':'ENSAIO_REGIONAL','inicial':'1'});r.session={}
t=time.monotonic()
import cProfile,pstats
prof=cProfile.Profile()
with patch.object(m,'user_scope',return_value={'level':'regional'}):
 prof.enable()
 d=m.dashboard_data(r,include_history=False)
 prof.disable()
pstats.Stats(prof).sort_stats('tottime').print_stats(18)
pstats.Stats(prof).sort_stats('cumulative').print_stats(22)
Path('tmp/events_regional_initial.json').write_text(json.dumps(d,ensure_ascii=False,default=str),encoding='utf-8')
print('TOTAL',round(time.monotonic()-t,2),'EVENTS',len(d['events']),'TOTALS',d['totals'],flush=True)
