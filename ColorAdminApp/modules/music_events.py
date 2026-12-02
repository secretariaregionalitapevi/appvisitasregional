"""Página operacional dos ensaios e RTs, sobre a migração 029."""
import json
import hashlib
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

import requests
from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from .access_control import can_access, service_headers, user_scope, common_catalog, scope_details
from .module_access import MODULE_MUSICA, can_access_module
from .music_events_import import is_local_conductor_role, parse_workbook, person_names, norm
from .music_events_dashboard import aggregate, code, REGIONAL, regional_city
from .music_events_identity import CommonResolver
from .music_conductor_identity import conductor_name, active_conductor
from ColorAdminApp.utils.supabase_http import supabase_get


def can_open_module(request):
    return can_access_module(request, MODULE_MUSICA)


def _allowed(request):
    return bool(request.session.get('authenticated')) and can_open_module(request)


def _read(table, **params):
    rows = []
    # Reutiliza TLS/conexão entre páginas da mesma consulta.
    with requests.Session() as client:
        while True:
            response = supabase_get(
                f'{settings.SUPABASE_URL}/rest/v1/{table}', headers=service_headers(),
                params={'select': '*', **params, 'offset': len(rows), 'limit': 1000}, timeout=(3.05, 15),
                session=client,
            )
            response.raise_for_status()
            batch = response.json()
            rows.extend(batch)
            if len(batch) < 1000:
                return rows


def _registry():
    registry = cache.get('music-events:registry:v2')
    if registry is None:
        registry = _read('musica_acompanhamento_aluno', select='id,nome_aluno,cargo_ministerio,status,nivel,instrumento,comum_congregacao,municipio,updated_at', order='id.asc')
        cache.set('music-events:registry:v2', registry, 300)
    return registry


def _sam_registry():
    rows=cache.get('music-events:sam-source:v1')
    if rows is None:
        rows=_read('sam_student_sync_state',
            select='source_key,aluno_id,source_common,source_instrument,source_level,source_payload,last_seen_at',
            missing_since='is.null',order='source_key.asc')
        cache.set('music-events:sam-source:v1',rows,60)
    return rows


def _transitions():
    rows = cache.get('sam:transitions:v1')
    if rows is None:
        rows = _read('sam_cadastro_transicoes',
                     select='id,aluno_id,campo,anterior,posterior,effective_at,date_basis',
                     order='effective_at.asc,id.asc')
        cache.set('sam:transitions:v1', rows, 60)
    return rows


def _leaders():
    members = cache.get('music-events:registered-leaders:v1')
    if members is None:
        members = _read(settings.SUPABASE_TABLE_VISITAS_IRMANDADE, select='id,nome,cargo_outros,codigo_comum,comum,cidade,status', cargo_outros='ilike.*encarregado local*', order='id.asc')
        cache.set('music-events:registered-leaders:v1', members, 300)
    return members


def _reviews(events):
    reviews = []
    for start in range(0, len(events), 40):
        ids = 'in.(' + ','.join(e['id'] for e in events[start:start + 40]) + ')'
        try:
            reviews.extend(_read('musica_evento_encarregados', evento_id=ids, order='evento_id.asc,comum_chave.asc'))
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                return [], False
            raise
    from .music_events_justifications import display_note
    from .music_events_justifications import metadata
    expanded = []
    for review in reviews:
        info = metadata(review.get('observacoes'))
        individuals = info.get('pessoas')
        if isinstance(individuals, list) and individuals:
            for individual in individuals:
                if not isinstance(individual, dict) or not str(individual.get('nome') or '').strip():
                    continue
                expanded.append({**review, 'encarregado_nome': individual['nome'],
                                 'situacao': 'NAO_JUSTIFICOU' if individual.get('excluida') else individual.get('situacao') or review['situacao'],
                                 'local_id': individual.get('local_id'),
                                 'observacoes': individual.get('motivo') or info.get('motivo') or ''})
        else:
            expanded.append(review)
    reviews = expanded
    for review in reviews:
        info=metadata(review.get('observacoes'))
        if not review.get('encarregado_nome'):
            review['encarregado_nome']=info.get('nome','')
        review['observacoes'] = display_note(review.get('observacoes'))
    from .music_justification_portal import public_reviews
    reviews.extend(public_reviews(events))
    from .music_events_review_store import ministry_reviews, merge_reviews
    reviews.extend(ministry_reviews(events, _read))
    return merge_reviews(reviews), True


def _latest_event_versions(events):
    """Reimportações do mesmo evento aparecem uma vez, pela versão mais recente."""
    published = {(event.get('data_evento'), event.get('tipo'), event.get('familia'))
                 for event in events if event.get('status') != 'RASCUNHO'}
    latest = {}
    for event in events:
        if (event.get('status') == 'RASCUNHO' and
                (event.get('data_evento'), event.get('tipo'), event.get('familia')) in published):
            continue
        key = (event.get('data_evento'), event.get('tipo'), event.get('familia'),
               norm(event.get('titulo')))
        previous = latest.get(key)
        if previous is None or (str(event.get('created_at') or ''), str(event['id'])) > (
                str(previous.get('created_at') or ''), str(previous['id'])):
            latest[key] = event
    selected = {event['id'] for event in latest.values()}
    return [event for event in events if event['id'] in selected]


def _visible_events(request):
    events = _read('musica_eventos', order='data_evento.desc,id.asc')
    category = request.GET.get('categoria')
    if category in {'ENSAIO_REGIONAL', 'REUNIAO_TECNICA'}:
        events = [event for event in events if event['tipo'] == category]
    scope = user_scope(request)
    if scope['level'] in {'regional', 'global'}:
        return _latest_event_versions(events)
    # A permissão segue a comum de origem, não o município físico do encontro.
    commons = {row['codigo']: row for row in _read('musica_evento_comuns', order='codigo.asc')}
    authorized = set()
    for row in _read('musica_evento_convocacoes', order='evento_id.asc,comum_codigo.asc'):
        common = commons.get(row['comum_codigo'], {})
        location = {'comum': f"{row['comum_codigo']} - {common.get('nome', '')}",
                    'cidade': common.get('municipio')}
        if can_access(scope, location) or (scope['level'] == 'local' and
                str(scope.get('comum', '')).split(' - ')[0] == row['comum_codigo']):
            authorized.add(row['evento_id'])
    # Contagens preliminares ainda não têm convocações SAM; autorizar pela origem,
    # mantendo o filtro por pessoa antes de calcular qualquer indicador.
    from .music_events_dashboard import code
    catalog=common_catalog()
    canonical = {code(x.get('comum')):x for x in catalog}
    resolver=CommonResolver(catalog)
    for row in _read('musica_evento_presencas',situacao='eq.PRESENTE',order='id.asc'):
        common = row.get('comum_codigo') or row.get('comum_informada') or ''
        location = canonical.get(code(common)) or resolver.resolve(common,row.get('municipio_informado')) or {'comum':common,'cidade':row.get('municipio_informado')}
        if can_access(scope,location) or (scope['level']=='local' and code(scope.get('comum'))==code(common)):
            authorized.add(row['evento_id'])
    return _latest_event_versions([event for event in events if event['id'] in authorized])


def page(request, category="ENSAIO_REGIONAL"):
    if not _allowed(request):
        return render(request, 'pages/403.html', {'message': 'Seu perfil não possui acesso à pasta Música.'}, status=403)
    from django.utils import timezone
    return render(request, 'pages/music_events.html', {
        'event_category': category,
        'event_page_title': 'Ensaios Regionais' if category == 'ENSAIO_REGIONAL' else 'Reuniões Técnicas',
        'scope': scope_details(user_scope(request)),
        'annual_year': timezone.localdate().year,
    })


@require_http_methods(['GET', 'POST'])
def api_events(request):
    if not _allowed(request):
        return JsonResponse({'error': 'Acesso não autorizado à pasta Música.'}, status=403)
    try:
        scope = user_scope(request)
        manager = scope['level'] in {'regional', 'global'}
        if request.method == 'POST':
            if not manager:
                return JsonResponse({'error': 'Somente a administração regional pode criar eventos.'}, status=403)
            raw = json.loads(request.body or '{}')
            title = str(raw.get('titulo') or '').strip()
            event_date = date.fromisoformat(str(raw.get('data_evento') or '')).isoformat()
            kind, family = raw.get('tipo'), raw.get('familia', 'GERAL')
            if not title or len(title) > 180 or kind not in {'ENSAIO_REGIONAL', 'REUNIAO_TECNICA'}:
                raise ValueError('Informe título, data e tipo válidos.')
            if family not in {'GERAL', 'CORDAS', 'MADEIRAS', 'METAIS'}:
                raise ValueError('Família inválida.')
            if kind == 'ENSAIO_REGIONAL':
                family = 'GERAL'
            bases = _read('musica_evento_bases', id=f"eq.{raw.get('base_id')}", homologada_em='not.is.null')
            if not bases:
                raise ValueError('Selecione uma base SAM homologada.')
            profile = request.session.get('user_profile') or {}
            user_id = request.session.get('user_id') or profile.get('user_id')
            actor = profile.get('full_name') or profile.get('nome') or profile.get('name') or profile.get('email')
            if not user_id or not actor:
                return JsonResponse({'error': 'Atualize sua sessão para identificar o responsável.'}, status=401)
            payload = {'titulo': title, 'data_evento': event_date, 'tipo': kind, 'familia': family,
                       'base_id': bases[0]['id'], 'status': 'RASCUNHO',
                       'created_by_user_id': str(user_id), 'created_by_name': actor,
                       'updated_by_user_id': str(user_id), 'updated_by_name': actor,
                       'observacoes': str(raw.get('observacoes') or '')[:4000]}
            response = requests.post(f'{settings.SUPABASE_URL}/rest/v1/musica_eventos',
                                     headers=service_headers('return=representation'), json=payload, timeout=15)
            response.raise_for_status()
            _invalidate_annual()
            return JsonResponse({'item': response.json()[0]}, status=201)
        with ThreadPoolExecutor(max_workers=2) as executor:
            events_future = executor.submit(_visible_events, request)
            bases_future = executor.submit(_read, 'musica_evento_bases', order='referencia.desc,id.asc') if manager else None
            events = events_future.result()
            bases = bases_future.result() if bases_future else []
        # A lista não expõe documentos, hashes, observações privadas ou população nominal.
        bases = [{'id': row['id'], 'referencia': row['referencia'], 'origem': row['origem'],
                  'homologada': bool(row.get('homologada_em'))} for row in bases]
        return JsonResponse({'items': events, 'bases': bases, 'can_manage': manager})
    except (ValueError, TypeError):
        return JsonResponse({'error': 'Confira título, data, tipo, família e base SAM homologada.'}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível consultar ou salvar os eventos. Confira a conexão e a migração 029.'}, status=502)


@require_http_methods(['GET'])
def api_detail(request, event_id):
    if not _allowed(request):
        return JsonResponse({'error': 'Acesso não autorizado.'}, status=403)
    try:
        event = next((row for row in _visible_events(request) if row['id'] == str(event_id)), None)
        if event is None:
            return JsonResponse({'error': 'Evento não encontrado ou fora do seu escopo.'}, status=404)
        scope = user_scope(request)
        frequency = _read('musica_evento_frequencia', evento_id=f'eq.{event_id}', order='municipio.asc,comum.asc')
        if scope['level'] not in {'global', 'regional'}:
            frequency = [row for row in frequency if can_access(scope, {
                'comum': f"{row['comum_codigo']} - {row['comum']}", 'cidade': row['municipio']}) or
                (scope['level'] == 'local' and str(scope.get('comum', '')).split(' - ')[0] == row['comum_codigo'])]
        # Resumos físicos podem conter outras comuns: só a administração regional os recebe.
        locations = _read('musica_evento_resumo_local', evento_id=f'eq.{event_id}', order='nome.asc') if scope['level'] in {'global', 'regional'} else []
        counts = []
        instruments, roles, families = Counter(), Counter(), Counter()
        if scope['level'] in {'global', 'regional'}:
            grouped = {}
            for row in _read('musica_evento_presencas', evento_id=f'eq.{event_id}', situacao='eq.PRESENTE', order='id.asc'):
                common = row.get('comum_informada') or row.get('comum_codigo') or 'Não informada'
                code = re.match(r'^(BR-\d+-\d+)', common)
                key = (code.group(1) if code else norm(common), norm(row.get('municipio_informado')))
                group = grouped.setdefault(key, {'comum': common, 'municipio': row.get('municipio_informado') or 'Não informado',
                    'MUSICO': 0, 'ORGANISTA': 0, 'MINISTERIO': 0, 'APOIO': 0, 'IRMANDADE': 0, 'total': 0})
                group[row['categoria']] += 1
                group['total'] += 1
                roles[row.get('cargo') or 'Não informado'] += 1
                if row['categoria'] in {'MUSICO', 'ORGANISTA'}:
                    instruments[row.get('instrumento') or 'Não informado'] += 1
                    families[row.get('familia') or 'OUTROS'] += 1
            counts = sorted(grouped.values(), key=lambda x: (x['municipio'], x['comum']))
        return JsonResponse({'item': event, 'frequency': frequency, 'locations': locations,
                             'counts': counts, 'instruments': dict(instruments), 'roles': dict(roles), 'families': dict(families)})
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível carregar o evento.'}, status=502)


@require_http_methods(['POST'])
def api_import(request, action):
    if not _allowed(request) or user_scope(request)['level'] not in {'regional', 'global'}:
        return JsonResponse({'error': 'Importação restrita à administração regional.'}, status=403)
    profile = request.session.get('user_profile') or {}
    actor_id = request.session.get('user_id') or profile.get('user_id')
    actor = profile.get('full_name') or profile.get('nome') or profile.get('name') or profile.get('email')
    if not actor_id or not actor:
        return JsonResponse({'error': 'Entre novamente para identificar o responsável.'}, status=401)
    try:
        if action == 'previa':
            upload = request.FILES.get('arquivo')
            if not upload or not upload.name.lower().endswith('.xlsx') or upload.size > 15 * 1024 * 1024:
                raise ValueError('Selecione um arquivo .xlsx de até 15 MB.')
            result = parse_workbook(upload.read())
            token = uuid4().hex
            cache.set(f'music-events-import:{actor_id}:{token}', result, 1800)
            return JsonResponse({'token': token, **{key: value for key, value in result.items() if key != 'records'}})
        if action != 'confirmar':
            return JsonResponse({'error': 'Operação inválida.'}, status=404)
        raw = json.loads(request.body or '{}')
        token = str(raw.get('token') or '')
        result = cache.get(f'music-events-import:{actor_id}:{token}')
        if not result:
            raise ValueError('A prévia expirou. Selecione o arquivo novamente.')
        day = date.fromisoformat(str(raw.get('data_evento') or '')).isoformat()
        if raw.get('conferido') is not True:
            raise ValueError('Confirme a conferência de datas, duplicidades e classificação.')
        title = str(raw.get('titulo') or '').strip()
        kind, family = raw.get('tipo'), raw.get('familia') or 'GERAL'
        if not title or len(title) > 180 or kind not in {'ENSAIO_REGIONAL', 'REUNIAO_TECNICA'} or family not in {'GERAL', 'CORDAS', 'MADEIRAS', 'METAIS'}:
            raise ValueError('Confira título, tipo e família.')
        if kind == 'ENSAIO_REGIONAL':
            family = 'GERAL'
            from .music_events_calendar import regular_destinations
            from .music_events_identity import normalized_city
            destinations = regular_destinations(day)
            invalid = sorted({row['local'] for row in result['records']
                              if destinations is not None and normalized_city(row['local']) not in destinations})
            if invalid:
                raise ValueError('LOCAIS INCOMPATÍVEIS COM A DATA DO ENSAIO: ' + ', '.join(invalid)
                                 + '. CONFIRA A COLUNA LOCAL_ENSAIO ANTES DE IMPORTAR.')
        response = requests.post(f'{settings.SUPABASE_URL}/rest/v1/rpc/musica_evento_importar_appcont',
            headers=service_headers(), json={'p_hash': result['sha256'], 'p_titulo': title, 'p_data': day,
                'p_tipo': kind, 'p_familia': family, 'p_usuario_id': str(actor_id), 'p_usuario_nome': actor,
                'p_resumo': {k: v for k, v in result.items() if k != 'records'}, 'p_registros': result['records']}, timeout=90)
        response.raise_for_status()
        _invalidate_annual()
        return JsonResponse(response.json())
    except (ValueError, TypeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível confirmar a importação. Verifique a conexão e se a migração 030 foi aplicada. Você pode repetir a confirmação; o mesmo arquivo não será duplicado.'}, status=502)


def dashboard_data(request, *, include_history=True, history_only=False):
    events = _visible_events(request)
    filters = {key:request.GET.get(key,'').strip() for key in
               ('evento','ano','mes','inicio','fim','tipo','status','busca','local','origem')}
    filters.update(municipios=request.GET.getlist('municipio'), comuns=request.GET.getlist('comum'))
    if request.GET.get('inicial') == '1' and not filters['evento'] and events:
        filters['evento'] = events[0]['id']
    filters['origem'] = filters.get('origem') or 'regional'
    if filters['origem'] not in {'regional','visitantes','todos'}:
        raise ValueError('Origem inválida.')
    chosen = aggregate(events,[],[],[],filters)['events']
    sam_filters={**filters,'municipios':list(filters['municipios']),'comuns':list(filters['comuns'])}
    # Sem recorte manual, um ensaio regular acompanha somente os municípios do ciclo.
    if chosen and not filters['municipios'] and filters['origem'] == 'regional':
        from .music_events_calendar import regular_destinations
        cycles = [regular_destinations(e['data_evento']) if e['tipo'] == 'ENSAIO_REGIONAL' else None for e in chosen]
        if all(cycles):
            filters['municipios'] = sorted({regional_city(city) for cycle in cycles for city in cycle})
    history_filters=dict(filters);history_filters.pop('evento',None)
    history_events=aggregate(events,[],[],[],history_filters)['events']
    if not include_history:
        history_events = chosen
    records, locations, frequencies, eligible = [],[],[],[]
    # Todas as fontes independentes iniciam juntas, inclusive os cadastros maiores.
    with ThreadPoolExecutor(max_workers=8) as executor:
        catalog_future = executor.submit(common_catalog) if chosen or history_events else None
        if not history_only:
            registry_future = executor.submit(_registry)
            sam_registry_future = executor.submit(_sam_registry)
            leaders_future = executor.submit(_leaders)
            reviews_future = executor.submit(_reviews, chosen)
            transitions_future = executor.submit(_transitions)
        pending = []
        for start in range(0,len(history_events),40):
            batch = history_events[start:start+40]
            ids = 'in.(' + ','.join(e['id'] for e in batch) + ')'
            pending.append((records, executor.submit(_read,'musica_evento_presencas',select='id,evento_id,local_id,sam_pessoa_id,nome,comum_codigo,comum_informada,municipio_informado,categoria,instrumento,familia,nivel,cargo,situacao',evento_id=ids,situacao='eq.PRESENTE',order='id.asc')))
            pending.append((locations, executor.submit(_read,'musica_evento_locais',select='id,evento_id,nome',evento_id=ids,order='id.asc')))
            if not history_only and any(e.get('base_id') for e in batch):
                pending.append((frequencies, executor.submit(_read,'musica_evento_frequencia',evento_id=ids,order='evento_id.asc,comum_codigo.asc')))
                pending.append((eligible, executor.submit(_read,'musica_evento_elegiveis',evento_id=ids,order='evento_id.asc,sam_pessoa_id.asc')))
        for target, future in pending:
            target.extend(future.result())
        catalog = catalog_future.result() if catalog_future else []
        if not history_only:
            registry = registry_future.result()
            sam_states = sam_registry_future.result()
            members = leaders_future.result()
            reviews, review_available = reviews_future.result()
            transitions = transitions_future.result()
    scope = user_scope(request)
    from .music_events_calendar import validated_sites
    locations = validated_sites(events, locations)
    used_sites = {row.get('local_id') for row in records}
    locations = [site for site in locations if not site.get('local_inconsistente') or site['id'] in used_sites]
    records=CommonResolver(catalog).records(records)
    if scope['level'] not in {'regional','global'}:
        canonical = {code(x.get('comum')):x for x in catalog}
        resolver=CommonResolver(catalog)
        def permitted(row):
            common = row.get('comum_codigo') or row.get('comum_informada') or ''
            location = canonical.get(code(common)) or resolver.resolve(common,row.get('municipio_informado')) or {'comum':common,'cidade':row.get('municipio_informado')}
            return can_access(scope,location) or (scope['level']=='local' and code(scope.get('comum'))==code(common))
        records = [x for x in records if permitted(x)]
        frequencies = [x for x in frequencies if permitted({'comum_codigo':x['comum_codigo'],'municipio_informado':x['municipio']})]
        eligible = [x for x in eligible if permitted(x)]
    if history_only:
        from .music_events_evolution import evolution
        return {'evolution': evolution(events, records, locations, filters, catalog)}
    result = aggregate(events,records,locations,frequencies,filters,catalog,eligible)
    result['allow_original'] = scope['level'] in {'regional', 'global'}
    if result['allow_original']:
        from .music_events_attendance import attendance_overview
        result['attendance_overview'] = attendance_overview(events, records, locations, filters, catalog)
    if result['allow_original']:
        from .music_events_closing import physical_closings
        result['physical_closings'] = physical_closings(result['events'], records, locations)
    from .music_events_registry import attach_registry
    from .music_sam_population import current_sam_people
    sam_people=current_sam_people(sam_states,registry,catalog)
    if scope['level'] not in {'regional','global'}:
        registry=[r for r in registry if permitted({'comum_codigo':r.get('comum_congregacao'),'municipio_informado':r.get('municipio')})]
        sam_people=[r for r in sam_people if permitted({'comum_codigo':r.get('comum_congregacao'),'municipio_informado':r.get('municipio')})]
    attach_registry(result,sam_people,catalog,include_zero=True)
    from .music_events_participation import participation
    result['sam_participation'] = participation({**result,'filters':sam_filters}, sam_people, records,
        [common for common in catalog if can_access(scope, common)])
    from .music_events_conductors import summarize
    if scope['level'] not in {'regional','global'}:
        reviews=[r for r in reviews if permitted({'comum_codigo':r['comum_chave'],'municipio_informado':r['municipio']})]
        members=[r for r in members if permitted({'comum_codigo':r.get('codigo_comum') or r.get('comum'),'municipio_informado':r.get('cidade')})]
    # Destinos do ciclo não limitam a origem de quem compareceu ao ensaio.
    conductor_catalog = [common for common in catalog if can_access(scope, common)]
    result['conductors']=summarize(chosen,records,locations,reviews,sam_filters,conductor_catalog,frequencies,registry,transitions=transitions,members=members)
    from .music_events_leaders import attach_leaders
    if scope['level'] not in {'regional','global'}:
        members=[r for r in members if permitted({'comum_codigo':r.get('codigo_comum') or r.get('comum'),'municipio_informado':r.get('cidade')})]
    attach_leaders(result,registry,catalog,members)
    result['conductors']['available']=review_available
    resolver=CommonResolver(catalog)
    leaders_by_common=defaultdict(set)
    for people,name_field,role_field,common_field,code_field,city_field in [
        (registry,'nome_aluno','cargo_ministerio','comum_congregacao','codigo_comum','municipio'),
        (members,'nome','cargo_outros','comum','codigo_comum','cidade')]:
        for person in people:
            if not is_local_conductor_role(person.get(role_field)) or norm(person.get('status')) in {'INATIVO','EXCLUIR'}:
                continue
            common=resolver.resolve(person.get(code_field) or person.get(common_field),
                                    person.get(city_field) or person.get('municipio'))
            if common:
                leaders_by_common[code(common['comum'])].update(
                    conductor_name(name, code(common['comum'])) for name in person_names(person.get(name_field))
                    if active_conductor(name))
    result['conductors']['catalog']=[
        {'key':code(common['comum']),'name':common['comum'],'city':common['cidade'],
         'encarregados':sorted(leaders_by_common.get(code(common['comum']),set()),key=norm)}
        for common in catalog if norm(common.get('cidade')) in {norm(c) for c in REGIONAL}
        and can_access(scope,common)
        and (not sam_filters['municipios'] or norm(regional_city(common['cidade'])) in {norm(regional_city(c)) for c in sam_filters['municipios']})
        and (not sam_filters['comuns'] or code(common['comum']) in sam_filters['comuns'])]
    result['conductors']['sites']=[{'id':x['id'],'evento_id':x['evento_id'],'nome':x['nome']} for x in locations if x['evento_id'] in {e['id'] for e in chosen}]
    if len(chosen)==1:
        from .music_events_conductors import attach_common_attendance
        attach_common_attendance(result)
    elif len(chosen)>1:
        for row in result['rows']:row['encarregado']='Ver conferência por evento'
    from .music_events_evolution import evolution
    result['evolution']=evolution(events,records,locations,filters,catalog) if include_history else None
    # Não listar locais de outros territórios a perfis restritos.
    if scope['level'] not in {'regional','global'}:
        visible_sites = {x['local_id'] for x in records}
        result['options']['locations'] = [x for x in result['options']['locations'] if x['id'] in visible_sites]
        result['conductors']['sites'] = [x for x in result['conductors']['sites'] if x['id'] in visible_sites]
    return result


@require_http_methods(['POST'])
def api_conductor(request,event_id):
    if not _allowed(request):return JsonResponse({'error':'Acesso não autorizado.'},status=403)
    try:
        from .music_events_conductors import LABELS
        event=next((e for e in _visible_events(request) if e['id']==str(event_id)),None)
        if not event:return JsonResponse({'error':'Evento não encontrado ou fora do seu escopo.'},status=404)
        if event['status']=='ENCERRADO':return JsonResponse({'error':'Reabra o evento antes de alterar a conferência.'},status=409)
        raw=json.loads(request.body or '{}');key=str(raw.get('comum_chave') or '')
        common=next((x for x in common_catalog() if code(x.get('comum'))==key),None)
        if not common:
            rows=_read('musica_evento_presencas',evento_id=f'eq.{event_id}',order='id.asc')
            source=next((x for x in rows if code(x.get('comum_codigo') or x.get('comum_informada'))==key),None)
            if source:common={'comum':source.get('comum_informada') or key,'cidade':source.get('municipio_informado') or 'Não informado'}
        scope=user_scope(request)
        if not common or not (can_access(scope,common) or (scope['level']=='local' and code(scope.get('comum'))==key)):
            return JsonResponse({'error':'Comum não identificada ou fora do seu escopo.'},status=403)
        person_name=str(raw.get('encarregado_nome') or '').strip()
        identity = lambda name: norm(conductor_name(name, key))
        if person_name and not active_conductor(person_name):
            raise ValueError('Esta pessoa não exerce mais a função de encarregado local.')
        explicit_person_name=bool(person_name)
        from .music_events_justifications import metadata, pack_metadata
        existing_rows=_read('musica_evento_encarregados',evento_id=f'eq.{event_id}',comum_chave='eq.'+key)
        if not person_name and len(existing_rows)==1:
            person_name=str(existing_rows[0].get('encarregado_nome')
                            or metadata(existing_rows[0].get('observacoes')).get('nome') or '').strip()
        elif not person_name and len(existing_rows)>1:
            raise ValueError('Selecione qual encarregado terá a situação alterada.')
        if not person_name and not existing_rows and raw.get('situacao') not in {'SEM_ENCARREGADO','NAO_INFORMADO'}:
            raise ValueError('Selecione o encarregado que terá a situação registrada.')
        if explicit_person_name:
            stored_name=next((str(row.get('encarregado_nome')
                                  or metadata(row.get('observacoes')).get('nome') or '').strip()
                              for row in existing_rows
                              if identity(row.get('encarregado_nome')
                                      or metadata(row.get('observacoes')).get('nome'))==identity(person_name)),None)
            if stored_name is not None:
                person_name=stored_name
            else:
                resolver=CommonResolver(common_catalog())
                registered_people=_registry()+[
                    {**person,'nome_aluno':person.get('nome'),'cargo_ministerio':person.get('cargo_outros'),
                     'comum_congregacao':person.get('codigo_comum') or person.get('comum'),
                     'municipio':person.get('cidade')}
                    for person in _leaders()]
                registered=[name for person in registered_people
                            if is_local_conductor_role(person.get('cargo_ministerio'))
                            and norm(person.get('status')) not in {'INATIVO','EXCLUIR'}
                            and resolver.resolve(person.get('comum_congregacao'),person.get('municipio'))==common
                            for name in person_names(person.get('nome_aluno')) if identity(name)==identity(person_name)]
                names={conductor_name(name, key) for name in registered}
                if len(names)!=1:
                    raise ValueError('Selecione um encarregado local ativo e cadastrado nesta comum.')
                person_name=next(iter(names))
        status=raw.get('situacao');notes=str(raw.get('observacoes') or '').strip()
        if len(notes)>500:raise ValueError('Use até 500 caracteres na observação.')
        if status not in LABELS:raise ValueError('Situação inválida.')
        if status=='JUSTIFICOU' and not notes:raise ValueError('Informe a justificativa ou a referência recebida.')
        local=raw.get('local_id') if status=='PRESENTE' else None
        if status=='PRESENTE' and not local:raise ValueError('Selecione o local de comparecimento.')
        if status=='PRESENTE':
            from .music_events_calendar import valid_destination
            sites = _read('musica_evento_locais',evento_id=f'eq.{event_id}',id='eq.'+str(local))
            if not sites or not valid_destination(event, sites[0]):
                raise ValueError('LOCAL INCOMPATÍVEL COM A DATA DO ENSAIO. CONFIRA O DESTINO DO ENCARREGADO LOCAL.')
        profile=request.session.get('user_profile') or {};actor_id=request.session.get('user_id') or profile.get('user_id')
        actor=profile.get('full_name') or profile.get('nome') or profile.get('name') or profile.get('email')
        if not actor_id or not actor:return JsonResponse({'error':'Entre novamente para identificar o responsável.'},status=401)
        existing=[row for row in existing_rows
                  if identity(row.get('encarregado_nome') or metadata(row.get('observacoes')).get('nome'))==identity(person_name)]
        imported = getattr(request, '_justification_metadata', None)
        prior_metadata = metadata(existing[0].get('observacoes')) if existing else {}
        if status == 'JUSTIFICOU' and imported:
            if person_name:
                imported['nome'] = person_name
            notes = pack_metadata(imported)
        elif status == 'JUSTIFICOU' and prior_metadata and not prior_metadata.get('excluida'):
            notes = pack_metadata({**prior_metadata, 'motivo': notes})
        payload={'municipio':common['cidade'],'comum_nome':common['comum'],'encarregado_nome':person_name,
                 'situacao':status,'local_id':local,
                 'observacoes':notes,'updated_by_user_id':str(actor_id),'updated_by_name':actor}
        params=None
        if existing:method=requests.patch;params={'id':'eq.'+existing[0]['id']}
        else:
            method=requests.post;payload.update(evento_id=str(event_id),comum_chave=key,created_by_user_id=str(actor_id),created_by_name=actor)
        response=method(f'{settings.SUPABASE_URL}/rest/v1/musica_evento_encarregados',headers=service_headers('return=representation'),json=payload,params=params,timeout=15)
        from .music_events_review_store import missing_person_column, save_grouped_review
        if missing_person_column(response):
            response = save_grouped_review(event_id, key, payload, existing_rows)
        response.raise_for_status()
        try:
            returned = response.json()
        except ValueError:
            returned = None
        if not isinstance(returned, list) or not returned:
            # Confirm the write with a read when PostgREST omits the representation.
            if existing:
                return JsonResponse({'error': 'O registro mudou antes da gravação. Atualize a lista e tente novamente.'}, status=409)
            if response.status_code not in {200, 201, 204}:
                return JsonResponse({'error': 'O banco não confirmou a justificativa. Atualize a lista antes de repetir.'}, status=502)
            returned = _read('musica_evento_encarregados', evento_id=f'eq.{event_id}',
                             comum_chave='eq.' + key, encarregado_nome='eq.' + person_name)
            if not returned:
                return JsonResponse({'error': 'Não foi possível confirmar a gravação no banco. Atualize a lista antes de repetir.'}, status=502)
        _invalidate_annual()
        cache.set(f'music-ministry:version:{str(event["data_evento"])[:4]}', uuid4().hex, 86400)
        return JsonResponse({'item': returned[0]})
    except (ValueError,TypeError) as exc:return JsonResponse({'error':str(exc)},status=400)
    except requests.RequestException:return JsonResponse({'error':'Não foi possível salvar. Confira a conexão e aplique a migração 056 para habilitar as conferências individuais dos encarregados.'},status=502)


@require_http_methods(['GET'])
def api_dashboard(request):
    if not _allowed(request):
        return JsonResponse({'error':'Acesso não autorizado.'},status=403)
    try:
        scope = user_scope(request)
        identity = str(request.session.get('user_id') or '')
        generation = cache.get('music-events:annual-generation', '0')
        query = request.GET.copy()
        query.pop('atualizar', None)
        signature = hashlib.sha256(json.dumps([identity, scope, query.urlencode(), generation],
                                               ensure_ascii=False, sort_keys=True, default=str).encode('utf-8')).hexdigest()
        key = f'music-events:dashboard:v1:{signature}'
        result = None if request.GET.get('atualizar') == '1' else cache.get(key)
        if result is None:
            result = dashboard_data(request, include_history=False)
            cache.set(key, result, 30)
        return JsonResponse(result)
    except requests.RequestException:
        return JsonResponse({'error':'Não foi possível carregar os indicadores. Tente atualizar novamente.'},status=502)


@require_http_methods(['GET'])
def api_evolution(request):
    if not _allowed(request):
        return JsonResponse({'error': 'Acesso não autorizado.'}, status=403)
    try:
        return JsonResponse(dashboard_data(request, history_only=True))
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível carregar o histórico.'}, status=502)


def _annual_sources(year):
    # O calendário é regional; o resultado nominal e as comuns passam pelo escopo abaixo.
    events = _read('musica_eventos', select='id,titulo,data_evento,tipo,familia,status,base_id,created_at',
                   tipo='eq.ENSAIO_REGIONAL', data_evento=f'gte.{year}-01-01',
                   **{'and': f'(data_evento.lt.{year + 1}-01-01)'}, order='data_evento.asc,id.asc')
    events = _latest_event_versions(events)
    records, sites, invitations = [], [], []
    with ThreadPoolExecutor(max_workers=8) as executor:
        registry_future = executor.submit(_registry)
        sam_registry_future = executor.submit(_sam_registry)
        leaders_future = executor.submit(_leaders)
        transitions_future = executor.submit(_transitions)
        catalog_future = executor.submit(common_catalog)
        review_future = executor.submit(_reviews, events)
        pending = []
        for start in range(0, len(events), 40):
            ids = 'in.(' + ','.join(e['id'] for e in events[start:start + 40]) + ')'
            pending.append((records, executor.submit(_read, 'musica_evento_presencas', evento_id=ids,
                select='id,evento_id,local_id,sam_pessoa_id,pessoa_chave,origem_registro_id,nome,comum_codigo,comum_informada,municipio_informado,categoria,instrumento,familia,nivel,cargo,situacao',
                situacao='eq.PRESENTE', order='id.asc')))
            pending.append((sites, executor.submit(_read, 'musica_evento_locais', evento_id=ids,
                select='id,evento_id,nome,municipio', order='id.asc')))
            pending.append((invitations, executor.submit(_read, 'musica_evento_convocacoes', evento_id=ids,
                select='evento_id,comum_codigo,local_referencia_id,encarregado_situacao,encarregado_observacoes',
                order='evento_id.asc,comum_codigo.asc')))
        for target, future in pending:
            target.extend(future.result())
        reviews, available = review_future.result()
        from .music_sam_population import current_sam_people
        registry=registry_future.result();catalog=catalog_future.result()
        return {'events': events, 'records': records, 'sites': sites, 'registry': registry,
                'reference_people':current_sam_people(sam_registry_future.result(),registry,catalog),
                'catalog': catalog, 'reviews': reviews, 'members': leaders_future.result(),
                'invitations': invitations, 'review_available': available, 'transitions': transitions_future.result()}


def _invalidate_annual():
    cache.set('music-events:annual-generation', uuid4().hex, None)


def annual_dashboard_data(request):
    from django.utils import timezone
    from .music_events_annual import annual_data
    year = int(request.GET.get('ano') or timezone.localdate().year)
    if not 2000 <= year <= 2100:
        raise ValueError('Selecione um ano entre 2000 e 2100.')
    status = request.GET.get('situacao')
    if status and status not in {'no_participation', 'no_musicians', 'no_organists', 'no_leader'}:
        raise ValueError('Filtro de acompanhamento inválido.')
    generation = cache.get('music-events:annual-generation', '0')
    key = f'music-events:annual-sources:v2:{year}:{generation}'
    sources = None if request.GET.get('atualizar') == '1' else cache.get(key)
    if sources is None:
        sources = _annual_sources(year)
        cache.set(key, sources, 60)
    # Só as fontes são compartilhadas no servidor. Escopo e filtros são reaplicados a cada chamada.
    result = annual_data(**sources, year=year, scope=user_scope(request),
                         cities=request.GET.getlist('municipio'), commons=request.GET.getlist('comum'))
    if status:
        result['rows'] = [row for row in result['rows'] if row[status]]
    return result


@require_http_methods(['GET'])
def api_annual(request):
    if not _allowed(request):
        return JsonResponse({'error': 'Acesso não autorizado.'}, status=403)
    try:
        return JsonResponse(annual_dashboard_data(request))
    except (ValueError, TypeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível carregar o acompanhamento anual.'}, status=502)


@require_http_methods(['GET'])
def export_annual(request):
    if not _allowed(request):
        return JsonResponse({'error': 'Acesso não autorizado.'}, status=403)
    try:
        from .music_events_annual_reports import export_response
        return export_response(annual_dashboard_data(request), request)
    except (ValueError, TypeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível gerar o relatório anual.'}, status=502)


@require_http_methods(['GET'])
def export_dashboard(request, file_format):
    if not _allowed(request):
        return JsonResponse({'error':'Acesso não autorizado.'},status=403)
    if file_format not in {'excel','pdf'}:
        return JsonResponse({'error':'Formato inválido.'},status=404)
    try:
        from .music_events_reports import export_response
        data = dashboard_data(request, include_history=request.GET.get('relatorio') == 'executivo')
        if request.GET.get('relatorio') == 'participacao':
            data={**data,'filters':data.get('sam_participation',{}).get('scope_filters',data['filters'])}
        if request.GET.get('relatorio') == 'geral':
            if not data.get('attendance_overview'):
                return JsonResponse({'error': 'Relatório global restrito à administração regional.'}, status=403)
            from .music_events_attendance import general_report
            data = general_report(data)
        dates = {str(event['data_evento'])[:10] for event in data.get('events', [])}
        if (file_format == 'pdf' and request.GET.get('relatorio', 'comuns') == 'comuns' and len(dates) == 1
                and all(event['tipo'] == 'ENSAIO_REGIONAL' for event in data['events'])
                and data.get('filters', {}).get('origem', 'regional') == 'regional'):
            from copy import copy
            from .music_events_annual import annual_comparison
            annual_request = copy(request)
            annual_request.GET = request.GET.copy()
            day = next(iter(dates))
            annual_request.GET['ano'] = day[:4]
            annual_request.GET.pop('situacao', None)
            data['comparison'] = annual_comparison(annual_dashboard_data(annual_request), day)
        return export_response(data,request,file_format)
    except requests.RequestException:
        return JsonResponse({'error':'Não foi possível consultar os dados para exportação.'},status=502)
