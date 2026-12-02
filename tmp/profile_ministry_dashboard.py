import os,sys,time,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules import music_ministry as m
from django.test import RequestFactory
legacy,own=m._event_catalog(2026); recent=sorted([('legado:'+str(e['id']),e['data_evento']) for e in legacy]+[(str(e['id']),e['data_evento']) for e in own],key=lambda x:x[1])[-1][0]
r=RequestFactory().get('/musica/acompanhamento/',{'ano':'2026','evento':recent,'cargo':'ENCARREGADO_LOCAL'});r.session={'authenticated':True,'user_id':'test','user_profile':{'role_id':1,'full_name':'Teste'}}
for label,call in [('sources',lambda:m._sources(2026,True,recent)),('dashboard',lambda:m.dashboard_data(r))]:
 t=time.monotonic();result=call();print(label,round(time.monotonic()-t,2),'rows',len(result.get('rows',[])))
