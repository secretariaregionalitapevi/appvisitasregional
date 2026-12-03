import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from io import BytesIO

import pymupdf
from openpyxl import load_workbook
from django.test import RequestFactory
from ColorAdminApp.modules.music_ministry import dashboard_data
from ColorAdminApp.modules.music_ministry_reports import build_pdf, build_excel, matrix_events, matrix_table

request = RequestFactory().get('/musica/ministerio/', {'ano': '2026', 'municipio': 'ITAPEVI',
    'cargo': 'ENCARREGADO_LOCAL', 'visao': 'anual', 'atualizar': '1'})
request.session = {'user_profile': {'role_id': 1}}
data = dashboard_data(request)
headers, rows = matrix_table(data, matrix_events(data))
lookup = {row[1]: row for row in rows}
jef = lookup['JEFERSON DA SILVA FERREIRA']
hen = lookup['HENRIQUE DA SILVA LUCAS DÓRIA']
israel = lookup['ISRAEL TAVARES']
assert jef[3:8] == ['Não se aplica', 'Não se aplica', 'Presente', 'Presente', 'Presente'], jef
assert jef[-3:] == [3, 3, '100%'], jef
assert hen[3:8] == ['Presente', 'Presente', 'Não se aplica', 'Não se aplica', 'Não se aplica'], hen
assert hen[-3:] == [2, 2, '100%'], hen
assert israel[3:8] == ['Não participou', 'Presente', 'Presente', 'Não participou', 'Presente'], israel
assert israel[-3:] == [3, 5, '60%'], israel
Path('tmp/ministry-integrated-itapevi.json').write_text(json.dumps(data, ensure_ascii=False, default=str), encoding='utf-8')
now = datetime.now(ZoneInfo('America/Sao_Paulo'))
pdf_bytes = build_pdf(data, 'Validação do acompanhamento', now)
pdf_path = Path('output/pdf/acompanhamento_integrado_itapevi_2026.pdf')
pdf_path.write_bytes(pdf_bytes)
pdf = pymupdf.open(stream=pdf_bytes, filetype='pdf')
for index, page in enumerate(pdf):
    page.get_pixmap(matrix=pymupdf.Matrix(1.25, 1.25)).save(f'tmp/ministry-annual-validation/corrigido_{index+1}.png')
text = '\n'.join(page.get_text() for page in pdf)
assert 'Secretaria Regional da Música' in text and 'Impresso por:' in text
excel_bytes = build_excel(data, 'Validação do acompanhamento', now)
book = load_workbook(BytesIO(excel_bytes))
sheet = book.active
for expected in [jef, hen, israel]:
    saved = next(row for row in sheet.iter_rows(min_row=8, values_only=True) if row[1] == expected[1])
    assert list(saved) == expected
Path('tmp/ministry-annual-validation/acompanhamento_integrado_itapevi_2026.xlsx').write_bytes(excel_bytes)
print(json.dumps({'confirmados': [jef, hen, israel], 'paginas': len(pdf)}, ensure_ascii=True), flush=True)
