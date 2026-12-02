import os,sys,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from django.test import RequestFactory
from ColorAdminApp.modules.music_ministry import dashboard_data
names={'ANDERSON VIANA SILVA','JAIRO RIBEIRO DOS SANTOS','MICHEL FRANK BONFIM CHAVES','RENATO LIMA DOS SANTOS','EDUARDO FRANCISCO DE OLIVEIRA','SINESIO ALEXANDRINA'}
r=RequestFactory().get('/',{'ano':'2026','evento':'legado:c552a209-3655-4a3f-a30a-dc150994b96e','cargo':'ENCARREGADO_LOCAL'});r.session={'authenticated':True,'user_id':'verify','user_profile':{'role_id':1,'full_name':'Verificação'}}
d=dashboard_data(r)
for x in d['rows']:
 if x['nome'] in names:print(x['nome'],x['cells'][0]['situacao'],x['cells'][0]['local'])
print('count',d['summary']['people_present'],'pending',d['summary']['pending'])
