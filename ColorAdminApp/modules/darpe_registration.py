"""Painel integrado de fichas, documentos assinados e conclusão transacional do DARPE."""
import hashlib
import io
import json
import re
from urllib.parse import quote
from uuid import uuid4

import requests
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .access_control import can_access, filter_rows, service_headers, user_scope, scope_details
from .darpe import _actor, _canonical_city, _denied, _read_all_rows, _regional_rows
from .darpe_registration_domain import ROLES, STATES, combine, matches, summarize, musical_roles, legacy_sam_roles
from .module_access import MODULE_DARPE, can_access_module
from .music_exams import GROUPS
from .darpe_sam import enrich_roles

BUCKET = 'darpe-fichas-assinadas'
MAX_BYTES = 20 * 1024 * 1024
TABLES = {'inscricao': 'darpe_inscricoes', 'cadastro': 'darpe_cadastro'}
METRICS = [
    {'label': 'Fichas preenchidas', 'icon': 'fa-file-lines', 'color': '#2f8de4'},
    {'label': 'Aguardando conclusão', 'icon': 'fa-clock', 'color': '#e6a124'},
    {'label': 'Cadastros concluídos', 'icon': 'fa-user-check', 'color': '#12a594'},
    {'label': 'Fichas digitalizadas', 'icon': 'fa-file-pdf', 'color': '#8265df'},
]


def app_url():
    return getattr(settings, 'DARPE_FICHA_APP_URL', '') or ('' if getattr(settings, 'IS_PRODUCTION', False) else 'http://127.0.0.1:3011/ficha_darpe/')


def _endpoint(table):
    return settings.SUPABASE_URL + '/rest/v1/' + table


def _read(table, identifier):
    response = requests.get(_endpoint(table), headers=service_headers(),
                            params={'id': 'eq.' + str(identifier), 'select': '*', 'limit': 1}, timeout=20)
    response.raise_for_status()
    rows = response.json()
    return rows[0] if rows else None


def _target(request, kind, identifier):
    if kind not in TABLES:
        raise ValueError('Origem da ficha inválida.')
    row = _read(TABLES[kind], identifier)
    if row and row.get('deleted_at'):
        return None
    if row and (not _canonical_city(row.get('cidade')) or not can_access(user_scope(request), {
        'cidade': row.get('cidade'), 'comum': row.get('comum') or row.get('comum_congregacao')
    })):
        return None
    return row


def _identity(request):
    actor = _actor(request)
    if not actor['id']:
        raise ValueError('A sessão não possui autoria válida.')
    scope = user_scope(request)
    return {'p_actor': actor['id'], 'p_nome': actor['name'],
            'p_scope': {key: scope.get(key) for key in ('level', 'municipio', 'comum')}}


def _rpc(name, payload):
    response = requests.post(_endpoint('rpc/' + name), headers=service_headers(), json=payload, timeout=35)
    if response.status_code in {400, 409}:
        return JsonResponse({'error': response.json().get('message', 'Atualize o painel e confira o documento.')}, status=409)
    response.raise_for_status()
    cache.delete('gem:darpe-membership:v1')
    return JsonResponse({'ok': True, 'item': response.json()})


def _unavailable():
    return JsonResponse({'error': 'Não foi possível acessar as fichas do DARPE. Tente novamente.'}, status=503)


def enriched_roles(rows):
    projected = [{**row, **{key: value for key, value in (row.get('dados') or {}).items()
                           if key.startswith('darpe_')},
                  'comum_congregacao': row.get('comum') or row.get('comum_congregacao') or ''}
                 for row in rows]
    try:
        enrich_roles(projected)
    except (requests.RequestException, ValueError):
        pass
    return projected


def visible(request):
    scope = user_scope(request)
    submissions = filter_rows(scope, _regional_rows(_read_all_rows({'table': 'darpe_inscricoes'})))
    registrations = filter_rows(scope, [{**row, 'comum': row.get('comum_congregacao')}
                                      for row in _regional_rows(_read_all_rows({'table': 'darpe_cadastro'}))])
    codes = sorted({match.group() for row in registrations
                    if row.get('darpe_musico_organista') and not any(role in musical_roles(row) for role in ('musico', 'organista'))
                    for match in [re.match(r'BR-\d+-\d+', str(row.get('comum_congregacao') or '').upper())] if match})
    if codes:
        cache_key = 'darpe:legacy-classification:' + hashlib.sha256('|'.join(codes).encode()).hexdigest()
        sources = cache.get(cache_key)
        try:
            if sources is None:
                sources = _read_all_rows({'table': 'musica_acompanhamento_aluno'},
                    select='id,nome_aluno,comum_congregacao,instrumento,cargo_ministerio,status',
                    filters={'or': '(' + ','.join('comum_congregacao.ilike.' + code + '*' for code in codes) + ')'})
                cache.set(cache_key, sources, 300)
            registrations = legacy_sam_roles(registrations, sources)
        except requests.RequestException:
            pass  # Os cadastros permanecem visíveis para conferência manual.
    return combine(enriched_roles(submissions), enriched_roles(registrations))


def selected(request):
    return [row for row in visible(request) if matches(row, request.GET)]


@never_cache
@require_GET
def page(request):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    return render(request, 'pages/darpe_inscricoes.html', {'scope': scope_details(user_scope(request)),
                  'ficha_app_url': app_url(), 'metrics': METRICS, 'group_names': GROUPS})


@never_cache
@require_GET
def dashboard(request):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    try:
        all_rows = visible(request)
        items = [row for row in all_rows if matches(row, request.GET)]
        groups, totals = summarize(items)
        allowed = ['id', 'origem', 'nome', 'municipio', 'comum', 'funcoes', 'cargos', 'sexo', 'processo', 'documento_id',
                   'cadastro_id', 'created_at', 'concluido_at', 'concluido_by_name', 'pdf_disponivel', 'observacao',
                   'encarregado_tipo', 'ministerio_descricao']
        return JsonResponse({'items': [{key: row.get(key) for key in allowed} for row in items],
                             'groups': groups, 'totals': totals, 'states': STATES, 'roles': ROLES,
                             'municipalities': sorted({row['municipio'] for row in all_rows}),
                             'commons': sorted({row['comum'] for row in all_rows}), 'group_names': GROUPS,
                             'years': sorted({str(row.get('created_at') or '')[:4] for row in all_rows if row.get('created_at')}, reverse=True)})
    except (requests.RequestException, ValueError):
        return _unavailable()


def management_data(row, kind):
    data = dict(row.get('dados') or {**row, **(row.get('dados_administrativos') or {})})
    for role in musical_roles(data):
        data['darpe_' + role] = True
    return data


@never_cache
@require_GET
def management_detail(request, kind, record_id):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    try:
        row = _target(request, kind, record_id)
        if not row:
            return JsonResponse({'error': 'Cadastro não encontrado no seu escopo.'}, status=404)
        from .darpe_inscricoes import FIELDS, FUNCTIONS, CHOICES
        role = enriched_roles([row])[0].get('encarregado_tipo')
        functions = {**FUNCTIONS, 'darpe_grupo_canto': 'Grupo de Canto'}
        if role in ('LOCAL', 'REGIONAL'):
            functions['darpe_encarregado'] = 'Encarregado ' + role.title()
        fields = [{'name': name, 'label': label, 'type': field_type, 'choices': CHOICES.get(name, [])}
                  for name, label, field_type, _ in FIELDS]
        return JsonResponse({'data': {key: management_data(row, kind).get(key) for key in
                                     [field['name'] for field in fields] + list(FUNCTIONS) + ['darpe_grupo_canto']},
                             'fields': fields, 'functions': functions,
                             'common': row.get('comum') or row.get('comum_congregacao'), 'city': row.get('cidade'),
                             'revision': row.get('management_revision', 0), 'management_ready': 'management_revision' in row,
                             'process': process_state_for_detail(row)})
    except ValueError as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return _unavailable()


def process_state_for_detail(row):
    from .darpe_registration_domain import process_state
    return STATES[process_state(row)]


@never_cache
@require_POST
def management_write(request, kind, record_id):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    try:
        row = _target(request, kind, record_id)
        if not row:
            return JsonResponse({'error': 'Cadastro não encontrado no seu escopo.'}, status=404)
        body = json.loads(request.body or '{}')
        if not isinstance(body, dict) or body.get('action') not in {'editar', 'excluir'}:
            raise ValueError('Operação inválida.')
        if type(body.get('revision')) is not int or body['revision'] < 0:
            raise ValueError('Atualize o cadastro antes de continuar.')
        changes = body.get('changes', {})
        if not isinstance(changes, dict) or len(json.dumps(changes)) > 20000:
            raise ValueError('Dados inválidos.')
        from .darpe_inscricoes import FIELDS, FUNCTIONS, CHOICES
        allowed = {field[0] for field in FIELDS} | set(FUNCTIONS) | {'darpe_grupo_canto'}
        if set(changes) - allowed:
            raise ValueError('Há campos que não podem ser alterados nesta operação.')
        for key, value in changes.items():
            if key.startswith('darpe_'):
                if type(value) is not bool:
                    raise ValueError('Selecione funções válidas.')
            elif not isinstance(value, str) or len(value) > 180 or any(ord(c) < 32 for c in value):
                raise ValueError('Informe valores válidos, com até 180 caracteres.')
        from .darpe import _normalize_payload
        normalized = _normalize_payload(changes, 'cadastros')
        for key in changes:
            if not key.startswith('darpe_') and normalized.get(key) is None and not key.startswith('data_') and key != 'declaracao_data':
                normalized[key] = ''
        merged = {**management_data(row, kind), **normalized}
        if body['action'] == 'editar':
            if not str(merged.get('nome_completo') or '').strip():
                raise ValueError('Informe o nome completo.')
            if merged.get('darpe_musico') and merged.get('darpe_organista'):
                raise ValueError('Selecione Músico ou Organista, nunca as duas funções.')
            for key, choices in CHOICES.items():
                if key in changes and normalized[key] and normalized[key] not in choices:
                    raise ValueError('Selecione uma opção válida para ' + key.replace('_', ' ') + '.')
            if kind == 'inscricao' and not merged.get('cpf'):
                raise ValueError('A ficha preenchida precisa de um CPF válido.')
            if not changes:
                return JsonResponse({'ok': True, 'unchanged': True})
        return _rpc('darpe_gerir_processo', {**_identity(request), 'p_kind': kind, 'p_target': str(record_id),
                    'p_action': body['action'], 'p_changes': normalized, 'p_revision': body['revision']})
    except (ValueError, TypeError, AttributeError) as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return _unavailable()


def validate_scan(upload):
    if not upload or upload.size > MAX_BYTES:
        raise ValueError('Selecione uma ficha digitalizada de até 20 MB (PDF, JPG ou PNG).')
    ext = str(upload.name).rsplit('.', 1)[-1].lower()
    if ext == 'pdf':
        from .darpe_library import validate_pdf
        return validate_pdf(upload), 'pdf', 'application/pdf'
    if ext not in {'jpg', 'jpeg', 'png'}:
        raise ValueError('Use PDF, JPG ou PNG para a ficha digitalizada.')
    data = upload.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('O documento deve ter no máximo 20 MB.')
    from PIL import Image
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > 40_000_000 or image.format != ('PNG' if ext == 'png' else 'JPEG'):
            raise ValueError()
        image.verify()
    except Exception as exc:
        raise ValueError('Imagem inválida. Use PDF, JPG ou PNG legível.') from exc
    return data, 'png' if ext == 'png' else 'jpg', 'image/png' if ext == 'png' else 'image/jpeg'


@never_cache
@require_POST
def upload_scan(request, kind, record_id):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    try:
        row = _target(request, kind, record_id)
        if not row:
            return JsonResponse({'error': 'Cadastro ou ficha não encontrado no seu escopo.'}, status=404)
        if row.get('inscricao_status') in {'CONCLUIDO', 'DEVOLVIDA'}:
            return JsonResponse({'error': 'Esta ficha já foi concluída ou devolvida. O documento anterior será preservado.'}, status=409)
        identity = _identity(request)
        data, ext, media = validate_scan(request.FILES.get('arquivo'))
        document_id = str(uuid4())
        path = f'{kind}/{record_id}/{document_id}.{ext}'
        response = requests.post(settings.SUPABASE_URL + '/storage/v1/object/' + BUCKET + '/' + path,
                                 headers={**service_headers(), 'Content-Type': media}, data=data, timeout=60)
        response.raise_for_status()
        # Never delete a scan after an ambiguous RPC timeout: the transaction may have committed.
        return _rpc('darpe_receber_ficha_assinada', {**identity, 'p_kind': kind, 'p_target': str(record_id),
                     'p_documento': {'id': document_id, 'object_path': path, 'media_type': media,
                                     'original_name': request.FILES['arquivo'].name[:180], 'byte_size': len(data),
                                     'sha256': hashlib.sha256(data).hexdigest()}})
    except ValueError as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return _unavailable()


@never_cache
@require_POST
def conclude(request, kind, record_id):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    try:
        row = _target(request, kind, record_id)
        if not row:
            return JsonResponse({'error': 'Cadastro ou ficha não encontrado no seu escopo.'}, status=404)
        data = json.loads(request.body or '{}')
        if data.get('assinaturas_conferidas') is not True or not row.get('documento_id'):
            raise ValueError('Anexe a ficha digitalizada e confirme a conferência de todas as assinaturas.')
        # Binding and creation happen only inside one locked database transaction.
        return _rpc('darpe_concluir_inscricao', {**_identity(request), 'p_kind': kind, 'p_target': str(record_id),
                    'p_documento': str(row['documento_id']), 'p_assinaturas': True})
    except (ValueError, AttributeError) as exc:
        return JsonResponse({'error': str(exc) if isinstance(exc, ValueError) else 'Dados inválidos.'}, status=400)
    except requests.RequestException:
        return _unavailable()


@never_cache
@require_POST
def return_submission(request, record_id):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    try:
        if not _target(request, 'inscricao', record_id):
            return JsonResponse({'error': 'Ficha não encontrada no seu escopo.'}, status=404)
        data = json.loads(request.body or '{}')
        reason = data.get('observacao', '')
        if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
            raise ValueError('Informe o motivo da devolução, com até 500 caracteres.')
        return _rpc('darpe_devolver_inscricao', {**_identity(request), 'p_target': str(record_id), 'p_motivo': reason.strip()})
    except (ValueError, AttributeError):
        return JsonResponse({'error': 'Informe o motivo da devolução (até 500 caracteres).'}, status=400)
    except requests.RequestException:
        return _unavailable()


@never_cache
@require_GET
def scan_document(request, document_id):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    try:
        row = _read('darpe_fichas_assinadas', document_id)
        if not row:
            return JsonResponse({'error': 'Documento não encontrado.'}, status=404)
        kind, identifier = ('inscricao', row['inscricao_id']) if row.get('inscricao_id') else ('cadastro', row['cadastro_id'])
        if not _target(request, kind, identifier):
            return _denied()
        path = quote(row['object_path'], safe='/')
        response = requests.get(settings.SUPABASE_URL + '/storage/v1/object/authenticated/' + BUCKET + '/' + path,
                                headers=service_headers(), timeout=60)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != row['sha256']:
            return JsonResponse({'error': 'O documento não passou na verificação de integridade.'}, status=503)
        result = HttpResponse(response.content, content_type=row['media_type'])
        result['Content-Disposition'] = "inline; filename=\"Ficha_assinada\"; filename*=UTF-8''" + quote(row['original_name'], safe='')
        result['X-Content-Type-Options'] = 'nosniff'
        return result
    except requests.RequestException:
        return _unavailable()
