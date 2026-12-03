import json
from pathlib import Path
from urllib.parse import unquote
from io import BytesIO
from django.test import RequestFactory
from pypdf import PdfReader
from openpyxl import load_workbook
from ColorAdminApp.modules.music_ministry_reports import export_response

data = json.loads(Path('tmp/ministry-integrated-itapevi.json').read_text(encoding='utf-8'))
request = RequestFactory().get('/')
request.session = {'user_profile': {'full_name': 'Validação do acompanhamento'}}
for format, extension in [('pdf', 'pdf'), ('excel', 'xlsx')]:
    response = export_response(data, request, format)
    expected = f'[RELATÓRIO] INTEGRADO_ITAPEVI_ANUAL_26.{extension}'
    assert unquote(response['Content-Disposition'].split("filename*=UTF-8''")[1]) == expected
    if format == 'pdf':
        assert len(PdfReader(BytesIO(response.content)).pages) == 5
    else:
        assert load_workbook(BytesIO(response.content)).active.max_column == 11
    print(expected)
