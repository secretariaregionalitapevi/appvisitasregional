import json
import subprocess
import types
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from io import BytesIO
from unittest.mock import patch

from django.test import RequestFactory
from openpyxl import load_workbook
import pymupdf
from ColorAdminApp.modules import music_ministry as api
from ColorAdminApp.modules.music_ministry_reports import build_pdf, build_excel, matrix_events

sources = json.loads(Path('tmp/ministry-annual-sources.json').read_text(encoding='utf-8'))
folder = Path('tmp/ministry-annual-validation')
folder.mkdir(exist_ok=True)
now = datetime.now(ZoneInfo('America/Sao_Paulo'))
with patch.object(api, '_sources', return_value=sources):
    for city in ['ITAPEVI', 'COTIA', 'JANDIRA', 'CAUCAIA DO ALTO', 'VARGEM GRANDE PAULISTA', 'SANTANA DE PARNAÍBA', 'PIRAPORA DO BOM JESUS']:
        request = RequestFactory().get('/musica/ministerio/', {'ano': '2026', 'municipio': city, 'cargo': 'ENCARREGADO_LOCAL', 'visao': 'anual'})
        request.session = {'user_profile': {'role_id': 1}}
        data = api.dashboard_data(request)
        dates = [event['date'] for event in matrix_events(data)]
        assert '2026-10-06' in dates and '2026-11-28' in dates, (city, dates)
        assert len(dates) == len(set(dates)), (city, dates)
        if city == 'ITAPEVI':
            assert dates == ['2026-01-18', '2026-05-17', '2026-09-20', '2026-10-06', '2026-11-28'], dates
            Path('tmp/ministry-integrated-itapevi.json').write_text(json.dumps(data, ensure_ascii=False, default=str), encoding='utf-8')
            pdf_bytes = build_pdf(data, 'Validação do acompanhamento', now)
            pdf = pymupdf.open(stream=pdf_bytes, filetype='pdf')
            all_text = '\n'.join(page.get_text() for page in pdf)
            for day in ['18/01/2026', '17/05/2026', '20/09/2026', '06/10/2026', '28/11/2026']:
                assert day in all_text, day
            assert 'Secretaria Regional da Música' in all_text
            assert 'Impresso por:' in all_text
            Path('output/pdf/acompanhamento_integrado_itapevi_2026.pdf').write_bytes(pdf_bytes)
            for index, page in enumerate(pdf):
                page.get_pixmap(matrix=pymupdf.Matrix(1.25, 1.25)).save(str(folder / f'itapevi_{index+1}.png'))
            excel_bytes = build_excel(data, 'Validação do acompanhamento', now)
            book = load_workbook(BytesIO(excel_bytes))
            sheet = book.active
            assert sheet.max_row == len(data['rows']) + 7
            assert sheet.max_column == 11
            assert [sheet.cell(7, col).value for col in [9, 10, 11]] == ['Pres.', 'Conf.', '% presença']
            assert sheet.freeze_panes == 'D8'
            assert sheet.page_setup.fitToWidth == 1
            assert sheet['A7'].fill.fgColor.rgb == '001E4B7A'
            Path('tmp/ministry-annual-validation/acompanhamento_integrado_itapevi_2026.xlsx').write_bytes(excel_bytes)
        print(json.dumps({'municipio': city, 'pessoas': len(data['rows']), 'datas': dates}, ensure_ascii=True), flush=True)

# Confirma se as duas falhas de homônimos já existem no HEAD anterior à edição.
from ColorAdminApp.tests.tests_music_ministry import fixture
baseline = types.ModuleType('ColorAdminApp.modules.baseline_music_ministry_domain')
baseline.__package__ = 'ColorAdminApp.modules'
original = subprocess.check_output(['git', 'show', 'HEAD:ColorAdminApp/modules/music_ministry_domain.py']).decode('utf-8')
exec(compile(original, '<HEAD:music_ministry_domain.py>', 'exec'), baseline.__dict__)
catalog, registry, members = fixture()
people = baseline.roster([*registry, dict(registry[0], id='other')], members, catalog)
matches = baseline.match_person({'nome': 'José Silva', 'comum': catalog[0]['comum']}, people)
print('BASELINE_HOMONYMS', len(matches), flush=True)
