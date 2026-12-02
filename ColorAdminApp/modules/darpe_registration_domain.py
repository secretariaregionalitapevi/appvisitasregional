"""Etapas e contagens das fichas; somente documento conferido conclui a inscrição."""
from datetime import datetime
from zoneinfo import ZoneInfo
import re

from .access_control import _norm
from .music_exams import GROUPS, regional_group

STATES = {'PENDENTE_DOCUMENTO': 'Aguardando ficha assinada',
          'DOCUMENTO_RECEBIDO': 'Documento recebido · conferir assinaturas',
          'CONCLUIDO': 'Cadastro concluído', 'DEVOLVIDA': 'Devolvida para correção'}
ROLES = {'musico': 'Músico', 'organista': 'Organista', 'encarregado': 'Encarregado'}


def musical_roles(data):
    roles = [key for key in ROLES if data.get('darpe_' + key)]
    if not roles and data.get('funcao') in ROLES:
        roles = [data['funcao']]
    if not any(key in roles for key in ('musico', 'organista')) and data.get('darpe_musico_organista'):
        instrument = _norm(data.get('instrumento_oficializado') or data.get('instrumento_sam'))
        ministry = _norm(data.get('cargo_sam'))
        if 'ORGANISTA' in ministry or re.search(r'\bORGAO\b', instrument):
            roles.append('organista')
        elif 'MUSICO' in ministry or (instrument and instrument not in {'-', 'A DEFINIR', 'NAO INFORMADO', 'NAO POSSUI', 'SEM INSTRUMENTO'}):
            roles.append('musico')
    return roles


def legacy_sam_roles(registrations, sources):
    """Usa somente nome completo e comum exatos; ambiguidades nunca viram um palpite."""
    def key(name, common):
        match = re.match(r'BR-\d+-\d+', str(common or '').upper())
        return _norm(name), match.group() if match else _norm(common)
    index = {}
    for source in sources:
        if _norm(source.get('status')) in {'FALECIDO', 'EXCLUIDO'}:
            continue
        index.setdefault(key(source.get('nome_aluno'), source.get('comum_congregacao')), []).append(source)
    result = []
    for original in registrations:
        row = dict(original)
        if row.get('darpe_musico_organista') and not any(role in musical_roles(row) for role in ('musico', 'organista')):
            matches = index.get(key(row.get('nome_completo'), row.get('comum_congregacao')), [])
            roles = {role for match in matches for role in musical_roles({'darpe_musico_organista': True,
                     'instrumento_sam': match.get('instrumento'), 'cargo_sam': match.get('cargo_ministerio')})
                     if role in {'musico', 'organista'}}
            if len(roles) == 1:
                row['darpe_' + next(iter(roles))] = True
        result.append(row)
    return result


def identity(row):
    common = str(row.get('comum') or row.get('comum_congregacao') or '')
    match = re.match(r'BR-\d+-\d+', common.upper())
    return (_norm(row.get('cidade')), match.group() if match else _norm(common))


def process_state(row):
    state = row.get('inscricao_status') or 'PENDENTE_DOCUMENTO'
    # Never count old receipt flags, an uploaded file alone or an incomplete link as completion.
    if state == 'CONCLUIDO' and not (row.get('documento_id') and row.get('concluido_at')):
        return 'PENDENTE_DOCUMENTO'
    return state if state in STATES else 'PENDENTE_DOCUMENTO'


def combine(submissions, registrations):
    linked = {str(row['cadastro_id']) for row in submissions if row.get('cadastro_id') and not row.get('deleted_at')}
    # A mesma pessoa aparece uma vez, independentemente da versão da ficha.
    paired = {}
    for submission in submissions:
        if submission.get('deleted_at'):
            continue
        candidates = [row for row in registrations if not row.get('deleted_at') and identity(row) == identity(submission) and
                      ((submission.get('cpf') and re.sub(r'\D', '', str(row.get('cpf') or '')) == re.sub(r'\D', '', str(submission['cpf']))) or
                       (not row.get('cpf') and _norm(row.get('nome_completo')) == _norm(submission.get('nome_completo'))))]
        if len(candidates) == 1:
            paired[str(submission['id'])] = candidates[0]
            linked.add(str(candidates[0]['id']))
    result = []
    for kind, rows in [('inscricao', submissions), ('cadastro', registrations)]:
        for row in rows:
            if row.get('deleted_at'):
                continue
            if kind == 'cadastro' and str(row['id']) in linked:
                continue
            existing = paired.get(str(row['id']), {}) if kind == 'inscricao' else {}
            data = {**existing, **(existing.get('dados_administrativos') or {}),
                    **(row.get('dados') or row), **(row.get('dados_administrativos') or {})}
            roles = musical_roles(data)
            cargos = roles + [key for key in ('ministerio', 'atendente', 'colaborador', 'grupo_canto')
                              if data.get('darpe_' + key)]
            if data.get('darpe_musico_organista') and not any(key in roles for key in ('musico', 'organista')):
                cargos.append('nao_informado')
            result.append({**row, 'origem': kind, 'nome': row.get('nome_completo') or '',
                           'comum': row.get('comum') or row.get('comum_congregacao') or '',
                           'municipio': row.get('cidade') or '', 'funcoes': roles, 'cargos': cargos,
                           'sexo': data.get('sexo') or '',
                           'encarregado_tipo': row.get('encarregado_tipo') or data.get('encarregado_tipo') or '',
                           'ministerio_descricao': row.get('ministerio_descricao') or data.get('ministerio_descricao') or '',
                           'cadastro_id': row.get('cadastro_id') or existing.get('id'),
                           'processo': process_state(row),
                           'ficha_emitida': kind == 'inscricao',
                           'pdf_disponivel': kind == 'inscricao' and (not row.get('owner_session') or row.get('pdf_status') == 'READY')})
    return result


def matches(row, params):
    for key, field in [('municipio', 'municipio'), ('comum', 'comum'), ('situacao', 'processo'), ('origem', 'origem')]:
        if params.get(key) and _norm(row.get(field)) != _norm(params[key]):
            return False
    if params.get('grupo') and regional_group(row['municipio']) != params['grupo']:
        return False
    if params.get('funcao') and params['funcao'] not in row['funcoes']:
        return False
    if params.get('busca') and _norm(params['busca']) not in _norm(row['nome'] + ' ' + row['comum']):
        return False
    stamp = row.get('created_at') or ''
    try:
        day = datetime.fromisoformat(stamp.replace('Z', '+00:00')).astimezone(ZoneInfo('America/Sao_Paulo')).date().isoformat()
    except (ValueError, TypeError):
        day = ''
    return not any([params.get('ano') and day[:4] != params['ano'],
                    params.get('mes') and day[5:7] != params['mes'].zfill(2),
                    params.get('inicio') and day < params['inicio'],
                    params.get('fim') and day > params['fim']])


def summarize(rows):
    groups = {name: {'municipio': name, 'fichas': 0, 'pendentes': 0, 'documentos': 0,
                     'concluidos': 0, 'musico': 0, 'organista': 0, 'encarregado': 0} for name in GROUPS}
    for row in rows:
        group = groups.get(regional_group(row['municipio']))
        if group is None:
            continue
        group['fichas'] += bool(row['ficha_emitida'])
        group['documentos'] += bool(row.get('documento_id'))
        group['pendentes'] += row['processo'] in {'PENDENTE_DOCUMENTO', 'DOCUMENTO_RECEBIDO'}
        if row['processo'] == 'CONCLUIDO':
            group['concluidos'] += 1
            for role in row['funcoes']:
                group[role] += 1
    fields = ['fichas', 'pendentes', 'documentos', 'concluidos', 'musico', 'organista', 'encarregado']
    return list(groups.values()), {**{field: sum(group[field] for group in groups.values()) for field in fields},
                                  'cadastros': len(rows), 'pdfs': sum(row['pdf_disponivel'] for row in rows)}
