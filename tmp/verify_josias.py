import os,sys,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from django.test import RequestFactory
from ColorAdminApp.modules.music_ministry import dashboard_data
r=RequestFactory().get('/',{'ano':'2026','evento':'legado:0c00b334-0ab6-4175-b759-028aef44161f','cargo':''});r.session={'authenticated':True,'user_id':'verify','user_profile':{'role_id':1,'full_name':'Verificação'}}
d=dashboard_data(r)
for x in d['rows']:
 if x['nome']=='JOSIAS FERNANDES GUILHERME':print(x['nome'],x['cells'][0]['situacao'],x['roles'])
