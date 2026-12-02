import os,sys,json
from pathlib import Path
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from ColorAdminApp.modules import music_ministry as m
from ColorAdminApp.modules.music_ministry_domain import parse_meeting,history
from ColorAdminApp.modules.music_ministry_justifications import prepare_justifications
d=json.loads(Path('tmp/justifications_2811_preflight.json').read_text(encoding='utf-8'));s=d['sources']
parsed=parse_meeting((Path.home()/'Downloads'/'Lista_de_Justificativas.xlsx').read_bytes(),s['catalog'])
plan=prepare_justifications(s,m._people(s),d['event_key'],parsed['records'],{'level':'regional'})
print('PLAN',len(plan),[(p['nome'],p['action']) for p in plan])
r=history(m._people(s),s['events'],s['entries'],s['legacy_events'],s['legacy_records'],s['catalog'],{'level':'regional'},{'ano':2026,'evento':d['event_key'],'cargo':'ENCARREGADO_LOCAL','cadastro_completo':True},s['legacy_reviews'],s.get('legacy_sites',[]),s.get('exclusions',[]))
print('COMPLETE',len(r['rows']),r['summary'])
Path('tmp/justifications_2811_plan.json').write_text(json.dumps(plan,ensure_ascii=False),encoding='utf-8')
