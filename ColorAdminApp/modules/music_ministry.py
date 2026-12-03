"""Página e APIs autenticadas do acompanhamento individual do ministério."""
import json
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

import requests
from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import music_events
from .access_control import can_access, common_catalog, service_headers, user_scope, scope_details
from .music_ministry_domain import (
    TITLE, ROLES, KINDS, STATES, roster, history, parse_meeting, match_person, event_payload,
    include_directory, code, regional_city, roles_of, ministry_event_options, select_ministry_events,
)
from .sam_temporal import temporal_roster
from .music_participants import member_directory


def _people(sources):
    people = temporal_roster(sources['registry'], sources['members'], sources['catalog'], sources.get('transitions', []))
    people = include_directory(people, sources.get('directory', []), [*sources['entries'], *sources.get('identity_links', [])])
    for person in people:
        person['temporal'] = True
    return people


def _actor(request):
    profile = request.session.get('user_profile') or {}
    identity = request.session.get('user_id') or profile.get('user_id')
    name = profile.get('full_name') or profile.get('nome') or profile.get('name') or profile.get('email')
    if not identity or not name:
        raise ValueError('Entre novamente para identificar o responsável.')
    return str(identity), str(name)


def _read_optional(table, **filters):
    try:
        return music_events._read(table, **filters)
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 404:
            return []
        raise


def _read_exclusions(**filters):
    try:
        return music_events._read('musica_ministerio_presencas_excluidas', **filters), True
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 404:
            return [], False
        raise


def _reference_rows(key, table, **filters):
    cached = cache.get(key)
    if cached is not None:
        return cached
    rows = music_events._read(table, **filters)
    cache.set(key, rows, 300)
    return rows


def _read_event_identity_links(event_ids):
    rows = []
    for start in range(0, len(event_ids), 40):
        batch = event_ids[start:start + 40]
        key = f'music-ministry:identities:v2:{hashlib.sha256(",".join(batch).encode()).hexdigest()}'
        rows.extend(_reference_rows(key, 'musica_ministerio_participacoes',
            select='person_key,nome,source', event_id='in.(' + ','.join(batch) + ')',
            **{'source->>canonical_person_key': 'not.is.null'}, order='event_id.asc,person_key.asc'))
    return rows


def _read_student_transitions(student_ids):
    rows = []
    for start in range(0, len(student_ids), 100):
        batch = student_ids[start:start + 100]
        key = f'music-ministry:transitions:v2:{hashlib.sha256(",".join(batch).encode()).hexdigest()}'
        rows.extend(_reference_rows(key, 'sam_cadastro_transicoes',
            aluno_id='in.(' + ','.join(batch) + ')', order='effective_at.asc,id.asc'))
    return rows


def _event_catalog(year, refresh=False):
    key = f'music-ministry:catalog:v3:{year}:{cache.get(f"music-ministry:version:{year}") or "0"}'
    cached = None if refresh else cache.get(key)
    if cached is not None:
        return cached
    with ThreadPoolExecutor(max_workers=2) as executor:
        legacy = executor.submit(music_events._read, 'musica_eventos',
            data_evento=f'gte.{year}-01-01', **{'and': f'(data_evento.lt.{year + 1}-01-01)'}, order='data_evento.asc,id.asc')
        own = executor.submit(music_events._read, 'musica_ministerio_eventos',
            data_evento=f'gte.{year}-01-01', **{'and': f'(data_evento.lt.{year + 1}-01-01)'}, order='data_evento.asc,id.asc')
        events = music_events._latest_event_versions(legacy.result())
        try:
            own_events = own.result()
        except requests.HTTPError as exc:
            if exc.response is None or exc.response.status_code != 404:
                raise
            own_events = []
    result = (events, own_events)
    cache.set(key, result, 300)
    return result


def _sources(year, refresh=False, event_id=''):
    key = f'music-ministry:sources:v11:{year}:{cache.get(f"music-ministry:version:{year}") or "0"}:{event_id or "annual"}'
    cached = None if refresh else cache.get(key)
    if cached is not None:
        return cached
    read = music_events._read
    with ThreadPoolExecutor(max_workers=8) as executor:
        catalog = executor.submit(common_catalog)
        registry = executor.submit(music_events._registry)
        members = executor.submit(member_directory)
        transitions_future = executor.submit(_reference_rows, 'music-ministry:all-transitions:v1',
            'sam_cadastro_transicoes', order='effective_at.asc,id.asc')
        events, own_events = _event_catalog(year, refresh)
        events, own_events = select_ministry_events(events, own_events, event_id)
        directory_future = executor.submit(_reference_rows, 'music-ministry:directory:v1', 'musica_ministerio_pessoas', order='person_key.asc')
        relevant_event_ids = [str(event['id']) for event in [*events, *own_events]]
        identity_future = executor.submit(_read_event_identity_links, relevant_event_ids)
        available = True
        directory = directory_future.result() if available else []
        identity_links = identity_future.result() if available else []
        records, entries, legacy_reviews, legacy_sites = [], [], [], []
        pending = []
        for table, ids, target, select in [
            ('musica_evento_presencas', [e['id'] for e in events], records,
             'id,evento_id,local_id,sam_pessoa_id,nome,comum_codigo,comum_informada,municipio_informado,cargo,situacao'),
            ('musica_evento_locais', [e['id'] for e in events], legacy_sites, 'id,evento_id,nome,municipio'),
            ('musica_ministerio_participacoes', [e['id'] for e in own_events], entries, '*')]:
            batch_size = 40
            for start in range(0, len(ids), batch_size):
                field = 'event_id' if table == 'musica_ministerio_participacoes' else 'evento_id'
                pending.append((target, executor.submit(read, table, select=select,
                    **{field: 'in.(' + ','.join(ids[start:start + batch_size]) + ')'},
                    order='event_id.asc,person_key.asc' if field == 'event_id' else 'id.asc')))
        exclusions = []
        for origin, selected in [('LEGADO', events), ('PROPRIO', own_events)]:
            ids = [str(e['id']) for e in selected]
            for start in range(0, len(ids), 40):
                pending.append((exclusions, executor.submit(_read_exclusions,
                    select='event_id,person_key,origin,source_record_ids', origin=f'eq.{origin}',
                    event_id='in.(' + ','.join(ids[start:start + 40]) + ')')))
        if available:
            for start in range(0, len(events), 40):
                ids = 'in.(' + ','.join(e['id'] for e in events[start:start + 40]) + ')'
                pending.append((legacy_reviews, executor.submit(read, 'musica_ministerio_legado_conferencias',
                                                               event_id=ids, order='event_id.asc,person_key.asc')))
        legacy_frequency, legacy_conductor_reviews = [], []
        for table, target, select in [
            ('musica_evento_frequencia', legacy_frequency,
             'evento_id,comum_codigo,comum,municipio,encarregado_situacao'),
            ('musica_evento_encarregados', legacy_conductor_reviews,
             '*')]:
            for start in range(0, len(events), 40):
                ids = 'in.(' + ','.join(e['id'] for e in events[start:start + 40]) + ')'
                pending.append((target, executor.submit(_read_optional, table, select=select,
                    evento_id=ids, order='evento_id.asc')))
        registry_rows = registry.result()
        exclusion_available = True
        for target, future in pending:
            fetched = future.result()
            if target is exclusions:
                rows, available_exclusions = fetched
                exclusion_available = exclusion_available and available_exclusions
                target.extend(rows)
            else:
                target.extend(fetched)
        from .music_events_calendar import validated_sites
        from .music_justification_portal import ministry_projection, merge_ministry_entries
        public_legacy, public_own = ministry_projection(events, own_events)
        if public_legacy or public_own:
            registered = roster(registry.result(), members.result(), catalog.result())
            entries = merge_ministry_entries(entries, public_own, registered)
            legacy_reviews = merge_ministry_entries(legacy_reviews, public_legacy, registered)
        from .music_events_review_store import legacy_ministry_entries
        if legacy_conductor_reviews:
            registered = roster(registry_rows, members.result(), catalog.result())
            legacy_reviews = legacy_ministry_entries(legacy_conductor_reviews, registered, legacy_reviews)
        transitions = transitions_future.result()
        result = {'catalog': catalog.result(), 'registry': registry_rows, 'members': members.result(),
                  'events': own_events, 'entries': entries, 'legacy_events': events,
                  'legacy_records': records, 'available': available, 'directory': directory, 'legacy_reviews': legacy_reviews,
                  'legacy_frequency': legacy_frequency, 'legacy_conductor_reviews': legacy_conductor_reviews,
                  'legacy_sites': validated_sites(events, legacy_sites), 'identity_links': identity_links,
                  'exclusions': exclusions,
                  'exclusion_available': exclusion_available and bool(events or own_events),
                  'transitions': transitions}
    cache.set(key, result, 300)
    return result


def dashboard_data(request):
    year = int(request.GET.get('ano') or timezone.localdate().year)
    if not 2000 <= year <= 2100:
        raise ValueError('Selecione um ano entre 2000 e 2100.')
    role = request.GET.get('cargo', 'ENCARREGADO_LOCAL')
    kind = request.GET.get('tipo', '')
    state = request.GET.get('situacao', '')
    if role and role not in ROLES or kind and kind not in KINDS or state and state not in STATES:
        raise ValueError('Filtro de cargo ou evento inválido.')
    selected_event = request.GET.get('evento', '')
    initial = request.GET.get('inicial') == '1'
    catalog_events = None
    if initial:
        legacy_catalog, own_catalog = _event_catalog(year)
        catalog_events = ministry_event_options(legacy_catalog, own_catalog)
    sources = _sources(year, request.GET.get('atualizar') == '1', selected_event)
    people = _people(sources)
    filters = {'ano': year, 'municipios': request.GET.getlist('municipio'), 'comuns': request.GET.getlist('comum'),
               'cargo': role, 'tipo': kind, 'busca': request.GET.get('busca', '')[:120],
               'evento': selected_event, 'situacao': state,
               'visao': 'anual' if request.GET.get('visao') == 'anual' and not selected_event else '',
               'cadastro_completo': bool(role == 'ENCARREGADO_LOCAL' and
                                         (selected_event or request.GET.get('visao') == 'anual'))}
    scope = user_scope(request)
    result = history(people, sources['events'], sources['entries'], sources['legacy_events'],
                     sources['legacy_records'], sources['catalog'], scope, filters, sources['legacy_reviews'], sources.get('legacy_sites', []), sources.get('exclusions', []))
    catalog_by_code = {code(item['comum']): item for item in sources['catalog']}
    selected_cities = {regional_city(name) for name in filters['municipios']}
    selected_commons = set(filters['comuns'])
    def in_recorte(common, city, name=''):
        return (can_access(scope, {'comum': common, 'cidade': city})
                and (not selected_cities or regional_city(city) in selected_cities)
                and (not selected_commons or code(common) in selected_commons)
                and (not filters['busca'] or filters['busca'].casefold() in (str(name) + ' ' + str(common)).casefold()))
    visible_records = []
    excluded_record_ids = {str(record_id) for item in sources.get('exclusions', [])
                           for record_id in item.get('source_record_ids', [])}
    from .music_ministry_domain import removed_from_tracking, person_matcher
    removed_reviews = [item for item in sources['legacy_reviews'] if removed_from_tracking(item)]
    if removed_reviews:
        aliases = {alias: person['key'] for person in people for alias in person['aliases']}
        withdrawn = {(str(item['event_id']), aliases.get(item['person_key'], item['person_key']))
                     for item in removed_reviews}
        match = person_matcher(people)
        excluded_record_ids.update(str(row.get('id')) for row in sources['legacy_records']
            if any((str(row.get('evento_id')), person['key']) in withdrawn for person in match(row)))
    excluded_entries = {(str(item['event_id']), item['person_key']) for item in sources.get('exclusions', [])
                        if item.get('origin') == 'PROPRIO'}
    for row in sources['legacy_records']:
        event = next((e for e in sources['legacy_events'] if e['id'] == row.get('evento_id')), None)
        if not event or row.get('situacao', 'PRESENTE') != 'PRESENTE' or str(row.get('id')) in excluded_record_ids:
            continue
        if kind and event.get('tipo') != kind or role and role not in roles_of(row.get('cargo')):
            continue
        common = catalog_by_code.get(code(row.get('comum_codigo') or row.get('comum_informada')), {})
        if in_recorte(common.get('comum') or row.get('comum_informada'),
                     common.get('cidade') or row.get('municipio_informado'), row.get('nome')):
            visible_records.append(row)
    result['source_records'] = len(visible_records) + sum(
        1 for row in sources['entries'] if row.get('situacao') == 'PRESENTE' and
        (str(row.get('event_id')), row.get('person_key')) not in excluded_entries and
        (not role or role in row.get('roles', [])) and in_recorte(
            row.get('comum'), row.get('municipio'), row.get('nome')))
    conductor_statuses = {}
    for row in sources.get('legacy_frequency', []):
        common_code = code(row.get('comum_codigo') or row.get('comum'))
        canonical = catalog_by_code.get(common_code, {})
        common = canonical.get('comum') or row.get('comum') or common_code
        municipality = regional_city(canonical.get('cidade') or row.get('municipio') or '')
        if can_access(scope, {'comum': common, 'cidade': municipality}):
            key = (row['evento_id'], common_code)
            conductor_statuses[key] = {'event_id': row['evento_id'], 'comum_codigo': common_code,
                'comum': common, 'municipio': municipality, 'situacao': row.get('encarregado_situacao') or 'NAO_INFORMADO'}
    for row in sources.get('legacy_conductor_reviews', []):
        common_code = code(row.get('comum_chave') or row.get('comum_nome'))
        canonical = catalog_by_code.get(common_code, {})
        common = canonical.get('comum') or row.get('comum_nome') or common_code
        municipality = regional_city(canonical.get('cidade') or row.get('municipio') or '')
        if can_access(scope, {'comum': common, 'cidade': municipality}):
            key = (row['evento_id'], common_code)
            conductor_statuses[key] = {'event_id': row['evento_id'], 'comum_codigo': common_code,
                'comum': common, 'municipio': municipality, 'situacao': row['situacao']}
    result.update(available=sources['available'], can_manage=scope['level'] in {'regional', 'global'},
                  exclusion_available=sources.get('exclusion_available', False),
                  catalog_events=catalog_events,
                  legacy_conductor_statuses=list(conductor_statuses.values()),
                  filters=filters, events=[e for e in sources['events'] if any(
                      cell['event_id'] == e['id'] for row in result['rows'] for cell in row['cells'])])
    return result


@require_GET
def page(request):
    if not music_events._allowed(request):
        return render(request, 'pages/403.html', status=403)
    return render(request, 'pages/music_ministry.html', {'page_title': TITLE, 'year': timezone.localdate().year,
        'can_manage': user_scope(request)['level'] in {'regional', 'global'},
        'roles': ROLES, 'kinds': KINDS, 'states': STATES, 'scope': scope_details(user_scope(request))})


@require_GET
def api_events(request):
    if not music_events._allowed(request):
        return JsonResponse({'error': 'Acesso não autorizado.'}, status=403)
    try:
        year = int(request.GET.get('ano') or timezone.localdate().year)
        if not 2000 <= year <= 2100:
            raise ValueError('Ano inválido.')
        legacy, own = _event_catalog(year)
        events = ministry_event_options(legacy, own)
        return JsonResponse({'events': events})
    except (ValueError, TypeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível consultar os encontros.'}, status=502)


@require_GET
def api_dashboard(request):
    if not music_events._allowed(request):
        return JsonResponse({'error': 'Acesso não autorizado.'}, status=403)
    try:
        return JsonResponse(dashboard_data(request))
    except (ValueError, TypeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível carregar o acompanhamento. Tente atualizar.'}, status=502)


def _rpc(name, payload):
    response = requests.post(f'{settings.SUPABASE_URL}/rest/v1/rpc/{name}', headers=service_headers(), json=payload, timeout=90)
    if response.status_code == 409:
        raise ValueError('Já existe um encontro com essa data, título e modalidade. Abra o encontro existente para conferir.')
    response.raise_for_status()
    return response.json()


@require_POST
def api_manage(request, action):
    if not music_events._allowed(request) or user_scope(request)['level'] not in {'regional', 'global'}:
        return JsonResponse({'error': 'Alterações restritas à administração regional.'}, status=403)
    try:
        identity, actor = _actor(request)
        if action == 'previa':
            upload = request.FILES.get('arquivo')
            if not upload or not upload.name.lower().endswith('.xlsx') or upload.size > 15 * 1024 * 1024:
                raise ValueError('Selecione um arquivo .xlsx de até 15 MB.')
            year = int(request.POST.get('ano') or timezone.localdate().year)
            if not 2000 <= year <= 2100:
                raise ValueError('Selecione um ano entre 2000 e 2100.')
            sources = _sources(year, event_id=request.POST.get('evento', ''))
            result = parse_meeting(upload.read(), sources['catalog'])
            people = _people(sources)
            token = uuid4().hex
            cache.set(f'music-ministry:preview:{identity}:{token}', {**result, 'filename': upload.name[:180]}, 1800)
            return JsonResponse({'token': token, 'kind': result['kind'], 'count': result['count'], 'duplicates': result['duplicate_rows'], 'suggested_date': result['suggested_date'],
                'commons': [{'key': c['comum'], 'city': c['cidade']} for c in sources['catalog']],
                'rows': [dict(r, candidates=[{'key': p['key'], 'nome': p['nome'], 'comum': p['comum']}
                                           for p in match_person(r, people)]) for r in result['records']]})
        raw = json.loads(request.body or '{}')
        if action == 'justificativas':
            from .music_ministry_justifications import prepare_justifications, save_justifications
            preview = cache.get(f'music-ministry:preview:{identity}:{raw.get("token", "")}')
            if not preview or preview.get('kind') != 'justificativas' or raw.get('conferido') is not True:
                raise ValueError('Confira a planilha de justificativas antes de importar.')
            event_key = str(raw.get('event_id') or '')
            event_id = event_key.removeprefix('legado:')
            table = 'musica_eventos' if event_key.startswith('legado:') else 'musica_ministerio_eventos'
            events = music_events._read(table, id=f'eq.{event_id}')
            if len(events) != 1:
                raise ValueError('Encontro não encontrado.')
            year = int(str(events[0]['data_evento'])[:4])
            sources = _sources(year, refresh=True, event_id=event_key)
            plan = prepare_justifications(sources, _people(sources), event_key,
                preview['records'], user_scope(request), raw.get('mappings'))
            result = save_justifications(plan, _rpc, identity, actor)
            cache.set(f'music-ministry:version:{year}', str(uuid4()), 86400)
            music_events._invalidate_annual()
            return JsonResponse(result)
        if action == 'excluir':
            event_key = str(raw.get('event_id') or '')
            person_keys = raw.get('person_keys')
            if not event_key or not isinstance(person_keys, list) or not 1 <= len(person_keys) <= 1000:
                raise ValueError('Selecione de 1 a 1000 presenças do mesmo encontro.')
            if len(set(person_keys)) != len(person_keys) or any(not isinstance(key, str) or not key for key in person_keys):
                raise ValueError('Seleção de pessoas inválida.')
            legacy = event_key.startswith('legado:')
            event_id = event_key.removeprefix('legado:')
            event_table = 'musica_eventos' if legacy else 'musica_ministerio_eventos'
            event = music_events._read(event_table, id=f'eq.{event_id}')
            if not event:
                raise ValueError('Encontro não encontrado.')
            year = int(str(event[0]['data_evento'])[:4])
            sources = _sources(year, event_id=event_key)
            people = _people(sources)
            current = history(people, sources['events'], sources['entries'], sources['legacy_events'],
                              sources['legacy_records'], sources['catalog'], user_scope(request),
                              {'ano': year, 'evento': event_key, 'cadastro_completo': True}, sources['legacy_reviews'],
                              sources.get('legacy_sites', []), sources.get('exclusions', []))
            by_key = {alias: row for row in current['rows'] for alias in row['aliases']}
            selected = []
            for key in person_keys:
                row = by_key.get(key)
                cell = next((cell for cell in row['cells'] if cell['event_id'] == event_key), None) if row else None
                if not cell:
                    raise ValueError('A seleção mudou ou não pertence a este encontro. Atualize o painel.')
                selected.append((row, cell))
            from .music_ministry_removals import withdraw_participants
            result = withdraw_participants(selected, event_id, legacy, _rpc, identity, actor)
            cache.set(f'music-ministry:version:{year}', str(uuid4()), 86400)
            music_events._invalidate_annual()
            return JsonResponse(result)
        if action == 'conferir':
            if raw.get('situacao') not in STATES or len(str(raw.get('observacoes') or '')) > 1000:
                raise ValueError('Situação ou observação inválida.')
            if raw['situacao'] == 'JUSTIFICOU' and not str(raw.get('observacoes') or '').strip():
                raise ValueError('Informe a justificativa.')
            if str(raw.get('event_id', '')).startswith('legado:'):
                event_id = raw['event_id'].removeprefix('legado:')
                event = music_events._read('musica_eventos', id=f'eq.{event_id}')
                if not event:
                    raise ValueError('Encontro não encontrado.')
                year = int(str(event[0]['data_evento'])[:4])
                sources = _sources(year, event_id=raw['event_id'])
                people = _people(sources)
                current = history(people, [], [], sources['legacy_events'], sources['legacy_records'], sources['catalog'],
                                  user_scope(request), {'ano': year, 'cadastro_completo': True}, sources['legacy_reviews'],
                                  sources.get('legacy_sites', []), sources.get('exclusions', []))
                person = next((p for p in current['rows'] if raw['person_key'] in p['aliases']), None)
                if person is None:
                    raise ValueError('Pessoa não encontrada neste encontro.')
                cell = next((c for c in person['cells'] if c['event_id'] == raw['event_id']), None)
                if cell and cell['nominal_present'] and raw['situacao'] != 'PRESENTE':
                    raise ValueError('Há presença nominal importada. Corrija a fonte do evento antes de registrar outra situação.')
                if not cell or not (cell.get('historical_role_known', True) or cell.get('current_roster_reference')):
                    raise ValueError('Confirme o cargo e a comum vigentes na data do evento antes de registrar a conferência.')
                result = _rpc('musica_ministerio_conferir_legado', {'p_evento': event_id,
                    'p_pessoa': {'person_key': cell.get('person_key') or person['key'], 'nome': person['nome'], 'comum': cell['comum'],
                                 'municipio': cell['municipio'], 'roles': cell['roles'],
                                 'situacao': raw['situacao'], 'observacoes': str(raw.get('observacoes') or '').strip()},
                    'p_version': int(raw['version']), 'p_usuario_id': identity, 'p_usuario_nome': actor})
                cache.set(f'music-ministry:version:{year}', str(uuid4()), 86400)
                music_events._invalidate_annual()
                return JsonResponse({'item': result})
            records = music_events._read('musica_ministerio_participacoes', event_id=f'eq.{raw["event_id"]}',
                                        person_key=f'eq.{raw["person_key"]}')
            if not records:
                raise ValueError('Registro não encontrado.')
            result = _rpc('musica_ministerio_conferir', {'p_evento': raw['event_id'], 'p_pessoa': raw['person_key'],
                'p_situacao': raw['situacao'], 'p_observacoes': str(raw.get('observacoes') or '').strip(),
                'p_version': int(raw['version']), 'p_usuario_id': identity, 'p_usuario_nome': actor})
            event = music_events._read('musica_ministerio_eventos', id=f'eq.{raw["event_id"]}')[0]
            cache.set(f'music-ministry:version:{str(event["data_evento"])[:4]}', str(uuid4()), 86400)
            music_events._invalidate_annual()
            return JsonResponse({'item': result})
        if action != 'salvar':
            return JsonResponse({'error': 'Operação inválida.'}, status=404)
        year = date.fromisoformat(raw.get('data_evento') or '').year
        if not 2000 <= year <= 2100 or raw.get('conferido') is not True:
            raise ValueError('Confira o evento e confirme a conferência antes de salvar.')
        sources = _sources(year, True)
        people = _people(sources)
        preview = None
        if raw.get('token'):
            preview = cache.get(f'music-ministry:preview:{identity}:{raw["token"]}')
            if preview is None:
                raise ValueError('A prévia expirou. Selecione o arquivo novamente.')
            if preview.get('kind') == 'justificativas':
                raise ValueError('Use Importar justificativas no encontro selecionado. Essa planilha não cria outro encontro.')
        if raw.get('lista_completa') and preview is None:
            raise ValueError('Uma lista nominal é necessária para confirmar a cobertura.')
        records = [dict(r) for r in preview['records']] if preview else []
        from .music_events_dashboard import regional_city
        by_common = {c['comum']: c for c in sources['catalog']}
        overrides = {str(m['row']): m.get('common') for m in raw.get('mappings', []) if m.get('common')}
        for row in records:
            if str(row['row']) in overrides:
                common = by_common.get(overrides[str(row['row'])])
                if not common:
                    raise ValueError('Comum selecionada inválida.')
                row.update(comum=common['comum'], municipio=regional_city(common['cidade']), common_resolved=True)
        payload = event_payload(raw, people, records, raw.get('mappings'))
        if raw.get('event_id'):
            target = next((e for e in sources['events'] if e['id'] == raw['event_id']), None)
            if not target or target.get('arquivo_sha256') or preview is None:
                raise ValueError('Selecione um encontro sem lista para receber a importação.')
            for field in ['titulo', 'tipo', 'data_evento', 'modalidade', 'local', 'familia', 'municipios', 'cargos']:
                expected = sorted(target[field]) if isinstance(target[field], list) else str(target[field])
                actual = sorted(payload[field]) if isinstance(payload[field], list) else str(payload[field])
                if actual != expected:
                    raise ValueError('A importação deve preservar a data e o público do encontro cadastrado.')
            # Não cria ausências retroativas para novos cadastros, nem altera o público histórico.
            snapshots = {r['person_key']: r for r in sources['entries'] if r['event_id'] == target['id']}
            present_keys = {m['key'] for m in raw.get('mappings', [])}
            payload['registros'] = [r for r in payload['registros'] if r['person_key'] in snapshots or r['person_key'] in present_keys]
            for key, snapshot in snapshots.items():
                if key not in {r['person_key'] for r in payload['registros']}:
                    payload['registros'].append(dict(snapshot) if snapshot['situacao'] == 'NAO_APLICA' else
                        {**snapshot, 'situacao': 'CONFERIR', 'observacoes': 'Cadastro atual divergente do público histórico. Conferir.'})
            for entry in payload['registros']:
                previous = snapshots.get(entry['person_key'])
                if previous:
                    # Reimporting attendance must retain the public captured for
                    # this event, even if the current directory has changed.
                    for field in ('roles', 'comum', 'municipio'):
                        entry[field] = previous[field]
                    if previous['situacao'] == 'NAO_APLICA':
                        entry.update(situacao='NAO_APLICA', observacoes=previous['observacoes'])
                if previous and previous['situacao'] == 'PRESENTE' and entry['situacao'] != 'PRESENTE':
                    entry.update(situacao='PRESENTE', observacoes=previous['observacoes'])
            payload['event_id'] = target['id']
        if not payload['registros']:
            raise ValueError('Nenhuma pessoa foi encontrada para o público selecionado.')
        result = _rpc('musica_ministerio_salvar', {'p_evento': payload, 'p_hash': preview['sha256'] if preview else None,
            'p_arquivo': preview['filename'] if preview else None, 'p_usuario_id': identity, 'p_usuario_nome': actor})
        cache.delete('music-ministry:directory:v1')
        cache.delete('music-ministry:identities:v1')
        cache.set(f'music-ministry:version:{year}', str(uuid4()), 86400)
        music_events._invalidate_annual()
        return JsonResponse(result)
    except (ValueError, TypeError, KeyError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível salvar. Verifique a conexão e a aplicação da migração 036. A mesma lista pode ser reenviada com segurança.'}, status=502)


@require_GET
def export(request, file_format):
    if not music_events._allowed(request):
        return JsonResponse({'error': 'Acesso não autorizado.'}, status=403)
    if file_format not in {'pdf', 'excel'}:
        return JsonResponse({'error': 'Formato inválido.'}, status=404)
    try:
        from .music_ministry_reports import export_response
        return export_response(dashboard_data(request), request, file_format)
    except (ValueError, TypeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível gerar o relatório.'}, status=502)
