"""Conferência solicitada para Israel em janeiro, preservando a lista original."""
import json
from pathlib import Path
from uuid import uuid4
from django.core.cache import cache
from ColorAdminApp.modules.music_events import _read, _invalidate_annual
from ColorAdminApp.modules.music_ministry import _rpc

event = 'ea4fa72a-1316-4cbe-b384-358f08c1d8e3'
person = 'sam:6949089e-27c6-4b7a-ad08-60af4c3ec159'
old = _read('musica_ministerio_legado_conferencias', event_id='eq.' + event, person_key='eq.' + person)
assert len(old) <= 1
folder = Path('tmp/ministry-annual-validation')
folder.mkdir(exist_ok=True)
backup = folder / 'israel_janeiro_antes.json'
if not backup.exists():
    backup.write_text(json.dumps(old, ensure_ascii=False, indent=2), encoding='utf-8')
note = ('Conferência confirmada pelo usuário em 03/12/2026: em janeiro, Israel Tavares, '
        'Vitápolis II, deve constar como Não participou na perspectiva de encarregados locais. '
        'O registro original como músico foi preservado e não comprova participação como encarregado.')
if not old or old[0]['situacao'] != 'SEM_REGISTRO' or old[0]['observacoes'] != note:
    _rpc('musica_ministerio_conferir_legado', {
        'p_evento': event, 'p_pessoa': {'person_key': person, 'nome': 'ISRAEL TAVARES',
            'comum': 'BR-22-3645 - VITÁPOLIS II', 'municipio': 'ITAPEVI',
            'roles': ['ENCARREGADO_LOCAL'], 'situacao': 'SEM_REGISTRO', 'observacoes': note},
        'p_version': old[0]['version'] if old else 0,
        'p_usuario_id': 'codex:correcao-confirmada',
        'p_usuario_nome': 'Correção solicitada pelo responsável'})
cache.set('music-ministry:version:2026', str(uuid4()), 86400)
_invalidate_annual()
saved = _read('musica_ministerio_legado_conferencias', event_id='eq.' + event, person_key='eq.' + person)
assert len(saved) == 1 and saved[0]['situacao'] == 'SEM_REGISTRO'
print('Israel: janeiro conferido como Não participou, com auditoria.')
