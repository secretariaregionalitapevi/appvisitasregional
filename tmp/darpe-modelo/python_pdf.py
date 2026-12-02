"""Preenche somente os espaços do modelo aprovado, preservando o documento de fundo."""
import json
from io import BytesIO
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth

ASSETS = Path(__file__).resolve().parents[1] / 'assets' / 'darpe'


def build_pdf(record, actor=None):
    data = dict(record['dados'])
    for key in ('data_nascimento', 'data_batismo'):
        parts = str(data.get(key) or '').split('-')
        data[key] = '/'.join(reversed(parts)) if len(parts) == 3 else ''
    for key, pattern in [('cpf', (3, 3, 3, 2)), ('cep', (5, 3))]:
        value = ''.join(char for char in str(data.get(key) or '') if char.isdigit())
        if key == 'cpf' and len(value) == 11:
            data[key] = f'{value[:3]}.{value[3:6]}.{value[6:9]}-{value[9:]}'
        elif key == 'cep' and len(value) == 8:
            data[key] = value[:5] + '-' + value[5:]
    parts = str(data.get('declaracao_data') or '').split('-')
    months = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
    if len(parts) == 3:
        data.update(date_year=parts[0], date_month=months[int(parts[1]) - 1], date_day=parts[2])
    reader = PdfReader(ASSETS / 'modelo.pdf')
    fields = json.loads((ASSETS / 'fields.json').read_text(encoding='utf-8'))
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        stream = BytesIO()
        overlay = canvas.Canvas(stream, pagesize=(width, height))
        for field in fields:
            if field.get('page', 0) != index:
                continue
            if field.get('clear'):
                x, top, w, h = field['clear']
                overlay.setFillColorRGB(1, 1, 1)
                overlay.rect(x, height - top - h, w, h, fill=1, stroke=0)
            text = ('X' if data.get(field['key']) else '') if field.get('checkbox') else str(data.get(field['key']) or '')
            text = ' '.join(text.split())
            if not text:
                continue
            size = field.get('size', 9)
            measured = stringWidth(text, 'Helvetica', size)
            if measured > field['width']:
                size = max(5.5, size * field['width'] / measured)
            if stringWidth(text, 'Helvetica', size) > field['width']:
                raise ValueError('O campo excede o espaço do modelo aprovado: ' + field['key'])
            overlay.setFillColorRGB(0, 0, 0)
            overlay.setFont('Helvetica', size)
            overlay.drawString(field['x'], height - field['top'] - size, text)
        overlay.save()
        page.merge_page(PdfReader(BytesIO(stream.getvalue())).pages[0])
        writer.add_page(page)
    writer.add_metadata({'/Title': 'Pedido de inscrição no D.A.R.P.E', '/Subject': 'Modelo aprovado FICHA_INSCRICAO_DARPE'})
    output = BytesIO()
    writer.write(output)
    return output.getvalue()
