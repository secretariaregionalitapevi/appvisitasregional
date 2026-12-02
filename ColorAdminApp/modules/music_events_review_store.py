"""Compatibility for per-common storage, preserving individual review metadata."""
import json

import requests
from django.conf import settings

from .access_control import service_headers
from .music_events_import import norm


def missing_person_column(response):
    if not isinstance(response.status_code, int) or response.status_code < 400:
        return False
    try:
        error = response.json()
    except ValueError:
        return False
    return (isinstance(error, dict) and error.get('code') in {'42703', 'PGRST204'}
            and 'encarregado_nome' in json.dumps(error))


def save_grouped_review(event_id, common_key, payload, existing_rows):
    from .music_events_justifications import metadata, pack_metadata
    if len(existing_rows) > 1:
        raise ValueError('A estrutura desta comum mudou. Atualize a lista antes de salvar.')
    prior = existing_rows[0] if existing_rows else None
    previous = metadata(prior.get('observacoes')) if prior else {}
    people = [dict(person) for person in previous.get('pessoas', [])]
    if prior and not people:
        name = prior.get('encarregado_nome') or previous.get('nome')
        if name:
            people.append({'nome': name, 'situacao': prior['situacao'], 'local_id': prior.get('local_id'),
                           'motivo': previous.get('motivo') or prior.get('observacoes') or ''})
        elif prior['situacao'] == 'PRESENTE':
            raise ValueError('Identifique o encarregado da presença anterior antes de alterar esta comum.')
    incoming = metadata(payload.get('observacoes'))
    person = {**incoming, 'nome': payload['encarregado_nome'], 'situacao': payload['situacao'],
              'local_id': payload.get('local_id'), 'motivo': incoming.get('motivo') or payload.get('observacoes') or ''}
    index = next((i for i, old in enumerate(people) if norm(old.get('nome')) == norm(person['nome'])), None)
    if index is None:
        people.append(person)
    else:
        people[index] = {**people[index], **person, 'excluida': False}
    active = [p for p in people if not p.get('excluida')]
    representative = next((p for p in active if p['situacao'] == 'PRESENTE'), None)
    representative = representative or next((p for p in active if p['situacao'] == 'JUSTIFICOU'), person)
    notes = pack_metadata({**previous, **incoming, 'pessoas': people,
                           'nome': ' / '.join(p['nome'] for p in active),
                           'motivo': ' | '.join(dict.fromkeys(p.get('motivo', '') for p in active))})
    safe = {key: value for key, value in payload.items() if key not in {
        'encarregado_nome', 'evento_id', 'comum_chave', 'created_by_user_id', 'created_by_name'}}
    safe.update(situacao=representative['situacao'], local_id=representative.get('local_id'), observacoes=notes)
    params = None
    if prior:
        params = {'id': 'eq.' + prior['id'], 'evento_id': 'eq.' + str(event_id)}
        if prior.get('updated_at'):
            params['updated_at'] = 'eq.' + prior['updated_at']
        method = requests.patch
    else:
        safe.update(evento_id=str(event_id), comum_chave=common_key,
                    created_by_user_id=payload['created_by_user_id'], created_by_name=payload['created_by_name'])
        method = requests.post
    response = method(settings.SUPABASE_URL + '/rest/v1/musica_evento_encarregados',
        headers=service_headers('return=representation'), json=safe, params=params, timeout=15)
    response.raise_for_status()
    if not response.json():
        raise ValueError('A conferência mudou durante a gravação. Atualize a lista e tente novamente.')
    return response


def ministry_reviews(events, read):
    from .music_ministry_domain import code, removed_from_tracking
    from .music_events_justifications import display_note
    rows = []
    for start in range(0, len(events), 40):
        ids = ','.join(str(e['id']) for e in events[start:start + 40])
        try:
            rows.extend(read('musica_ministerio_legado_conferencias', event_id='in.(' + ids + ')',
                             order='event_id.asc,person_key.asc'))
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                continue
            raise
    result = []
    states = {'PRESENTE': 'PRESENTE', 'JUSTIFICOU': 'JUSTIFICOU', 'SEM_REGISTRO': 'NAO_JUSTIFICOU'}
    for row in rows:
        if 'ENCARREGADO_LOCAL' not in row.get('roles', []) or row['situacao'] not in states or removed_from_tracking(row):
            continue
        result.append({**row, 'evento_id': str(row['event_id']), 'comum_chave': code(row['comum']),
            'comum_nome': row['comum'], 'encarregado_nome': row['nome'], 'situacao': states[row['situacao']],
            'local_id': None, 'observacoes': display_note(row.get('observacoes'))})
    return result


def merge_reviews(rows):
    """One person per event/common; latest stored review wins across both screens."""
    result = {}
    for row in rows:
        key = (str(row['evento_id']), row['comum_chave'], norm(row.get('encarregado_nome')))
        prior = result.get(key)
        if prior is None or str(row.get('updated_at') or '') > str(prior.get('updated_at') or ''):
            result[key] = row
    return list(result.values())


def legacy_ministry_entries(conferences, people, existing):
    """Project named event reviews into tracking using stable registered identities."""
    from .music_events_justifications import metadata, display_note
    from .music_ministry_domain import code, person_matcher
    states = {'PRESENTE': 'PRESENTE', 'JUSTIFICOU': 'JUSTIFICOU',
              'NAO_JUSTIFICOU': 'SEM_REGISTRO', 'NAO_INFORMADO': 'SEM_DADOS'}
    match = person_matcher(people)
    result = {(str(row['event_id']), row['person_key']): row for row in existing}
    for group in conferences:
        info = metadata(group.get('observacoes'))
        individuals = info.get('pessoas') or [{'nome': group.get('encarregado_nome') or info.get('nome'),
            'situacao': group['situacao'], 'motivo': display_note(group.get('observacoes'))}]
        for individual in individuals:
            name = individual.get('nome')
            state = 'NAO_JUSTIFICOU' if individual.get('excluida') else individual.get('situacao') or group['situacao']
            if not name or state not in states:
                continue
            common = group.get('comum_nome') or group['comum_chave']
            prior = next((row for row in existing if str(row['event_id']) == str(group['evento_id'])
                and code(row['comum']) == code(group['comum_chave']) and norm(row['nome']) == norm(name)), None)
            candidates = match({'nome': name, 'comum': group['comum_chave']})
            if prior is None and len(candidates) != 1:
                continue
            identity = prior['person_key'] if prior else candidates[0]['key']
            key = (str(group['evento_id']), identity)
            if prior and str(prior.get('updated_at') or '') >= str(group.get('updated_at') or ''):
                continue
            result[key] = {**(prior or {}), 'event_id': str(group['evento_id']), 'person_key': identity,
                'nome': name, 'comum': common, 'municipio': group['municipio'], 'roles': ['ENCARREGADO_LOCAL'],
                'situacao': states[state], 'observacoes': individual.get('motivo') or '',
                'version': prior.get('version', 0) if prior else 0, 'updated_at': group.get('updated_at', '')}
    return list(result.values())
