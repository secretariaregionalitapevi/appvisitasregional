import os,sys,django
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings');django.setup()
from ColorAdminApp.modules.music_ministry import _sources,_people
from ColorAdminApp.modules.music_ministry_domain import person_matcher,roles_of
from ColorAdminApp.modules.music_events_identity import CommonResolver
from ColorAdminApp.modules.music_events_import import norm
s=_sources(2026,event_id='legado:0c00b334-0ab6-4175-b759-028aef44161f');p=_people(s);m=person_matcher(p)
print('people',[(x['key'],x['nome'],x['comum'],x['roles'],x['aliases']) for x in p if 'JOSIAS FERNANDES GUILHERME' in norm(x['nome'])])
for row in CommonResolver(s['catalog']).records(s['legacy_records']):
 if 'JOSIAS' in norm(row['nome']):print('record',row['nome'],row.get('comum_informada'),row.get('cargo'),row.get('sam_pessoa_id'),[(x['key'],x['nome'],x['comum']) for x in m(row)])


