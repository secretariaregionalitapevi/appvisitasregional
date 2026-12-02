from django.shortcuts import redirect
from django.http import JsonResponse
from datetime import datetime
import requests
from django.conf import settings
import logging

from .utils.supabase_http import supabase_get

logger = logging.getLogger(__name__)

class SupabaseAuthMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # List of paths that don't require authentication
        # Using hardcoded paths to avoid NoReverseMatch errors during template rendering/middleware execution
        exempt_paths = [
            '/integracoes/agenda-regional/api/',  # Token de serviço validado na própria API.
            '/user/login-v1',
            '/user/cadastro',
            '/api/auth/',
            '/darpe/mobile/api/',  # Bearer validado pela própria API; cookies não autenticam.
            '/darpe/inscricao/',  # Ficha pública; CSRF e acesso ao PDF pela sessão de envio.
            '/visitas/navegar/',
            '/justificativas/',  # Formulário e API públicos; CSRF preservado.
            '/justificativas-musicais/',  # Compatibilidade dos links antigos.
            '/static/',
        ]
        
        # Check if current path is exempt
        path = request.path
        is_exempt = any(path.startswith(p) for p in exempt_paths)
        
        # If not exempt and no session, redirect to login
        if not is_exempt and not request.session.get('authenticated'):
            return redirect('/user/login-v1')

        # A sessão Django é independente do Supabase Auth. Confirma o perfil em
        # toda requisição protegida para revogar imediatamente contas excluídas,
        # rejeitadas ou que perderam aprovação em outra máquina.
        if not is_exempt and request.session.get('authenticated'):
            user_id = request.session.get('user_id')
            revoke_reason = None
            if not user_id:
                revoke_reason = 'invalid_session'
            else:
                try:
                    profile_response = supabase_get(
                        f"{settings.SUPABASE_URL}/rest/v1/profiles",
                        headers={
                            'apikey': settings.SUPABASE_SERVICE_ROLE_KEY,
                            'Authorization': f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
                        },
                        params={'user_id': f'eq.{user_id}', 'select': 'user_id,status,role_id,role,sector,comum,municipio,cidade,full_name,telefone,celular,whatsapp,cep,logradouro_numero,bairro,complemento', 'limit': '1'},
                        timeout=(3.05, 5),
                    )
                    profile_response.raise_for_status()
                    profiles = profile_response.json()
                    if not isinstance(profiles, list):
                        raise ValueError("Invalid Supabase profile response")
                    if not profiles:
                        revoke_reason = 'account_removed'
                    elif not isinstance(profiles[0], dict):
                        raise ValueError("Invalid Supabase profile record")
                    elif profiles[0].get('status') != 'approved':
                        revoke_reason = 'access_revoked'
                    else:
                        # Mudancas de nivel, pasta, municipio ou comum passam a
                        # valer na sessao ativa sem exigir novo login.
                        current_profile = request.session.get('user_profile') or {}
                        merged = {**current_profile, **profiles[0]}
                        if str(merged.get('avatar_url') or '').startswith('data:image/'):
                            merged['avatar_url'] = '/extra/profile/avatar'
                        # O nível vigente vem de profiles.role_id; metadados antigos
                        # do login não podem manter outro escopo na sessão ativa.
                        merged.pop('access_level', None)
                        merged.pop('nivel_acesso', None)
                        if not merged.get('role'):
                            merged['role'] = merged.get('role_name') or merged.get('cargo') or 'Membro'
                        if not merged.get('cargo'):
                            merged['cargo'] = merged.get('role') or 'Membro'
                        if not merged.get('role_name'):
                            merged['role_name'] = merged.get('role') or 'Membro'
                        request.session['user_profile'] = merged
                except (requests.RequestException, ValueError) as exc:
                    logger.warning(
                        "Could not verify access approval for authenticated request: %s",
                        type(exc).__name__,
                    )
                    message = 'Não foi possível confirmar a autorização da sua conta. Tente novamente.'
                    if '/api/' in path:
                        return JsonResponse({'error': message, 'code': 'approval_check_unavailable'}, status=503)
                    from django.shortcuts import render
                    return render(request, 'pages/403.html', {'message': message}, status=503)

            if revoke_reason:
                request.session.flush()
                if '/api/' in path or path.startswith('/darpe/biblioteca/'):
                    return JsonResponse({
                        'error': 'Sua sessão foi encerrada porque este acesso não está mais ativo.',
                        'code': revoke_reason,
                    }, status=401)
                return redirect(f'/user/login-v1?reason={revoke_reason}')

            from .module_access import (
                MODULE_DARPE, MODULE_GEM, MODULE_MUSICA, MODULE_MUSICALIZACAO,
                MODULE_VISITAS, allowed_modules, can_access_module, primary_module,
            )
            if allowed_modules(request) == {MODULE_MUSICA} and not path.startswith('/logout'):
                message = 'Este acesso foi liberado somente para a administra\u00e7\u00e3o municipal no aplicativo Cartas.'
                if request.method == 'GET' and '/api/' not in path and getattr(settings, 'CARTAS_APP_URL', ''):
                    return redirect(settings.CARTAS_APP_URL.rstrip('/') + '/admin')
                if '/api/' in path:
                    return JsonResponse({'error': message, 'code': 'cartas_app_only'}, status=403)
                from django.shortcuts import render
                return render(request, 'pages/403.html', {'message': message}, status=403)
            dashboard_paths = {'/', '/dashboard/v1', '/dashboard/v2', '/dashboard/v3'}
            if path in dashboard_paths and not can_access_module(request, MODULE_VISITAS):
                landing_paths = {
                    MODULE_MUSICALIZACAO: '/musicalizacao/',
                    MODULE_GEM: '/gem/',
                    MODULE_DARPE: '/darpe/',
                }
                landing = landing_paths.get(primary_module(request.session.get('user_profile') or {}))
                if primary_module(request.session.get('user_profile') or {}) == MODULE_MUSICA:
                    cartas_url = getattr(settings, 'CARTAS_APP_URL', '').rstrip('/')
                    landing = f'{cartas_url}/admin' if cartas_url else None
                if landing:
                    return redirect(landing)
                from django.shortcuts import render
                return render(
                    request, 'pages/403.html',
                    {'message': 'Seu perfil não possui autorização para esta pasta.'}, status=403,
                )
            requested_module = (
                MODULE_DARPE if path.startswith('/darpe/') else
                MODULE_GEM if path.startswith('/gem/') else
                MODULE_MUSICA if path.startswith('/musica/') else
                MODULE_MUSICALIZACAO if path.startswith('/musicalizacao/') else
                MODULE_VISITAS if path.startswith('/visitas/') else None
            )
            if requested_module and not can_access_module(request, requested_module):
                message = 'Seu perfil não possui autorização para esta pasta.'
                if '/api/' in path or path.startswith('/darpe/biblioteca/'):
                    return JsonResponse({'error': message, 'code': 'module_access_denied'}, status=403)
                from django.shortcuts import render
                return render(request, 'pages/403.html', {'message': message}, status=403)

        response = self.get_response(request)

        # Registra utilização real sem gerar ruído para APIs e arquivos estáticos.
        if request.method == 'GET' and request.session.get('user_id') and not any(
            path.startswith(prefix) for prefix in ('/api/', '/visitas/api/', '/musicalizacao/api/', '/darpe/api/', '/darpe/atendimentos/api/', '/darpe/mobile/api/', '/darpe/biblioteca/', '/administracao/api/', '/justificativas/api/', '/justificativas-musicais/api/', '/static/', '/extra/profile/avatar')
        ):
            try:
                from .views import log_audit
                log_audit(request, 'VIEW_PAGE', 'NAVIGATION', {
                    'path': path, 'view': getattr(getattr(request, 'resolver_match', None), 'url_name', None)
                })
                access_session_id = request.session.get('audit_access_session_id')
                if access_session_id:
                    requests.patch(
                        f"{settings.SUPABASE_URL}/rest/v1/audit_access_sessions",
                        headers={
                            'apikey': settings.SUPABASE_SERVICE_ROLE_KEY,
                            'Authorization': f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
                            'Content-Type': 'application/json',
                        }, params={'id': f'eq.{access_session_id}'},
                        json={'last_activity_at': datetime.now().astimezone().isoformat()}, timeout=5,
                    )
            except Exception as exc:
                logger.warning("Failed to update audited activity: %s", type(exc).__name__)
        return response
