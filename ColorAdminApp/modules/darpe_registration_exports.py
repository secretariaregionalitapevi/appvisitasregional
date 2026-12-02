"""Relatórios de fichas com o mesmo cabeçalho institucional do painel de cartas."""
import io
from datetime import datetime
from html import escape
from math import ceil
from zoneinfo import ZoneInfo

from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from . import darpe_registration as registration
from .darpe import _actor, _denied
from .darpe_registration_domain import ROLES, STATES
from .module_access import MODULE_DARPE, can_access_module
from .report_identity import RESPONSIBLE_HTML, printed_by, workbook_identity

HEADERS = ['Nome', 'Comum', 'Município', 'Funções', 'Situação da inscrição', 'Ficha digitalizada', 'Conclusão']


def date_time(value):
    if not value:
        return '—'
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(ZoneInfo('America/Sao_Paulo')).strftime('%d/%m/%Y %H:%M')


def values(row):
    return [row['nome'], row['comum'], row['municipio'], ', '.join(ROLES[key] for key in row['funcoes']),
            STATES[row['processo']], 'Recebida' if row.get('documento_id') else 'Aguardando', date_time(row.get('concluido_at'))]


def context(params):
    labels = [('municipio', 'Município'), ('comum', 'Comum'), ('ano', 'Ano'), ('mes', 'Mês'),
              ('situacao', 'Situação'), ('funcao', 'Função'), ('origem', 'Origem'), ('busca', 'Pesquisa')]
    parts = [label + ': ' + str(STATES.get(params[key], ROLES.get(params[key], params[key])))
             for key, label in labels if params.get(key)]
    for key, label in [('inicio', 'De'), ('fim', 'Até')]:
        if params.get(key):
            parts.append(label + ': ' + datetime.strptime(params[key], '%Y-%m-%d').strftime('%d/%m/%Y'))
    return ' · '.join(parts) or 'Todos os processos no escopo autorizado'


def build_excel(rows, scope, actor, now):
    book = Workbook()
    sheet = book.active
    sheet.title = 'Fichas DARPE'
    for index, title in enumerate(['CONGREGAÇÃO CRISTÃ NO BRASIL', 'Regional Itapevi - São Paulo · D.A.R.P.E',
                                   'Fichas de inscrição', scope, f'Emissão: {now:%d/%m/%Y %H:%M} · Responsável: Secretaria Regional da Música'], 1):
        sheet.merge_cells(start_row=index, start_column=1, end_row=index, end_column=7)
        cell = sheet.cell(index, 1, title)
        cell.font = Font(name='Calibri', size=15 if index == 1 else 10, bold=index < 4,
                         color='FFFFFF' if index < 3 else '1E4B7A')
        cell.fill = PatternFill('solid', fgColor='1E4B7A' if index < 3 else 'EAF2F8')
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        sheet.row_dimensions[index].height = 30 if index in {1, 4} else 24
    for column, header in enumerate(HEADERS, 1):
        cell = sheet.cell(6, column, header)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='1E4B7A')
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    widths = [32, 38, 26, 25, 36, 20, 24]
    for column, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    for number, row in enumerate(rows, 7):
        content = values(row)
        sheet.row_dimensions[number].height = max(28, max(ceil(len(str(value)) / widths[i]) for i, value in enumerate(content)) * 13 + 9)
        for column, value in enumerate(content, 1):
            cell = sheet.cell(number, column, value)
            cell.font = Font(name='Calibri', size=10, color='243746')
            cell.alignment = Alignment(wrap_text=True, vertical='center')
            cell.fill = PatternFill('solid', fgColor='FFFFFF' if number % 2 else 'F4F6F8')
            cell.border = Border(bottom=Side(style='thin', color='D8DEE5'))
    sheet.freeze_panes = 'A7'
    sheet.auto_filter.ref = f'A6:G{max(6, sheet.max_row)}'
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation = 'landscape'
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = '1:6'
    sheet.print_area = f'A1:G{sheet.max_row}'
    workbook_identity(book, actor)
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


def build_pdf(rows, scope, actor, now):
    output = io.BytesIO()
    page_width, page_height = landscape(A4)
    usable = page_width - 56
    body_style = ParagraphStyle('cell', fontName='Helvetica', fontSize=7.5, leading=10, textColor='#243746')
    header_style = ParagraphStyle('header', parent=body_style, fontName='Helvetica-Bold', textColor=colors.white, alignment=1)
    def para(text, style=body_style):
        return Paragraph(escape(str(text)), style)
    class NumberedCanvas(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.states = []
        def showPage(self):
            self.states.append(dict(self.__dict__))
            self._startPage()
        def save(self):
            total = len(self.states)
            for state in self.states:
                self.__dict__.update(state)
                title = Paragraph('<b><font size="15">CONGREGAÇÃO CRISTÃ NO BRASIL</font></b><br/>'
                                  '<font size="9">Regional Itapevi - São Paulo</font><br/>'
                                  '<b><font size="12" color="#1e4b7a">D.A.R.P.E</font></b><br/>'
                                  '<font size="9">Fichas de inscrição</font>',
                                  ParagraphStyle('title', parent=body_style, alignment=1, leading=15))
                metadata = Paragraph(f'Página {self._pageNumber} de {total}<br/>Emissão: {now:%d/%m/%Y %H:%M}<br/>'
                                     f'Recorte: {escape(scope[:180])}<br/>{RESPONSIBLE_HTML}',
                                     ParagraphStyle('metadata', parent=body_style, alignment=2, fontSize=7, leading=9))
                header = Table([['', title, metadata]], colWidths=[210, usable - 420, 210])
                header.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP')]))
                _, height = header.wrap(usable, 100)
                header.drawOn(self, 28, page_height - 16 - height)
                self.setFont('Helvetica', 7)
                self.setFillColor(colors.HexColor('#526371'))
                self.drawString(28, 19, 'D.A.R.P.E - Fichas de inscrição')
                printed_by(self, actor, page_width - 28, 19, f'Página {self._pageNumber} de {total}')
                super().showPage()
            super().save()
    table = Table([[para(label, header_style) for label in HEADERS]] + [[para(value) for value in values(row)] for row in rows],
                  colWidths=[usable * ratio for ratio in [.18, .21, .13, .12, .17, .09, .10]], repeatRows=1, hAlign='CENTER')
    table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e4b7a')),
                              ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f4f6f8')]),
                              ('GRID', (0, 0), (-1, -1), .4, colors.HexColor('#c8d1da')),
                              ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                              ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
    SimpleDocTemplate(output, pagesize=landscape(A4), leftMargin=28, rightMargin=28,
                      topMargin=110, bottomMargin=34).build([para(scope), para(f'{len(rows)} processos no recorte'), table], canvasmaker=NumberedCanvas)
    return output.getvalue()


@never_cache
@require_GET
def export(request, file_format):
    if not can_access_module(request, MODULE_DARPE):
        return _denied()
    if file_format not in {'pdf', 'xlsx'}:
        return JsonResponse({'error': 'Formato inválido.'}, status=400)
    try:
        rows = registration.selected(request)
        scope = context(request.GET)
        now = timezone.localtime()
        actor = _actor(request)['name']
        data = build_pdf(rows, scope, actor, now) if file_format == 'pdf' else build_excel(rows, scope, actor, now)
        response = HttpResponse(data, content_type='application/pdf' if file_format == 'pdf' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="Fichas_DARPE_{now:%d_%m_%Y_%H_%M}.{file_format}"'
        return response
    except (ValueError, registration.requests.RequestException):
        return registration._unavailable()
