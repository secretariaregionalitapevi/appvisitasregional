import os,sys,time,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from django.test import RequestFactory
from ColorAdminApp.modules.music_ministry import dashboard_data
r=RequestFactory().get('/musica/acompanhamento/',{'ano':'2026','inicial':'1','cargo':''});r.session={'authenticated':True,'user_id':'verify','user_profile':{'role_id':1,'full_name':'Verificação'}}
t=time.monotonic();d=dashboard_data(r)
print('seconds',round(time.monotonic()-t,2),'selected',d['filters']['evento'],'catalog',len(d['catalog_events']),'records',d['source_records'],'identified',d['summary']['people_present'],'pending',d['summary']['pending'],'unmatched',d['unmatched'])
