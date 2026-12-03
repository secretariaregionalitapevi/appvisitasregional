"""Histórico individual: evidência nominal e público confirmado por encontro."""
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from io import BytesIO
import re
from uuid import NAMESPACE_URL, uuid5

from openpyxl import load_workbook

from .access_control import can_access
from .music_events_calendar import regular_destinations
from .music_events_dashboard import REGIONAL, code, regional_city
from .music_events_identity import CommonResolver
from .music_events_import import norm

TITLE = 'Acompanhamento'
ROLES = {'ENCARREGADO_LOCAL': 'Encarregado Local', 'ENCARREGADO_REGIONAL': 'Encarregado Regional',
         'EXAMINADORA': 'Examinadora', 'SECRETARIO_MUSICA': 'Secretário da Música',
         'SECRETARIA_MUSICA': 'Secretária da Música', 'SECRETARIO_GEM': 'Secretário do GEM',
         'SECRETARIO_A_MUSICA': 'Secretário(a) da Música',
         'SECRETARIA_GEM': 'Secretária do GEM', 'INSTRUTOR': 'Instrutor', 'INSTRUTORA': 'Instrutora',
         'ANCIAO': 'Ancião', 'COOPERADOR': 'Cooperador'}
AUXILIARY_ROLES = {'SECRETARIO_MUSICA', 'SECRETARIA_MUSICA', 'SECRETARIO_A_MUSICA', 'SECRETARIO_GEM', 'SECRETARIA_GEM', 'INSTRUTOR', 'INSTRUTORA'}
KINDS = {'REUNIAO_MINISTERIO': 'Reunião do Ministério da Música', 'ENSAIO_REGIONAL': 'Ensaio regional',
         'ENSAIO_MUNICIPAL': 'Ensaio municipal', 'REUNIAO_TECNICA': 'Reunião técnica',
         'CAPACITACAO': 'Capacitação técnica'}
STATES = {'PRESENTE': 'Presente', 'JUSTIFICOU': 'Justificou', 'SEM_REGISTRO': 'Não participou',
          'CONFERIR': 'Conferência pendente', 'SEM_DADOS': 'Sem dados', 'NAO_APLICA': 'Não se aplica'}
VERIFIED = {'PRESENTE', 'JUSTIFICOU', 'SEM_REGISTRO'}
REMOVAL_NOTE = '[EXCLUIDO_DO_ACOMPANHAMENTO]'
CONSOLIDATED_MEETING_DATE = '2026-11-28'


def consolidated_meeting(legacy_events, own_events):
    """Identifica somente o encontro de Itapevi confirmado entre as duas fontes."""
    legacy = [event for event in legacy_events
              if str(event.get('data_evento', ''))[:10] == CONSOLIDATED_MEETING_DATE
              and re.sub(r'\s*[·-]?\s*28/11/2026\s*$', '', norm(event.get('titulo'))).strip() == 'REUNIAO TECNICA'
              and event.get('tipo') == 'REUNIAO_TECNICA'
              and event.get('status') != 'RASCUNHO']
    own = [event for event in own_events
           if str(event.get('data_evento', ''))[:10] == CONSOLIDATED_MEETING_DATE
           and norm(event.get('titulo')) == 'REUNIAO GERAL DA MUSICA (ITAPEVI)'
           and event.get('tipo') == 'REUNIAO_MINISTERIO']
    if len(legacy) != 1 or len(own) != 1:
        return None
    return legacy[0], own[0]


def ministry_event_options(legacy_events, own_events):
    """Lista apresentada no acompanhamento, mantendo os IDs de origem intactos."""
    pair = consolidated_meeting(legacy_events, own_events)
    legacy_ids = {str(pair[0]['id'])} if pair else set()
    own_ids = {str(pair[1]['id'])} if pair else set()
    events = [{'id': 'legado:' + str(event['id']), 'date': str(event['data_evento']),
               'titulo': event.get('titulo') or '', 'local': event.get('local') or '',
               'source_event_ids': ['legado:' + str(event['id'])]} for event in legacy_events
              if str(event['id']) not in legacy_ids and event.get('status') != 'RASCUNHO']
    events += [{'id': str(event['id']), 'date': str(event['data_evento']),
                'titulo': event.get('titulo') or '', 'local': event.get('local') or '',
                'source_event_ids': [str(event['id'])]} for event in own_events
               if str(event['id']) not in own_ids]
    if pair:
        legacy, own = pair
        events.append({'id': str(own['id']), 'date': str(own['data_evento']),
                       'titulo': 'Reunião Geral da Música', 'local': 'Itapevi',
                       'source_event_ids': ['legado:' + str(legacy['id']), str(own['id'])]})
    return sorted(events, key=lambda event: (event['date'], event['titulo'], event['id']), reverse=True)


def select_ministry_events(legacy_events, own_events, event_id):
    """Carrega ambas as fontes quando o seletor escolhe o encontro consolidado."""
    pair = consolidated_meeting(legacy_events, own_events)
    if pair and event_id in {'legado:' + str(pair[0]['id']), str(pair[1]['id'])}:
        return [pair[0]], [pair[1]]
    if event_id.startswith('legado:'):
        return ([event for event in legacy_events if 'legado:' + str(event['id']) == event_id], [])
    if event_id:
        return [], [event for event in own_events if str(event['id']) == event_id]
    return legacy_events, own_events


def removed_from_tracking(item):
    return item.get('situacao') == 'NAO_APLICA' and str(item.get('observacoes') or '').startswith(REMOVAL_NOTE)


def roles_of(value):
    value = norm(value)
    result = []
    for key, label in ROLES.items():
        if key in AUXILIARY_ROLES:
            if key == 'SECRETARIO_A_MUSICA':
                match = bool(re.search(r'\bSECRETARIO\s*\(\s*A\s*\)\s+(?:(?:DA|DO|DE)\s+)?MUSICA\b', value))
            elif key.startswith('SECRETARI'):
                gender = 'SECRETARIA' if key.startswith('SECRETARIA_') else 'SECRETARIO'
                area = r'(?:MUSICA|MUSICAL)' if key.endswith('MUSICA') else r'(?:GEM|GRUPO DE ESTUDOS MUSICAIS)'
                match = bool(re.search(r'\b' + gender + r'\s+(?:(?:DA|DO|DE)\s+)?' + area + r'\b', value))
            else:
                match = bool(re.search(r'\b' + key + r'\b', value))
        elif key == 'COOPERADOR':
            match = 'COOPERADOR' in value
        else:
            match = norm(label) in value
        if match:
            result.append(key)
    if 'SECRETARIO_MUSICA' in result or 'SECRETARIA_MUSICA' in result:
        result = [r for r in result if r != 'SECRETARIO_A_MUSICA']
    return result


def specific_secretary_roles(roles):
    result = set(roles)
    if result.intersection({'SECRETARIO_MUSICA', 'SECRETARIA_MUSICA'}):
        result.discard('SECRETARIO_A_MUSICA')
    return sorted(result)


def roster(registry, members, catalog):
    """IDs de origem preservados; conciliação entre cadastros exige chave composta única."""
    from .music_registry_current import current_members
    from .music_conductor_identity import conductor_name
    from .music_conductor_identity import conductor_name
    original_members = {str(m['id']): m for m in members if m.get('id')}
    mapped_members = []
    for member in current_members(registry, members):
        original = original_members.get(str(member.get('id')), {})
        auxiliary = [ROLES[key] for key in roles_of(original.get('cargo_outros')) if key in AUXILIARY_ROLES
                     and norm(original.get('status')) not in {'INATIVO', 'EXCLUIR'}]
        mapped_members.append({**member, 'cargo_outros': ' / '.join(filter(None, [member.get('cargo_outros'), *auxiliary]))})
    members = mapped_members
    resolver, people = CommonResolver(catalog), []
    for source, rows in [('sam', registry), ('irmandade', members)]:
        for row in rows:
            if norm(row.get('status')) in {'INATIVO', 'EXCLUIR'} or not row.get('id'):
                continue
            roles = roles_of(row.get('cargo_ministerio') if source == 'sam' else row.get('cargo_outros'))
            common = resolver.resolve(row.get('codigo_comum') or row.get('comum_congregacao') or row.get('comum'),
                                      row.get('municipio') or row.get('cidade'))
            name = conductor_name(
                str(row.get('nome_aluno') or row.get('nome') or '').strip(),
                code(common['comum']) if common else '',
            )
            if not roles or not common or not name or regional_city(common['cidade']) not in REGIONAL:
                continue
            from .music_events_registry import instrument_family
            families = [instrument_family(row['instrumento'])] if row.get('instrumento') else []
            people.append({'key': f'{source}:{row["id"]}', 'aliases': [f'{source}:{row["id"]}'],
                           'nome': name, 'comum': common['comum'], 'municipio': regional_city(common['cidade']),
                           'roles': roles, 'source': source, 'families': families})
    by_signature = defaultdict(list)
    for person in people:
        by_signature[(norm(person['nome']), code(person['comum']), tuple(sorted(set(person['roles']) - AUXILIARY_ROLES)))].append(person)
    result = []
    for group in by_signature.values():
        if len(group) == 2 and {p['source'] for p in group} == {'sam', 'irmandade'}:
            preferred = next(p for p in group if p['source'] == 'irmandade')
            preferred['aliases'] = [alias for p in group for alias in p['aliases']]
            preferred['families'] = sorted({family for p in group for family in p['families']})
            preferred['roles'] = sorted({role for p in group for role in p['roles']})
            if set(preferred['roles']).intersection({'SECRETARIO_MUSICA', 'SECRETARIA_MUSICA'}):
                preferred['roles'] = [r for r in preferred['roles'] if r != 'SECRETARIO_A_MUSICA']
            result.append(preferred)
        else:
            result.extend(group)
    merged = []
    for person in result:
        signature = (norm(person['nome']), code(person['comum']), tuple(sorted(set(person['roles']) - AUXILIARY_ROLES)))
        matches = [other for other in merged
                   if (norm(other['nome']), code(other['comum']), tuple(sorted(set(other['roles']) - AUXILIARY_ROLES))) == signature]
        if not matches:
            merged.append(person)
            continue
        existing = matches[0]
        existing['aliases'] = list(dict.fromkeys([*existing['aliases'], *person['aliases']]))
        existing['families'] = sorted(set(existing.get('families', [])) | set(person.get('families', [])))
        existing['roles'] = sorted(set(existing['roles']) | set(person['roles']))
        # For confirmed aliases, keep the canonical registry record whenever present.
        if person['key'] == 'sam:4a3a23b8-a665-4ac9-99db-f9af2667b3f8':
            existing['key'] = person['key']
            existing['nome'] = person['nome']
            existing['source'] = person['source']
    return sorted(merged, key=lambda p: (norm(p['municipio']), norm(p['nome']), p['key']))


def match_person(row, people):
    aliases = {f'sam:{row["sam_pessoa_id"]}'} if row.get('sam_pessoa_id') else set()
    if row.get('person_key'):
        aliases.add(row['person_key'])
    exact = [p for p in people if aliases.intersection(p['aliases'])]
    if len(exact) == 1:
        return exact
    return [p for p in people if norm(row.get('nome')) in {norm(name) for name in [p['nome'], *p.get('confirmed_names', [])]}
            and code(p['comum']) == code(row.get('comum') or row.get('comum_codigo') or row.get('comum_informada'))]


def person_matcher(people):
    aliases, names = defaultdict(list), defaultdict(list)
    for person in people:
        for alias in person['aliases']:
            aliases[alias].append(person)
        for name in {norm(name) for name in [person['nome'], *person.get('confirmed_names', [])]}:
            commons = {code(person['comum'])} | {code(value) for row in person.get('transitions', [])
                       if row['campo'] == 'comum_congregacao' for value in (row['anterior'], row['posterior']) if value}
            for common in commons:
                names[(name, common)].append(person)
    def match(row):
        keys = [f'sam:{row["sam_pessoa_id"]}'] if row.get('sam_pessoa_id') else []
        if row.get('person_key'):
            keys.append(row['person_key'])
        exact = {p['key']: p for key in keys for p in aliases.get(key, [])}
        if len(exact) == 1:
            return list(exact.values())
        return names.get((norm(row.get('nome')), code(row.get('comum') or row.get('comum_codigo') or row.get('comum_informada'))), [])
    return match


def include_directory(people, directory, confirmed_entries=()):
    people = [dict(p, aliases=list(p['aliases']), confirmed_names=list(p.get('confirmed_names', []))) for p in people]
    known = {alias for person in people for alias in person['aliases']}
    by_identity = defaultdict(list)
    for person in people:
        by_identity[(norm(person['nome']), code(person['comum']))].append(person)
    for entry in directory:
        if not entry['roles']:
            continue
        if entry['person_key'] not in known:
            identity = (norm(entry['nome']), code(entry['comum']))
            candidates = by_identity[identity]
            if len(candidates) == 1:
                candidates[0]['aliases'].append(entry['person_key'])
                candidates[0]['roles'] = specific_secretary_roles(set(candidates[0]['roles']) | set(entry['roles']))
            else:
                person = {'key': entry['person_key'], 'aliases': [entry['person_key']], 'nome': entry['nome'],
                          'comum': entry['comum'], 'municipio': regional_city(entry['municipio']),
                          'roles': entry['roles'], 'source': 'arquivo', 'families': [], 'confirmed_names': []}
                people.append(person)
                by_identity[identity].append(person)
            known.add(entry['person_key'])
    indexed = {alias: person for person in people for alias in person['aliases']}
    linked = set()
    for entry in confirmed_entries:
        canonical = entry.get('source', {}).get('canonical_person_key')
        if canonical in indexed:
            person = indexed[canonical]
            if entry['person_key'] not in person['aliases']:
                person['aliases'].append(entry['person_key'])
            if entry['nome'] not in person['confirmed_names']:
                person['confirmed_names'].append(entry['nome'])
            if indexed.get(entry['person_key']) is not person:
                linked.add(entry['person_key'])
    return [p for p in people if p['key'] not in linked]


def parse_meeting(content, catalog):
    if len(content) > 15 * 1024 * 1024:
        raise ValueError('Selecione uma planilha de até 15 MB.')
    from zipfile import ZipFile
    try:
        with ZipFile(BytesIO(content)) as archive:
            if sum(info.file_size for info in archive.infolist()) > 80 * 1024 * 1024:
                raise ValueError('Planilha descompactada excede o limite permitido.')
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=False)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError('Não foi possível ler o arquivo Excel.') from exc
    digest, resolver = sha256(content).hexdigest(), CommonResolver(catalog)
    result, selected_sheet, suggested_date = [], None, None
    import_kind = 'presencas'
    try:
        for sheet in workbook:
            columns = None
            for index, cells in enumerate(sheet.iter_rows(), 1):
                values = [cell.value for cell in cells]
                labels = {norm(value): col for col, value in enumerate(values) if value is not None}
                if columns is None:
                    for value in values:
                        match = re.search(r'\b(\d{2})/(\d{2})/(\d{4})\b', str(value or ''))
                        if match:
                            try:
                                suggested_date = date(int(match[3]), int(match[2]), int(match[1])).isoformat()
                            except ValueError:
                                pass
                    if {'NOME', 'MINISTERIO/CARGO', 'LOCALIDADE', 'CIDADE', 'PRESENCA'} <= labels.keys():
                        columns, selected_sheet = labels, sheet.title
                    elif {'NOME', 'COMUM', 'CIDADE', 'CARGO', 'JUSTIFICATIVA'} <= labels.keys():
                        columns = {**labels, 'LOCALIDADE': labels['COMUM'], 'MINISTERIO/CARGO': labels['CARGO']}
                        selected_sheet, import_kind = sheet.title, 'justificativas'
                    continue
                if index > 20000:
                    raise ValueError('A lista excede 20 mil linhas.')
                if not values[columns['NOME']]:
                    continue
                if any(cell.data_type == 'f' for cell in cells):
                    raise ValueError(f'Linha {index}: fórmulas não são aceitas na lista nominal.')
                name, common, city = [str(values[columns[key]] or '').strip() for key in ['NOME', 'LOCALIDADE', 'CIDADE']]
                canonical = resolver.resolve(common, city)
                roles = roles_of(values[columns['MINISTERIO/CARGO']])
                note = str(values[columns['JUSTIFICATIVA']] or '').strip() if import_kind == 'justificativas' else ''
                if import_kind == 'justificativas' and (not note or len(note) > 1000):
                    raise ValueError(f'Linha {index}: informe uma justificativa de até 1.000 caracteres.')
                presence = 'JUSTIFICOU' if import_kind == 'justificativas' else norm(values[columns['PRESENCA']])
                if presence not in {'SIM', 'NAO', 'PRESENTE', 'AUSENTE', 'JUSTIFICOU'}:
                    raise ValueError(f'Linha {index}: presença inválida.')
                if not roles:
                    raise ValueError(f'Linha {index}: cargo não reconhecido.')
                from .music_conductor_identity import conductor_name
                name = conductor_name(name, code(canonical['comum']) if canonical else code(common))
                result.append({'row': index, 'source_key': f'importado:{uuid5(NAMESPACE_URL, digest + ":" + str(index))}',
                               'nome': name, 'comum': canonical['comum'] if canonical else common,
                               'municipio': regional_city(canonical['cidade']) if canonical else regional_city(city),
                               'roles': roles, 'common_resolved': bool(canonical),
                               'situacao': 'JUSTIFICOU' if import_kind == 'justificativas' else 'PRESENTE' if presence in {'SIM', 'PRESENTE'} else 'SEM_REGISTRO',
                               'observacoes': note,
                               'original': {'comum': common, 'cidade': city,
                                            'administracao': str(values[columns.get('ADMINISTRACAO', columns['CIDADE'])] or ''),
                                            'entrada': str(values[columns['ENTRADA']] or '') if 'ENTRADA' in columns else '',
                                            'pagina': str(values[columns['PAGINA PDF']] or '') if 'PAGINA PDF' in columns else ''}})
            if columns is not None:
                break
    finally:
        workbook.close()
    if not result:
        raise ValueError('Use a lista de presenças (Nome, Ministério/Cargo, Localidade, Cidade, Presença) ou de justificativas (Nome, Comum, Cidade, Cargo, Justificativa).')
    names = Counter((norm(r['nome']), code(r['comum'])) for r in result)
    return {'sha256': digest, 'sheet': selected_sheet, 'kind': import_kind, 'records': result, 'count': len(result), 'suggested_date': suggested_date,
            'duplicate_rows': [r['row'] for r in result if names[(norm(r['nome']), code(r['comum']))] > 1]}


def attendance_summary(rows):
    """Count places independently of people and repeated event participations."""
    groups = defaultdict(list)
    for person in rows:
        if person.get('temporal') and person.get('cells'):
            for cell in person['cells']:
                groups[(norm(cell['municipio']), code(cell['comum']) or norm(cell['comum']))].append({
                    'present': int(cell['situacao'] == 'PRESENTE'),
                    'verified': int(cell['situacao'] in VERIFIED),
                    'pending': int(cell['situacao'] == 'CONFERIR')})
        else:
            groups[(norm(person['municipio']), code(person['comum']) or norm(person['comum']))].append(person)
    represented = sum(any(p['present'] for p in group) for group in groups.values())
    unresolved = sum(not any(p['present'] for p in group) and
                     (any(p['pending'] for p in group) or not any(p['verified'] for p in group))
                     for group in groups.values())
    return {'commons': len(groups), 'commons_present': represented,
            'commons_pending': unresolved, 'commons_without_presence': len(groups) - represented - unresolved,
            'people': len(rows), 'people_present': sum(p['present'] > 0 for p in rows),
            'present': sum(p['present'] for p in rows), 'pending': sum(p['pending'] for p in rows),
            'without_presence': sum(p['verified'] > 0 and p['present'] == 0 for p in rows)}


def history(people, events, entries, legacy_events, legacy_records, catalog, scope, filters, legacy_reviews=(), legacy_sites=(), exclusions=()):
    """Histórico nominal; listas carregadas determinam ausências dos encarregados locais."""
    from .sam_temporal import event_state
    temporal = any(p.get('temporal') for p in people)
    people = include_directory(people, [], entries)
    known = {alias: p for p in people for alias in p['aliases']}
    for item in [*entries, *legacy_reviews]:
        if item.get('source', {}).get('canonical_person_key'):
            continue
        if item['person_key'] not in known:
            person = {'key': item['person_key'], 'aliases': [item['person_key']], 'nome': item['nome'],
                      'comum': item['comum'], 'municipio': item['municipio'], 'roles': item['roles'], 'source': 'evento', 'temporal': temporal}
            people.append(person)
            known[item['person_key']] = person
    cities = {norm(regional_city(c)) for c in filters.get('municipios', [])}
    commons = set(filters.get('comuns', []))
    days = [e['data_evento'] for e in [*events, *legacy_events]]
    def accessible(person):
        states = [event_state(person, day) for day in days] if person.get('temporal') else []
        states.append({'comum': person['comum'], 'municipio': person['municipio']})
        return any(s.get('comum') and can_access(scope, {'comum': s['comum'], 'cidade': s['municipio']}) for s in states)
    visible = [p for p in people if accessible(p)]
    locations = []
    for person in visible:
        candidates = [{'comum': person['comum'], 'municipio': person['municipio']},
                      *[event_state(person, day) for day in days]]
        for state in candidates:
            if state.get('comum') and state.get('municipio') and can_access(scope, {'comum': state['comum'], 'cidade': state['municipio']}):
                locations.append(state)
    options = {'cities': sorted({p['municipio'] for p in locations}),
               'commons': [{'key': key, 'name': name, 'city': city} for key, name, city in sorted({
                   (code(p['comum']), p['comum'], p['municipio']) for p in locations if not cities or norm(p['municipio']) in cities})]}
    visible = [p for p in visible if (p.get('temporal') or not cities or norm(p['municipio']) in cities)
               and (p.get('temporal') or not commons or code(p['comum']) in commons)
               and (p.get('temporal') or not filters.get('cargo') or filters['cargo'] in p['roles'])
               and (not filters.get('busca') or norm(filters['busca']) in norm(p['nome'] + ' ' + p['comum']))]
    own_events = {e['id']: e for e in events}
    integrated = filters.get('visao') == 'anual' and not filters.get('evento')
    meeting_pair = consolidated_meeting(legacy_events, events)
    if meeting_pair and filters.get('evento') == 'legado:' + str(meeting_pair[0]['id']):
        filters = {**filters, 'evento': str(meeting_pair[1]['id'])}
    excluded_people = {('legado:' if item.get('origin') == 'LEGADO' else '') + str(item['event_id']): set()
                       for item in exclusions}
    excluded_record_ids = set()
    for item in exclusions:
        event_key = ('legado:' if item.get('origin') == 'LEGADO' else '') + str(item['event_id'])
        excluded_people[event_key].add(item['person_key'])
        excluded_record_ids.update(str(value) for value in item.get('source_record_ids', []))
    cells = defaultdict(dict)
    for item in entries:
        if removed_from_tracking(item):
            continue
        if item.get('source', {}).get('canonical_person_key'):
            continue
        if (item['person_key'] in excluded_people.get(str(item['event_id']), set()) or
                known.get(item['person_key'], {}).get('key') in excluded_people.get(str(item['event_id']), set())):
            continue
        if item['event_id'] not in own_events:
            continue
        person = known[item['person_key']]
        event = own_events[item['event_id']]
        cells[person['key']][event['id']] = {**item, 'date': str(event['data_evento']), 'titulo': event['titulo'],
                                         'tipo': event['tipo'], 'local': event['local'], 'modalidade': event['modalidade'],
                                         'source_event': dict(event),
                                         'editable': True, 'can_exclude': True}
    # Reuniões gerais aparecem para todo o público regional, inclusive quando
    # ainda não existe participação individual. Sem evidência não inferir falta.
    if integrated:
        for person in visible:
            for event in events:
                if event.get('tipo') != 'REUNIAO_MINISTERIO' or event['id'] in cells[person['key']]:
                    continue
                if any(alias in excluded_people.get(str(event['id']), set()) for alias in person['aliases']):
                    continue
                if any(item['event_id'] == event['id'] and item['person_key'] in person['aliases']
                       and removed_from_tracking(item) for item in entries):
                    continue
                state = event_state(person, event['data_evento'])
                if event.get('municipios') and norm(state['municipio'] or person['municipio']) not in {
                        norm(regional_city(city)) for city in event['municipios']}:
                    continue
                roles = state['roles'] if state['known'] else person['roles']
                if not set(roles).intersection(event.get('cargos', roles)):
                    continue
                cells[person['key']][event['id']] = {
                    'event_id': event['id'], 'date': str(event['data_evento']), 'titulo': event['titulo'],
                    'tipo': event['tipo'], 'local': event['local'], 'modalidade': event['modalidade'],
                    'situacao': 'SEM_DADOS', 'roles': roles, 'comum': state['comum'] or person['comum'],
                    'municipio': state['municipio'] or person['municipio'], 'version': 0,
                    'observacoes': 'Participação ainda não conferida neste encontro geral.',
                    'editable': False, 'can_review': False, 'can_exclude': False}
    resolver = CommonResolver(catalog)
    legacy_map = {e['id']: e for e in legacy_events if e.get('status') != 'RASCUNHO'}
    loaded = {r['evento_id'] for r in legacy_records
              if r.get('situacao', 'PRESENTE') == 'PRESENTE' and str(r.get('id')) not in excluded_record_ids}
    matched = defaultdict(set)
    matched_locations = defaultdict(set)
    matched_record_ids = defaultdict(set)
    matched_source_records = defaultdict(list)
    nominal = {}
    sites = {site['id']: site for site in legacy_sites}
    event_sites = defaultdict(set)
    for site in legacy_sites:
        if site.get('nome'):
            event_sites[site['evento_id']].add(site['nome'])
    unmatched = 0
    match = person_matcher(people)
    for row in resolver.records(legacy_records):
        event = legacy_map.get(row['evento_id'])
        if not event or row.get('situacao', 'PRESENTE') != 'PRESENTE' or str(row.get('id')) in excluded_record_ids:
            continue
        matches = match(row)
        if len(matches) == 1:
            matched[matches[0]['key']].add(event['id'])
            if row.get('id'):
                matched_record_ids[(matches[0]['key'], event['id'])].add(str(row['id']))
            matched_source_records[(matches[0]['key'], event['id'])].append(dict(row))
            nominal[(matches[0]['key'], event['id'])] = {
                **({'roles': roles_of(row['cargo'])} if row.get('cargo') else {}),
                'comum': row.get('comum_informada'), 'municipio': row.get('municipio_informado')}
            site = sites.get(row.get('local_id'))
            if site:
                matched_locations[(matches[0]['key'], event['id'])].add(site['nome'])
        elif (roles_of(row.get('cargo'))
              and (not filters.get('cargo') or filters['cargo'] in roles_of(row.get('cargo')))
              and (not cities or norm(row.get('municipio_informado')) in cities)
              and (not commons or code(row.get('comum_informada')) in commons)
              and (not filters.get('tipo') or event['tipo'] == filters['tipo'])
              and (not filters.get('evento') or filters['evento'] == 'legado:' + event['id'])
              and (not filters.get('situacao') or filters['situacao'] == 'PRESENTE')
              and (not filters.get('busca') or norm(filters['busca']) in norm(str(row.get('nome', '')) + ' ' + str(row.get('comum_informada', ''))))
              and can_access(scope, {'comum': row.get('comum_informada'), 'cidade': row.get('municipio_informado')})):
            unmatched += 1
    review_map = {(r['event_id'], r['person_key']): r for r in legacy_reviews}
    for person in visible:
        for event in legacy_map.values():
            if any(alias in excluded_people.get('legado:' + str(event['id']), set()) for alias in person['aliases']):
                continue
            # Presença positiva vale em qualquer local; ausência é exibida por encontro.
            present = event['id'] in matched[person['key']]
            review = next((review_map[(event['id'], alias)] for alias in person['aliases'] if (event['id'], alias) in review_map), None)
            if review and removed_from_tracking(review):
                continue
            # Vigência conferida do cargo não é anulada pela presença em outro
            # ministério (por exemplo, secretário antes de assumir como encarregado).
            if review and review['situacao'] == 'NAO_APLICA':
                present = False
            elif review and review['situacao'] == 'SEM_REGISTRO' and filters.get('cargo'):
                present = present and any(filters['cargo'] in roles_of(record.get('cargo'))
                    for record in matched_source_records[(person['key'], event['id'])])
            at_event = event_state(person, event['data_evento'], review or nominal.get((person['key'], event['id'])))
            current_roster = bool(filters.get('cadastro_completo') and person.get('source') in {'sam', 'irmandade'} and
                                  (not at_event['known'] or not at_event.get('location_known', True)))
            if current_roster:
                current = person.get('current_state', {})
                current_roles = roles_of(current['cargo_ministerio']) if 'cargo_ministerio' in current else person['roles']
                at_event = {**at_event, 'roles': at_event['roles'] if at_event['known'] else current_roles,
                            'comum': at_event['comum'] or person['comum'],
                            'municipio': at_event['municipio'] or person['municipio']}
            if person.get('temporal') and at_event['known'] and not at_event['roles']:
                continue
            destinations = regular_destinations(event['data_evento']) if event['tipo'] == 'ENSAIO_REGIONAL' else None
            if (not present and not review and destinations and norm(at_event['municipio']) not in destinations
                    and 'ENCARREGADO_LOCAL' not in at_event['roles']):
                continue
            local_absent = (event['id'] in loaded and (at_event['known'] or current_roster) and (at_event.get('location_known', True) or current_roster) and 'ENCARREGADO_LOCAL' in at_event['roles']
                            and person.get('source') in {'sam', 'irmandade'})
            cells[person['key']]['legado:' + event['id']] = {
                'event_id': 'legado:' + event['id'], 'date': str(event['data_evento']), 'titulo': event['titulo'],
                'tipo': event['tipo'], 'local': (' / '.join(sorted(matched_locations[(person['key'], event['id'])]))
                    or (next(iter(event_sites[event['id']])) if len(event_sites[event['id']]) == 1 else 'Vários locais' if event_sites[event['id']] else 'Local do encontro não cadastrado')), 'modalidade': 'PRESENCIAL',
                'situacao': 'PRESENTE' if present else review['situacao'] if review else 'SEM_REGISTRO' if local_absent else 'SEM_DADOS',
                'observacoes': review['observacoes'] if review else '' if present else 'Não consta na lista de presentes deste encontro.' if local_absent else 'Vínculo e público histórico ainda não conferidos individualmente.',
                'editable': True, 'legacy': True, 'version': review['version'] if review else 0,
                'can_exclude': True,
                'nominal_present': present, 'person_key': review['person_key'] if review else person['key'],
                'source_record_ids': sorted(matched_record_ids[(person['key'], event['id'])]),
                'source_records': matched_source_records[(person['key'], event['id'])],
                'source_review': dict(review) if review else None,
                'source_event': dict(event),
                'roles': at_event['roles'], 'historical_role_known': at_event['known'],
                'current_roster_reference': current_roster,
                'comum': at_event['comum'] or person['comum'], 'municipio': at_event['municipio'] or person['municipio']}
    pair = meeting_pair
    if pair:
        legacy_event, own_event = pair
        legacy_key, own_key = 'legado:' + str(legacy_event['id']), str(own_event['id'])
        for person_cells in cells.values():
            source_cells = [dict(person_cells[key]) for key in (legacy_key, own_key) if key in person_cells]
            if not source_cells:
                continue
            states = [cell.get('situacao', 'SEM_DADOS') for cell in source_cells
                      if cell.get('situacao', 'SEM_DADOS') != 'SEM_DADOS']
            distinct_states = set(states)
            conflict = len(distinct_states) > 1
            primary = next((cell for cell in source_cells if cell.get('event_id') == own_key), source_cells[0])
            person_cells.pop(legacy_key, None)
            person_cells.pop(own_key, None)
            person_cells[own_key] = {
                **primary,
                'event_id': own_key,
                'date': str(own_event['data_evento']),
                'titulo': 'Reunião Geral da Música',
                'tipo': own_event['tipo'],
                'local': 'Itapevi',
                'situacao': 'CONFERIR' if conflict else states[0] if states else 'SEM_DADOS',
                'source_event_ids': [cell['event_id'] for cell in source_cells],
                'source_states': [{'event_id': cell['event_id'], 'titulo': cell.get('titulo', ''),
                                   'situacao': cell.get('situacao', 'SEM_DADOS')} for cell in source_cells],
                'source_cells': source_cells,
                'attendance_conflict': conflict,
                'editable': False,
                'can_review': False,
                'can_exclude': False,
                'legacy': all(cell.get('legacy') for cell in source_cells),
                'observacoes': (
                    'Há situações divergentes entre as fontes: ' +
                    '; '.join(f"{cell.get('titulo') or 'Encontro'} — "
                              f"{STATES.get(cell.get('situacao', 'SEM_DADOS'), cell.get('situacao', 'SEM_DADOS'))}"
                              for cell in source_cells) +
                    '. Os registros originais foram preservados.'
                    if conflict else primary.get('observacoes', '')),
            }
    output = []
    summary_people = []
    event_options = {}
    for person in visible:
        items = [c for c in cells[person['key']].values() if not filters.get('tipo') or c['tipo'] == filters['tipo']]
        if integrated and filters.get('cargo') == 'ENCARREGADO_LOCAL':
            items = [cell for cell in items if cell['tipo'] == 'REUNIAO_MINISTERIO' or (
                cell['tipo'] == 'ENSAIO_REGIONAL' and (
                    not regular_destinations(cell['date']) or
                    norm(cell['municipio']) in regular_destinations(cell['date'])))]
        items = [c for c in items if (not filters.get('cargo') or filters['cargo'] in c['roles'])
                 and (not cities or norm(c['municipio']) in cities)
                 and (not commons or code(c['comum']) in commons)
                 and can_access(scope, {'comum': c['comum'], 'cidade': c['municipio']})]
        items.sort(key=lambda c: (c['date'], c['titulo']))
        for cell in items:
            event_options[cell['event_id']] = {'id': cell['event_id'], 'date': cell['date'], 'titulo': cell['titulo'],
                                             'tipo': cell['tipo'],
                                             'local': cell.get('local') or own_events.get(cell['event_id'], {}).get('local', ''),
                                             'source_event_ids': cell.get('source_event_ids', [cell['event_id']])}
        items = [c for c in items if not filters.get('evento') or c['event_id'] == filters['evento']]
        if (filters.get('evento') or person.get('temporal')) and not items:
            continue
        states = Counter(c['situacao'] for c in items)
        count = sum(states[state] for state in VERIFIED)
        result = {**person, 'cells': items, 'present': states['PRESENTE'], 'verified': count,
                  'pending': states['CONFERIR'], 'states': dict(states)}
        if person.get('temporal') and items:
            result.update(comum=items[-1]['comum'], municipio=items[-1]['municipio'],
                          roles=specific_secretary_roles(
                              {role for cell in items for role in cell['roles']} |
                              ({role for role in person['roles'] if role in {'SECRETARIO_MUSICA', 'SECRETARIA_MUSICA'}}
                               if any('SECRETARIO_A_MUSICA' in cell['roles'] for cell in items) else set())))
        for internal in ('current_state', 'transitions'):
            result.pop(internal, None)
        summary_people.append(result)
        state = filters.get('situacao')
        if state and not states[state]:
            continue
        # In annual mode, absence means no presence anywhere in the selected period.
        if state == 'SEM_REGISTRO' and not filters.get('evento') and states['PRESENTE']:
            continue
        output.append(result)
    output.sort(key=lambda p: (norm(p['municipio']), norm(p['comum'].split(' - ', 1)[-1]), norm(p['nome']), p['key']))
    grouped_options = {}
    for option in sorted(event_options.values(), key=lambda e: (e['date'], e['titulo'], e['id'])):
        key = (option['date'], norm(option['titulo']), option['tipo'], norm(option.get('local') or ''))
        grouped_options.setdefault(key, option)
    return {'rows': output, 'options': options, 'year': filters['ano'], 'unmatched': unmatched,
            'event_options': list(grouped_options.values()),
            'selected_cities': sorted({p['municipio'] for p in output}), 'roles': ROLES, 'kinds': KINDS, 'states': STATES,
            'summary': attendance_summary(summary_people)}


def event_payload(raw, people, records=(), mappings=None):
    day = date.fromisoformat(str(raw.get('data_evento') or '')).isoformat()
    from .sam_temporal import event_state
    dated_people = []
    for person in people:
        state = event_state(person, day)
        dated_people.append({**person, 'roles': state['roles'] if state['known'] else person['roles'],
                             'comum': state['comum'] or person['comum'],
                             'municipio': state['municipio'] or person['municipio'],
                             'historical_role_known': state['known']})
    people = dated_people
    title, kind = str(raw.get('titulo') or '').strip(), raw.get('tipo')
    cities = sorted({regional_city(c) for c in raw.get('municipios', [])})
    roles = sorted(set(raw.get('cargos', [])))
    family = raw.get('familia') or 'GERAL'
    if not title or len(title) > 140 or kind not in KINDS or not cities or not set(cities) <= set(REGIONAL):
        raise ValueError('Confira título, tipo e municípios de abrangência.')
    if not roles or not set(roles) <= ROLES.keys() or family not in {'GERAL', 'CORDAS', 'MADEIRAS', 'METAIS'}:
        raise ValueError('Confira os cargos e a família do público previsto.')
    if raw.get('modalidade') not in {'PRESENCIAL', 'ONLINE', 'HIBRIDO'} or not str(raw.get('local') or '').strip():
        raise ValueError('Informe modalidade e local/plataforma.')
    complete = bool(raw.get('lista_completa')) and bool(records)
    expected = {p['key']: {'person_key': p['key'], 'nome': p['nome'], 'comum': p['comum'],
                           'municipio': p['municipio'], 'roles': p['roles'],
                           'situacao': ('SEM_DADOS' if not records else
                                        'CONFERIR' if not p.get('historical_role_known', True) or p.get('source') == 'arquivo' or family != 'GERAL' and not p.get('families') else
                                        'SEM_REGISTRO' if complete or 'ENCARREGADO_LOCAL' in p['roles'] else 'CONFERIR'),
                           'observacoes': '', 'source': {}}
                for p in people if p.get('historical_role_known', True)
                and p['municipio'] in cities and set(roles).intersection(p['roles'])
                and (family == 'GERAL' or not p.get('families') or family in p['families'])}
    choices = {str(m['row']): m.get('key') for m in mappings or []}
    assigned = set()
    for row in records:
        if not row['common_resolved'] or row['municipio'] not in cities:
            raise ValueError(f'Linha {row["row"]}: concilie a comum ou inclua o município no recorte do evento.')
        if not set(row['roles']).intersection(roles):
            raise ValueError(f'Linha {row["row"]}: inclua o cargo no público do evento.')
        matches = match_person(row, people)
        chosen = choices.get(str(row['row']))
        if not chosen or chosen not in {p['key'] for p in matches} | {row['source_key']}:
            raise ValueError(f'Linha {row["row"]}: confirme a identidade individual na prévia.')
        if chosen in assigned:
            raise ValueError('Duas linhas foram vinculadas à mesma pessoa. Confira as duplicidades.')
        assigned.add(chosen)
        person = next((p for p in people if p['key'] == chosen), row)
        expected[chosen] = {'person_key': chosen, 'nome': person['nome'], 'comum': row['comum'],
                            'municipio': row['municipio'], 'roles': row['roles'], 'situacao': row['situacao'],
                            'observacoes': '', 'source': {'row': row['row'], **row['original']}}
    return {'titulo': title, 'tipo': kind, 'data_evento': day, 'municipios': cities, 'cargos': roles,
            'familia': family, 'modalidade': raw['modalidade'], 'local': str(raw['local']).strip()[:120],
            'lista_completa': complete, 'registros': list(expected.values())}
