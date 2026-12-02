"""Withdraw any displayed participant using the existing versioned, audited RPCs."""
from concurrent.futures import ThreadPoolExecutor

import requests

from .music_ministry_domain import REMOVAL_NOTE


def withdraw_participants(selected, event_id, legacy, rpc, identity, actor):
    def withdraw(item):
        row, cell = item
        person_key = cell.get('person_key') or row['key']
        note = (REMOVAL_NOTE + '\n' + str(cell.get('observacoes') or ''))[:1000]
        payload = {'p_evento': event_id, 'p_version': cell.get('version', 0),
                   'p_usuario_id': identity, 'p_usuario_nome': actor}
        try:
            if legacy:
                payload['p_pessoa'] = {'person_key': person_key, 'nome': row['nome'],
                    'comum': cell.get('comum') or row['comum'],
                    'municipio': cell.get('municipio') or row['municipio'],
                    'roles': cell.get('roles') or row['roles'],
                    'situacao': 'NAO_APLICA', 'observacoes': note}
                rpc('musica_ministerio_conferir_legado', payload)
            else:
                payload.update(p_pessoa=person_key, p_situacao='NAO_APLICA', p_observacoes=note)
                rpc('musica_ministerio_conferir', payload)
            return None
        except (ValueError, requests.RequestException):
            return row['nome']

    with ThreadPoolExecutor(max_workers=min(4, len(selected))) as executor:
        failures = [name for name in executor.map(withdraw, selected) if name]
    return {'excluded': len(selected) - len(failures), 'failed': failures}
