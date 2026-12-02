import os,sys,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,os.getcwd());os.environ.setdefault('DJANGO_SETTINGS_MODULE','ColorAdmin.settings')
import django;django.setup()
from django.core.cache import cache
from django.test import RequestFactory
from uuid import uuid4
from ColorAdminApp.modules import music_events as e
from ColorAdminApp.modules.music_events_review_store import save_grouped_review
from ColorAdminApp.modules.music_events_justifications import pack_metadata,individual_items
from ColorAdminApp.modules.music_events_import import norm
event_id='c552a209-3655-4a3f-a30a-dc150994b96e'
legacy=e._read('musica_ministerio_legado_conferencias',event_id='eq.'+event_id,situacao='eq.JUSTIFICOU')
print('CURRENT_JUSTIFICATIONS',len(legacy),[(r['nome'],r['situacao']) for r in legacy],flush=True)
assert len(legacy)==17
assert not any('GABRIEL' in r['nome'] for r in legacy)
