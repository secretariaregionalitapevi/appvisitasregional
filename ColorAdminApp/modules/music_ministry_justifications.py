"""Import justified absences into an existing meeting without replacing its list."""
import requests
from .music_ministry_domain import history, match_person, code
from .music_events_import import norm


def prepare_justifications(sources, people, event_key, records, scope, mappings=None):
    legacy = event_key.startswith('legado:')
    event_id = event_key.removeprefix('legado:')
    event = next((e for e in sources['legacy_events' if legacy else 'events'] if str(e['id']) == event_id), None)
    if not event:
        raise ValueError('Selecione o encontro que receberá as justificativas.')
    year = int(str(event['data_evento'])[:4])
    current = history(people, sources['events'], sources['entries'], sources['legacy_events'],
        sources['legacy_records'], sources['catalog'], scope,
        {'ano': year, 'evento': event_key, 'cadastro_completo': True}, sources['legacy_reviews'],
        sources.get('legacy_sites', []), sources.get('exclusions', []))
    cells = {alias: cell for row in current['rows'] for alias in row['aliases']
             for cell in row['cells'] if cell['event_id'] == event_key}
    choices = {str(m['row']): m.get('key') for m in mappings or []}
    plan, assigned = [], set()
    for row in records:
        if row.get('situacao') != 'JUSTIFICOU' or not str(row.get('observacoes') or '').strip():
            raise ValueError(f'Linha {row["row"]}: justificativa obrigatória.')
        matches = match_person(row, people)
        chosen = choices.get(str(row['row']))
        matches = [p for p in matches if not chosen or chosen in p['aliases']]
        if not row['common_resolved'] or len(matches) != 1:
            raise ValueError(f'Linha {row["row"]}: nome e comum não identificam um único cadastro. Corrija a planilha.')
        person = matches[0]
        if person['key'] in assigned:
            raise ValueError(f'Linha {row["row"]}: a pessoa está repetida na planilha.')
        assigned.add(person['key'])
        cell = next((cells[a] for a in person['aliases'] if a in cells), None)
        if not cell:
            raise ValueError(f'Linha {row["row"]}: registro excluído ou fora do escopo do encontro.')
        if code(cell['comum']) != code(row['comum']) or not set(row['roles']).intersection(cell['roles']):
            raise ValueError(f'Linha {row["row"]}: comum ou cargo divergem do registro deste encontro.')
        if cell['situacao'] == 'PRESENTE':
            action = 'presente'
        elif cell['situacao'] == 'JUSTIFICOU' and norm(cell.get('observacoes')) == norm(row['observacoes']):
            action = 'existente'
        else:
            action = 'salvar'
        plan.append({'row': row['row'], 'nome': person['nome'], 'action': action,
            'legacy': legacy, 'event_id': event_id, 'version': cell['version'],
            'person': {'person_key': cell.get('person_key') or person['key'], 'nome': person['nome'],
                       'comum': row['comum'], 'municipio': row['municipio'], 'roles': row['roles'],
                       'situacao': 'JUSTIFICOU', 'observacoes': row['observacoes']}})
    return plan


def save_justifications(plan, rpc, identity, actor):
    saved, existing, conflicts, errors = [], [], [], []
    for item in plan:
        if item['action'] == 'presente':
            conflicts.append(item['nome'])
            continue
        if item['action'] == 'existente':
            existing.append(item['nome'])
            continue
        person = item['person']
        try:
            if item['legacy']:
                rpc('musica_ministerio_conferir_legado', {'p_evento': item['event_id'],
                    'p_pessoa': person, 'p_version': item['version'],
                    'p_usuario_id': identity, 'p_usuario_nome': actor})
            else:
                rpc('musica_ministerio_conferir', {'p_evento': item['event_id'],
                    'p_pessoa': person['person_key'], 'p_situacao': 'JUSTIFICOU',
                    'p_observacoes': person['observacoes'], 'p_version': item['version'],
                    'p_usuario_id': identity, 'p_usuario_nome': actor})
            saved.append(item['nome'])
        except (ValueError, requests.RequestException):
            errors.append(item['nome'])
    return {'saved': saved, 'existing': existing, 'conflicts': conflicts, 'errors': errors}
