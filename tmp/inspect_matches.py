import os,sys,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules.music_ministry import _sources,_people
from ColorAdminApp.modules.music_ministry_domain import person_matcher
from ColorAdminApp.modules.music_events_identity import CommonResolver
from ColorAdminApp.modules.music_events_import import norm
s=_sources(2026,event_id='legado:c552a209-3655-4a3f-a30a-dc150994b96e');p=_people(s);m=person_matcher(p)
names={'ANDERSON VIANA SILVA','JAIRO RIBEIRO DOS SANTOS','MICHEL FRANK BONFIM CHAVES','RENATO LIMA DOS SANTOS','EDUARDO FRANCISCO DE OLIVEIRA','SINESIO ALEXANDRINA'}
for row in CommonResolver(s['catalog']).records(s['legacy_records']):
 if norm(row['nome']) in names:
  print(row['nome'],row.get('comum_informada'),[(x['key'],x['nome'],x['comum'],x['roles']) for x in m(row)])
