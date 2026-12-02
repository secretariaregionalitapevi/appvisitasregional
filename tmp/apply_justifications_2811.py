import os,sys,json
from pathlib import Path
from uuid import uuid4
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from django.core.cache import cache
from ColorAdminApp.modules import music_ministry as m
from ColorAdminApp.modules.music_ministry_domain import parse_meeting
from ColorAdminApp.modules.music_ministry_justifications import prepare_justifications,save_justifications
event_key='legado:c552a209-3655-4a3f-a30a-dc150994b96e'
s=m._sources(2026,refresh=True,event_id=event_key)
parsed=parse_meeting((Path.home()/'Downloads'/'Lista_de_Justificativas.xlsx').read_bytes(),s['catalog'])
plan=prepare_justifications(s,m._people(s),event_key,parsed['records'],{'level':'regional'})
assert len(plan)==18
assert sum(p['action']=='presente' for p in plan)==1
assert next(p['nome'] for p in plan if p['action']=='presente')=='GABRIEL DE LIMA CESAR BENTO'
result=save_justifications(plan,m._rpc,'codex:importacao-justificativas','Codex - importacao solicitada pelo usuario')
cache.set('music-ministry:version:2026',str(uuid4()),86400)
Path('tmp/justifications_2811_saved.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8')
print(json.dumps(result,ensure_ascii=True),flush=True)
keys=[p['person']['person_key'] for p in plan if p['action']!='presente']
rows=m.music_events._read('musica_ministerio_legado_conferencias',event_id='eq.'+event_key.removeprefix('legado:'),person_key='in.('+','.join(keys)+')')
assert len(rows)==17
assert all(r['situacao']=='JUSTIFICOU' for r in rows)
Path('tmp/justifications_2811_verified.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
print('VERIFIED',len(rows),flush=True)
