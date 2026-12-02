import os,sys,json
from pathlib import Path
from openpyxl import load_workbook
sys.path.insert(0,os.getcwd())
os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django
django.setup()
from ColorAdminApp.modules import music_ministry as m
from ColorAdminApp.modules.music_events_import import norm
legacy,own=m._event_catalog(2026)
events=[('legado:'+str(e['id']),e) for e in legacy if str(e['data_evento'])=='2026-11-28']+[(str(e['id']),e) for e in own if str(e['data_evento'])=='2026-11-28']
print('TARGET EVENTS',json.dumps(events,ensure_ascii=True),flush=True)
events=[(key,event) for key,event in events if event.get('tipo')=='REUNIAO_TECNICA']
if len(events)!=1:raise SystemExit('Expected one meeting on 28 November')
key,event=events[0]
sources=m._sources(2026,event_id=key)
people=m._people(sources)
w=load_workbook(Path.home()/'Downloads'/'Lista_de_Justificativas.xlsx',read_only=True,data_only=True)
records=[dict(zip(['nome','comum','municipio','cargo','justificativa'],r)) for r in w.active.iter_rows(min_row=2,values_only=True) if r[0]]
from ColorAdminApp.modules.music_ministry_domain import code,history
result=history(people,sources['events'],sources['entries'],sources['legacy_events'],sources['legacy_records'],sources['catalog'],{'level':'regional'},{'ano':2026,'evento':key,'cargo':'ENCARREGADO_LOCAL'},sources['legacy_reviews'],sources.get('legacy_sites',[]),sources.get('exclusions',[]))
for row in records:
 candidates=[p for p in people if code(p['comum'])==code(row['comum']) and norm(p['nome'])==norm(row['nome'])]
 row['candidates']=[{'key':p['key'],'nome':p['nome'],'comum':p['comum'],'roles':p['roles']} for p in candidates]
 row['cells']=[c for p in result['rows'] if any(p['key']==x['key'] or x['key'] in p['aliases'] for x in candidates) for c in p['cells']]
 print('MATCH',json.dumps(row,ensure_ascii=True),flush=True)
Path('tmp/justifications_2811_preflight.json').write_text(json.dumps({'event_key':key,'event':event,'sources':sources,'records':records,'history':result},ensure_ascii=False,default=str),encoding='utf-8')
print('SUMMARY',len(people),len(result['rows']),result['summary'],flush=True)
