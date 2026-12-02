"""Impressão fiel à ficha aprovada, sem preencher a área de consentimento manuscrito."""
import json
import re
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ASSETS = Path(__file__).resolve().parents[1] / 'assets' / 'darpe'
FONTS = {'regular': 'DARPE_Arial', 'bold': 'DARPE_ArialBold', 'black': 'DARPE_ArialBlack'}
for kind, file in [('regular', 'Arial.ttf'), ('bold', 'Arial-Bold.ttf'), ('black', 'Arial-Black.ttf')]:
    if FONTS[kind] not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(FONTS[kind], str(ASSETS / file)))


def _values(original, style):
    data = dict(original)
    for key in ('data_nascimento', 'data_batismo'):
        value = str(data.get(key) or '')
        data[key] = '/'.join(reversed(value.split('-'))) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) else ''
    for key in ('cpf', 'cep'):
        value = re.sub(r'\D', '', str(data.get(key) or ''))
        if key == 'cpf' and len(value) == 11:
            data[key] = f'{value[:3]}.{value[3:6]}.{value[6:9]}-{value[9:]}'
        elif key == 'cep' and len(value) == 8:
            data[key] = value[:5] + '-' + value[5:]
    data['ddd_formatted'] = '(' + str(data.get('ddd') or '') + ')'
    phone = re.sub(r'\D', '', str(data.get('telefone') or ''))
    if len(phone) in (8, 9):
        data['telefone'] = phone[:-4] + '-' + phone[-4:]
    data['estado_civil'] = re.sub(r'O\(A\)$', 'A' if str(data.get('sexo')).upper() == 'FEMININO' else 'O', str(data.get('estado_civil') or '').upper())
    data['uf'] = style['states'].get(str(data.get('uf') or '').upper(), data.get('uf'))
    parts = str(data.get('declaracao_data') or '').split('-')
    months = ['JANEIRO', 'FEVEREIRO', 'MARÇO', 'ABRIL', 'MAIO', 'JUNHO', 'JULHO', 'AGOSTO', 'SETEMBRO', 'OUTUBRO', 'NOVEMBRO', 'DEZEMBRO']
    data.update(date_year='', date_month='', date_day='')
    if len(parts) == 3:
        data.update(date_year=parts[0], date_month=months[int(parts[1]) - 1], date_day=parts[2])
    return data


def build_pdf(record, actor=None):
    fields = json.loads((ASSETS / 'fields.json').read_text(encoding='utf-8'))
    style = json.loads((ASSETS / 'style.json').read_text(encoding='utf-8'))
    data = _values(record['dados'], style)
    reader = PdfReader(ASSETS / 'modelo.pdf')
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        stream = BytesIO()
        overlay = canvas.Canvas(stream, pagesize=(width, height))
        if index == 0:
            x, top, w, h = style['header']['clear']
            overlay.setFillColorRGB(1, 1, 1)
            overlay.rect(x, height - top - h, w, h, fill=1, stroke=0)
            parts = [('Ao ministério, a paz de Deus.', 'black', 11, False), ('  ', 'regular', 11, False),
                     (str(data.get('declaracao_local') or record.get('cidade') or '').upper() + ' ', 'regular', 12, True),
                     (', ', 'regular', 11, False), (' ' + data['date_day'], 'regular', 12, True),
                     ('  de  ', 'regular', 11, False), (data['date_month'], 'regular', 12, True),
                     ('  de  ', 'regular', 12, False), (data['date_year'] + '  ', 'regular', 12, True)]
            x = style['header']['right'] - sum(pdfmetrics.stringWidth(text, FONTS[font], size) for text, font, size, _ in parts)
            overlay.setFillColorRGB(0, 0, 0)
            overlay.setStrokeColorRGB(0, 0, 0)
            overlay.setLineWidth(.5)
            for text, font, size, underline in parts:
                measured = pdfmetrics.stringWidth(text, FONTS[font], size)
                overlay.setFont(FONTS[font], size)
                overlay.drawString(x, height - style['header']['baseline'], text)
                if underline:
                    overlay.line(x, height - style['header']['baseline'] - 1.2, x + measured, height - style['header']['baseline'] - 1.2)
                x += measured
        for field in fields:
            if field.get('page', 0) != index:
                continue
            if field.get('clear'):
                x, top, w, h = field['clear']
                overlay.setFillColorRGB(1, 1, 1)
                overlay.rect(x, height - top - h, w, h, fill=1, stroke=0)
            if field.get('box'):
                x, top, w, h = field['box']
                overlay.setStrokeColorRGB(0, 0, 0)
                overlay.setLineWidth(.45)
                overlay.rect(x, height - top - h, w, h, fill=0, stroke=1)
            text = ('X' if data.get(field['key']) else '') if field.get('checkbox') else str(data.get(field['key']) or '')
            text = ' '.join(text.split())
            if field.get('uppercase'):
                text = text.upper()
            if not text:
                continue
            size, font = field['size'], FONTS[field['font']]
            measured = pdfmetrics.stringWidth(text, font, size)
            overlay.setFillColorRGB(0, 0, 0)
            overlay.setFont(font, size)
            if measured > field['width']:
                overlay.saveState()
                fitted = overlay.beginText(field['x'], height - field['baseline'])
                fitted.setFont(font, size)
                spacing = (field['width'] - measured) / max(len(text) - 1, 1)
                if len(text) > 1 and spacing >= -size * .1:
                    fitted.setCharSpace(spacing)
                else:
                    fitted.setHorizScale(100 * field['width'] / measured)
                fitted.textOut(text)
                overlay.drawText(fitted)
                overlay.restoreState()
            else:
                overlay.drawString(field['x'], height - field['baseline'], text)
        overlay.save()
        page.merge_page(PdfReader(BytesIO(stream.getvalue())).pages[0])
        writer.add_page(page)
    writer.add_metadata({'/Title': 'PEDIDO DE INSCRIÇÃO NO D.A.R.P.E', '/Subject': 'Modelo aprovado DARPE — consentimento manuscrito'})
    output = BytesIO()
    writer.write(output)
    return output.getvalue()
