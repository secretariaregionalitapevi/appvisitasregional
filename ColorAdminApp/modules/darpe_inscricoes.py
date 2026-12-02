"""Inscrição pública no DARPE; recebimento restrito à pasta e ao território."""
import json
import re
from datetime import date
from hashlib import sha256
from uuid import uuid4

import requests
from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .access_control import can_access, common_catalog, filter_rows, service_headers, user_scope
from .darpe import _actor, _canonical_city, _denied, _normalize_payload
from .module_access import MODULE_DARPE, can_access_module

TABLE = 'darpe_inscricoes'
CONSENT = ('Autorizo a Congregação Cristã no Brasil – CCB a tratar meus dados pessoais, '
           'inclusive sensíveis, para a gestão da Música, os quais não serão divulgados a terceiros.')
DECLARATION = ('DECLARO ser de minha livre e espontânea vontade o propósito de colaborar na realização '
               'de evangelização promovida pela Congregação Cristã no Brasil em estabelecimentos atendidos pelo DARPE. '
               'DECLARO ainda estar ciente dos riscos inerentes ao exercício destas atividades, '
               'não havendo objeção por parte dos meus familiares.')
FIELDS = [
    ('nome_completo', 'Nome completo (sem abreviações)', 'text', True),
    ('nivel_sam', 'Nível registrado no SAM', 'text', True),
    ('instrumento_oficializado', 'Instrumento e tonalidade registrados no SAM', 'text', True),
    ('cpf', 'CPF', 'text', True), ('rg', 'RG', 'text', True),
    ('data_nascimento', 'Data de nascimento', 'date', True),
    ('sexo', 'Sexo', 'select', True), ('estado_civil', 'Estado civil', 'select', True),
    ('data_batismo', 'Data de batismo', 'date', True),
    ('logradouro', 'Logradouro', 'text', True), ('numero', 'Número', 'text', True),
    ('complemento', 'Complemento', 'text', False), ('bairro', 'Bairro', 'text', True),
    ('cidade_endereco', 'Cidade do endereço', 'text', True), ('uf', 'Estado (UF)', 'text', True),
    ('cep', 'CEP', 'text', True), ('ddd', 'DDD', 'text', True),
    ('telefone', 'Telefone', 'text', True),
    ('whatsapp_secretario', 'WhatsApp do Secretário do DARPE responsável pelas assinaturas', 'text', True),
    ('declaracao_local', 'Local da declaração', 'text', True),
    ('declaracao_data', 'Data da declaração', 'date', True),
    ('anciao', 'Nome do Ancião', 'text', False),
    ('cooperador', 'Nome do Cooperador Oficial', 'text', False),
    ('encarregado_regional', 'Nome do Encarregado Regional', 'text', False),
    ('encarregado_local', 'Nome do Encarregado Local', 'text', False),
]
CHOICES = {'sexo': ['Masculino', 'Feminino'],
           'estado_civil': ['Solteiro(a)', 'Casado(a)', 'Viúvo(a)', 'Divorciado(a)', 'Separado(a)']}
ROLES = {'musico': 'Músico', 'organista': 'Organista', 'encarregado': 'Encarregado'}
FUNCTIONS = {'darpe_ministerio': 'Ministério', 'darpe_atendente': 'Atendente',
             'darpe_colaborador': 'Colaborador', 'darpe_encarregado': 'Encarregado',
             'darpe_musico': 'Músico', 'darpe_organista': 'Organista'}


def _url():
    return f'{settings.SUPABASE_URL}/rest/v1/{TABLE}'


def _commons():
    return [{'comum': row['comum'], 'cidade': _canonical_city(row['cidade'])}
            for row in common_catalog() if _canonical_city(row.get('cidade'))]


def normalize(data, catalog):
    if not isinstance(data, dict):
        raise ValueError('Informe os dados da ficha.')
    payload = {}
    for key, label, kind, required in FIELDS:
        value = data.get(key, '')
        if not isinstance(value, str) or len(value) > 180:
            raise ValueError(f'{label}: valor inválido ou muito longo.')
        value = value.strip()
        if required and not value:
            raise ValueError(f'Informe {label.lower()}.')
        if kind == 'date' and value:
            try:
                parsed = date.fromisoformat(value)
            except ValueError:
                raise ValueError(f'{label}: informe uma data válida.')
            if parsed > timezone.localdate() or parsed.year < 1900:
                raise ValueError(f'{label}: confira a data informada.')
        if key in CHOICES and value not in CHOICES[key]:
            raise ValueError(f'{label}: selecione uma opção válida.')
        payload[key] = value
    if len(payload['nome_completo'].split()) < 2:
        raise ValueError('Informe o nome completo, sem abreviações.')
    if data.get('funcao') not in ROLES:
        raise ValueError('Selecione Músico, Organista ou Encarregado.')
    for key in FUNCTIONS:
        if key in data and not isinstance(data[key], bool):
            raise ValueError('Selecione funções válidas para os atendimentos.')
        payload[key] = data.get(key, False) or key == 'darpe_' + data['funcao']
    if payload['darpe_musico'] and payload['darpe_organista']:
        raise ValueError('Selecione Músico ou Organista, nunca as duas funções.')
    common = next((row for row in catalog if row['comum'] == data.get('comum_congregacao')
                   and row['cidade'] == data.get('cidade')), None)
    if not common:
        raise ValueError('Selecione uma comum da Regional Itapevi na lista.')
    if data.get('consentimento') is not True or data.get('voluntariado') is not True:
        raise ValueError('Confirme a autorização de dados e a declaração de voluntariado.')
    payload = _normalize_payload(payload, 'cadastros')
    if payload['uf'] not in {'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA',
                             'MT', 'MS', 'MG', 'PA', 'PB', 'PR', 'PE', 'PI', 'RJ', 'RN',
                             'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO'}:
        raise ValueError('Estado (UF): selecione uma sigla brasileira válida.')
    cpf = payload['cpf']
    if len(set(cpf)) == 1 or any(
        int(cpf[n]) != (sum(int(cpf[i]) * (n + 1 - i) for i in range(n)) * 10 % 11) % 10
        for n in (9, 10)
    ):
        raise ValueError('CPF: confira os dígitos informados.')
    for key, sizes in [('ddd', {2}), ('telefone', {8, 9}), ('whatsapp_secretario', {10, 11})]:
        digits = re.sub(r'\D', '', payload[key])
        if len(digits) not in sizes:
            raise ValueError(f'{dict((f[0], f[1]) for f in FIELDS)[key]}: confira o número e o DDD.')
        payload[key] = digits
    if payload['data_batismo'] < payload['data_nascimento']:
        raise ValueError('A data de batismo não pode ser anterior ao nascimento.')
    return {**payload, 'funcao': data['funcao'], 'comum_congregacao': common['comum'],
            'cidade': common['cidade'], 'consentimento': CONSENT, 'voluntariado': DECLARATION}


@never_cache
@require_GET
def page(request):
    from .darpe_registration import app_url
    url = app_url()
    if url:
        return redirect(url)
    return HttpResponse('O aplicativo de fichas do DARPE está indisponível. Procure a secretaria.', status=503)


@never_cache
@require_GET
def catalog(request):
    try:
        return JsonResponse({'items': _commons()})
    except (requests.RequestException, ValueError):
        return JsonResponse({'error': 'Não foi possível carregar as comuns. Tente novamente.'}, status=503)


@never_cache
@require_http_methods(['POST'])
def sam_lookup(request):
    """Consulta exata de nome e comum; nunca expõe CPF, endereço ou telefone do SAM."""
    if len(request.body) > 2000:
        return JsonResponse({'error': 'Consulta muito extensa.'}, status=413)
    try:
        from .access_control import _norm
        from .darpe_sam import read_sam_sources
        from .music_events_identity import CommonResolver
        data = json.loads(request.body)
        name = data.get('nome_completo', '')
        if not isinstance(name, str) or len(name) > 180 or len(name.split()) < 2:
            raise ValueError('Informe o nome completo antes de consultar o SAM.')
        commons = _commons()
        selected = next((row for row in commons if row['comum'] == data.get('comum_congregacao')
                         and row['cidade'] == data.get('cidade')), None)
        if not selected:
            raise ValueError('Selecione uma comum da Regional Itapevi.')
        resolver = CommonResolver(commons)
        matches = set()
        for source in read_sam_sources():
            if source.get('missing_since') or _norm(source.get('source_name')) != _norm(name):
                continue
            location = resolver.resolve(source.get('source_common'), (source.get('source_payload') or {}).get('city'))
            if location and location['comum'] == selected['comum']:
                matches.add((source.get('source_level') or '', source.get('source_instrument') or ''))
        if len(matches) != 1:
            return JsonResponse({'found': False, 'message': 'Não há correspondência única por nome completo e comum. Confira os dados com a secretaria e preencha os campos.'})
        level, instrument = matches.pop()
        return JsonResponse({'found': True, 'nivel_sam': level, 'instrumento_oficializado': instrument})
    except (ValueError, AttributeError):
        return JsonResponse({'error': 'Informe o nome completo e selecione uma comum válida.'}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'SAM indisponível. Você pode preencher os dados e solicitar conferência à secretaria.'}, status=503)


@never_cache
@require_http_methods(['POST'])
def submit(request):
    if len(request.body) > 20000:
        return JsonResponse({'error': 'Ficha muito extensa.'}, status=413)
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError('Ficha inválida.')
        submission_id = signing.loads(data.get('token', ''), salt='darpe-inscricao', max_age=86400)
        # No trust in browser flags, administrative fields, status or SAM assertions.
        payload = normalize(data, _commons())
        fingerprint = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        owned = request.session.get('darpe_inscricoes', {})
        if submission_id in owned:
            if owned[submission_id] != fingerprint:
                return JsonResponse({'error': 'Esta ficha já foi enviada. Abra uma nova inscrição para alterar os dados.'}, status=409)
            return JsonResponse({'id': submission_id, 'pdf': reverse('ColorAdminApp:darpeInscricaoPdf', args=[submission_id])})
        # Per-session limit supplements the infrastructure rate limit without logging personal data.
        # Cookie-backed session keys change when the payload changes. Keep a stable
        # random identifier inside the session rather than keying by the cookie.
        rate_id = request.session.get('darpe_inscricoes_rate_id')
        if not rate_id:
            rate_id = str(uuid4())
            request.session['darpe_inscricoes_rate_id'] = rate_id
        rate_key = 'darpe-inscricao-rate:' + sha256(rate_id.encode()).hexdigest()
        if cache.get(rate_key, 0) >= 10:
            return JsonResponse({'error': 'Limite de envios atingido. Tente novamente em uma hora.'}, status=429)
        response = requests.post(_url(), headers={**service_headers(), 'Prefer': 'return=representation'},
                                 json={'id': submission_id, 'dados': payload, 'cidade': payload['cidade'],
                                       'comum': payload['comum_congregacao'], 'cpf': payload['cpf'],
                                       'nome_completo': payload['nome_completo'], 'status': 'PENDENTE'}, timeout=20)
        if response.status_code == 409:
            # A timeout may follow a committed insert. Recover only this unguessable submission id.
            retry = requests.get(_url(), headers=service_headers(),
                                 params={'id': f'eq.{submission_id}', 'select': 'dados', 'limit': 1}, timeout=15)
            retry.raise_for_status()
            rows = retry.json()
            if not rows or rows[0]['dados'] != payload:
                return JsonResponse({'error': 'Já existe uma inscrição para estes dados. Procure a secretaria do DARPE.'}, status=409)
        else:
            response.raise_for_status()
        owned[submission_id] = fingerprint
        request.session['darpe_inscricoes'] = dict(list(owned.items())[-10:])
        cache.set(rate_key, cache.get(rate_key, 0) + 1, 3600)
        return JsonResponse({'id': submission_id, 'pdf': reverse('ColorAdminApp:darpeInscricaoPdf', args=[submission_id])}, status=201)
    except (ValueError, TypeError, signing.BadSignature) as error:
        # Validation messages contain labels, never reflected submitted values.
        message = str(error) if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError) else 'Ficha inválida ou expirada. Recarregue a página.'
        return JsonResponse({'error': message}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível enviar a ficha. Tente novamente; seus dados permanecem no formulário.'}, status=503)


def _read(record_id):
    response = requests.get(_url(), headers=service_headers(),
                            params={'id': f'eq.{record_id}', 'select': '*', 'limit': 1}, timeout=15)
    response.raise_for_status()
    rows = response.json()
    return rows[0] if rows else None


@never_cache
@require_GET
def document(request, record_id, public=False):
    key = str(record_id)
    if public:
        if key not in request.session.get('darpe_inscricoes', {}):
            return JsonResponse({'error': 'Ficha não encontrada nesta sessão.'}, status=404)
    elif not can_access_module(request, MODULE_DARPE):
        return _denied()
    try:
        row = _read(key)
        if not row:
            return JsonResponse({'error': 'Ficha não encontrada.'}, status=404)
        if not public and not can_access(user_scope(request), row):
            return _denied()
        if row.get('pdf_path'):
            if row.get('pdf_status') != 'READY' or not row['pdf_path'].startswith(str(row.get('owner_session')) + '/'):
                return JsonResponse({'error': 'O PDF emitido ainda não está disponível.'}, status=409)
            from urllib.parse import quote
            stored = requests.get(settings.SUPABASE_URL + '/storage/v1/object/authenticated/fichas-darpe/' + quote(row['pdf_path'], safe='/'),
                                  headers=service_headers(), timeout=60)
            stored.raise_for_status()
            content = stored.content
            if sha256(content).hexdigest() != row.get('pdf_sha256'):
                return JsonResponse({'error': 'Não foi possível validar a integridade da ficha emitida.'}, status=503)
        # Reimprimir o snapshot no modelo aprovado, inclusive fichas antigas.
        # O arquivo armazenado continua preservado e sua integridade é conferida acima.
        from .darpe_inscricoes_pdf import build_pdf
        content = build_pdf(row)
        response = HttpResponse(content, content_type='application/pdf')
        stamp = timezone.localtime().strftime('%d_%m_%Y_%H_%M')
        response['Content-Disposition'] = f'attachment; filename="Ficha_DARPE_{stamp}.pdf"'
        response['X-Content-Type-Options'] = 'nosniff'
        return response
    except ValueError as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível obter a ficha. Tente novamente.'}, status=503)


@never_cache
@require_GET
def management(request):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    return render(request, 'pages/darpe_inscricoes.html')


@never_cache
@require_http_methods(['GET', 'POST'])
def manage_api(request, record_id=None):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    if request.method == 'POST':
        return JsonResponse({'error': 'Anexe a ficha digitalizada e use a conferência de assinaturas para concluir o cadastro.'}, status=400)
    try:
        scope = user_scope(request)
        if request.method == 'GET' and record_id is None:
            from .darpe import _read_all_rows
            rows = _read_all_rows({'table': TABLE, 'order': 'created_at.desc'})
            return JsonResponse({'items': sorted(filter_rows(scope, rows), key=lambda row: row['created_at'], reverse=True)})
        if request.method != 'POST' or record_id is None:
            return JsonResponse({'error': 'Operação inválida.'}, status=405)
        row = _read(record_id)
        if not row:
            return JsonResponse({'error': 'Ficha não encontrada.'}, status=404)
        if not can_access(scope, row):
            return _denied()
        data = json.loads(request.body)
        status = data.get('status')
        if status not in {'RECEBIDA', 'DEVOLVIDA'}:
            raise ValueError('Selecione Recebida ou Devolvida.')
        reason = data.get('observacao', '')
        if not isinstance(reason, str) or len(reason) > 500:
            raise ValueError('Observação inválida; use até 500 caracteres.')
        if status == 'DEVOLVIDA' and not reason.strip():
            raise ValueError('Informe o motivo da devolução.')
        actor = _actor(request)
        response = requests.patch(_url(), headers={**service_headers(), 'Prefer': 'return=representation'},
                                  params={'id': f'eq.{record_id}', 'status': 'eq.PENDENTE'},
                                  json={'status': status, 'observacao': reason.strip(),
                                        'reviewed_at': timezone.now().isoformat(),
                                        'reviewed_by': actor['id'], 'reviewed_by_name': actor['name']}, timeout=20)
        response.raise_for_status()
        if not response.json():
            return JsonResponse({'error': 'Esta ficha já foi conferida. Atualize a lista.'}, status=409)
        return JsonResponse({'status': status})
    except (ValueError, AttributeError):
        return JsonResponse({'error': 'Confira a situação e informe o motivo para devolução (até 500 caracteres).'}, status=400)
    except requests.RequestException:
        return JsonResponse({'error': 'Não foi possível consultar ou conferir as inscrições.'}, status=503)
