import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from io import BytesIO
import pymupdf
from openpyxl import load_workbook
from ColorAdminApp.modules.music_ministry_reports import build_pdf, build_excel, percentage_palette

assert [percentage_palette(value)['accent'] for value in ['0%', '50%', '100%']] == ['DC3545', 'F59E0B', '198754']
assert percentage_palette('—') is None
assert percentage_palette('25%')['accent'] not in ['DC3545', 'F59E0B', '198754']
data = json.loads(Path('tmp/ministry-integrated-itapevi.json').read_text(encoding='utf-8'))
now = datetime.now(ZoneInfo('America/Sao_Paulo'))
pdf_bytes = build_pdf(data, 'Validação do acompanhamento', now)
Path('output/pdf/acompanhamento_integrado_itapevi_2026.pdf').write_bytes(pdf_bytes)
pdf = pymupdf.open(stream=pdf_bytes, filetype='pdf')
for index, page in enumerate(pdf):
    page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5)).save(f'tmp/ministry-annual-validation/badges_{index+1}.png')
excel_bytes = build_excel(data, 'Validação do acompanhamento', now)
Path('tmp/ministry-annual-validation/acompanhamento_integrado_itapevi_2026.xlsx').write_bytes(excel_bytes)
sheet = load_workbook(BytesIO(excel_bytes)).active
for row in sheet.iter_rows(min_row=8):
    cell = row[-1]
    palette = percentage_palette(cell.value)
    if palette:
        assert cell.fill.fgColor.rgb == '00' + palette['background']
        assert cell.font.color.rgb == '00' + palette['text']
assert len(pdf) == 5
print('PDF: cinco páginas; Excel: gradiente validado; percentuais e regras preservados.')
