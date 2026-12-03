"""Corrige somente o lote confirmado de 28/11/2026 usando o resultado do arquivo."""
import argparse
import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from django.conf import settings
from django.test import RequestFactory
from django.core.files.uploadedfile import SimpleUploadedFile
from ColorAdminApp.modules import music_exams as exams
from ColorAdminApp.modules.exam_import import read_document
from ColorAdminApp.modules.exam_identity import resolve_student, name_key, common_code
from ColorAdminApp.modules.exam_import_batch import sync_shared, update_stages
from ColorAdminApp.modules.music_events import _read
from ColorAdminApp.modules.access_control import service_headers

parser = argparse.ArgumentParser()
parser.add_argument('--apply', action='store_true')
args = parser.parse_args()
path = Path(r'C:\Users\Usuário\Downloads\PLANILHA_MUSICOS_IA_ITAPEVI (1).xlsx')
source = read_document(SimpleUploadedFile(path.name, path.read_bytes()))
assert len(source) == 5 and all(row['resultado'] == 'APROVADO' for row in source)
request = RequestFactory().get('/')
request.session = {'user_profile': {'role_id': 1, 'full_name': 'Correção solicitada pelo responsável'}}
students = exams.visible_students(request, {'BR-22-2441'})
records = _read(exams.TABLE, data_exame='eq.2026-11-28', comum='ilike.BR-22-2441*')
plan = []
for row in source:
    student = resolve_student(row, students)
    assert student, row['nome']
    matches = [record for record in records if str(record.get('aluno_id')) == str(student['id'])
               and record['tipo_exame'] == row['tipo_exame']]
    assert len(matches) == 1, (row['nome'], len(matches))
    old = matches[0]
    assert old['resultado'] in {'AGENDADO', 'APROVADO'}, (row['nome'], old['resultado'])
    assert common_code(old['comum']) == 'BR-22-2441'
    plan.append({'before': old, 'student': student,
                 'update': {'resultado': 'APROVADO', 'observacoes': exams.extra_exam_notes(old.get('observacoes'))}})
print(json.dumps({'aplicar': args.apply, 'registros': [{'nome': p['before']['nome_aluno'],
    'resultado': p['before']['resultado'], 'destino': 'APROVADO'} for p in plan]}, ensure_ascii=True), flush=True)
if not args.apply:
    raise SystemExit(0)
folder = Path('tmp/exam-approval-repair')
folder.mkdir(exist_ok=True)
stamp = datetime.now(ZoneInfo('America/Sao_Paulo')).strftime('%d_%m_%Y_%H_%M_%S')
(folder / f'antes_{stamp}.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
saved = []
for item in plan:
    old = item['before']
    response = requests.patch(exams.rest_url(), headers=service_headers('return=representation'),
        params={'id': 'eq.' + old['id'], 'resultado': 'eq.' + old['resultado']}, json=item['update'], timeout=25)
    response.raise_for_status()
    result = response.json()
    assert len(result) == 1
    assert all(result[0].get(field) == old.get(field) for field in
               ['id', 'aluno_id', 'data_exame', 'tipo_exame', 'chave_idempotencia', 'prova_url', 'prova_nome'])
    saved.append(result[0])
sync_shared(saved)
update_stages([(item['student'], record) for item, record in zip(plan, saved)])
after = _read(exams.TABLE, id='in.(' + ','.join(record['id'] for record in saved) + ')')
assert len(after) == 5 and all(row['resultado'] == 'APROVADO' for row in after)
assert all(exams.restore_agenda(dict(row))['exame_extra'] for row in after)
(folder / f'depois_{stamp}.json').write_text(json.dumps(after, ensure_ascii=False, indent=2), encoding='utf-8')
print('Cinco aprovados confirmados; mesmos IDs; totais e níveis sincronizados; exame extra preservado.', flush=True)
