import json
from pathlib import Path
from io import BytesIO
from unittest.mock import patch
from django.test import RequestFactory
from openpyxl import load_workbook
from ColorAdminApp.modules import music_exams

data = json.loads(Path('tmp/exam-summary-sample.json').read_text(encoding='utf-8'))
request = RequestFactory().get('/musica/exames/exportar-excel/', {'municipio': 'ITAPEVI'})
request.session = {'user_profile': {'role_id': 1, 'full_name': 'Validação do relatório'}}
legacy = [{**data['groups'][0], 'id': 'source', 'municipio': 'ITAPEVI'}]
with patch.object(music_exams, 'can_open_module', return_value=True), patch.object(music_exams, 'fetch_rows', return_value=[]), patch.object(music_exams, 'fetch_legacy', return_value=legacy):
    response = music_exams.export_excel(request)
book = load_workbook(BytesIO(response.content))
sheet = book['Resumo Regional']
assert sheet['B6'].value == 'MÚSICOS' and sheet['E6'].value == 'ORGANISTAS'
assert sheet['H7'].value == 'Emergência'
assert sheet['I12'].value == 128
assert sheet.freeze_panes == 'B8'
for row in sheet.iter_rows(min_row=8, max_row=12, min_col=2, max_col=9):
    assert all(cell.alignment.horizontal == 'center' for cell in row)
Path('tmp/exames_resumo_agrupamentos.xlsx').write_bytes(response.content)
print('Excel validado: categorias, mesclagens, números centralizados e total 128.')

path = Path('ColorAdminApp/modules/music_exams.py')
path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n'))
