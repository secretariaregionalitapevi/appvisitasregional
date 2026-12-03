"""Institutional individual exam history report."""
import io
from datetime import datetime
from html import escape
from django.http import HttpResponse
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from .report_identity import printed_by, RESPONSIBLE_HTML


def summary_worksheet(sheet, groups, totals):
    """Mesmos agrupamentos e categorias do quadro de controle na tela."""
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from .music_exams import LEGACY_FIELDS
    from openpyxl.utils import get_column_letter
    for span in ('A6:A7', 'B6:D6', 'E6:H6', 'I6:I7'):
        sheet.merge_cells(span)
    for address, label in [('A6', 'REGIÃO'), ('B6', 'MÚSICOS'), ('E6', 'ORGANISTAS'), ('I6', 'TOTAL GERAL')]:
        sheet[address] = label
    for column, label in enumerate(['Culto Oficial', 'Oficialização', 'Troca de instrumento',
                                     'RJM', 'Culto Oficial', 'Oficialização', 'Emergência'], 2):
        sheet.cell(7, column, label)
    edge = Side(style='thin', color='C8D1DA')
    border = Border(left=edge, right=edge, top=edge, bottom=edge)
    for row in sheet.iter_rows(min_row=6, max_row=7, max_col=9):
        for cell in row:
            cell.fill = PatternFill('solid', fgColor='35658E' if 5 <= cell.column <= 8 else '1E4B7A')
            cell.font = Font(bold=True, color='FFFFFF', size=10)
            cell.alignment = Alignment(horizontal='left' if cell.column == 1 else 'center', vertical='center', wrap_text=True)
            cell.border = border
    for row_number, item in enumerate([*groups, {**totals, 'grupo': 'TOTAIS GERAIS'}], 8):
        total = row_number == 8 + len(groups)
        for column, value in enumerate([item['grupo'], *[item.get(field, 0) for field in LEGACY_FIELDS], item.get('total', 0)], 1):
            cell = sheet.cell(row_number, column, value)
            cell.alignment = Alignment(horizontal='left' if column == 1 else 'center', vertical='center')
            cell.font = Font(size=11, bold=total or column in (1, 9), color='1E4B7A' if total or column in (1, 9) else '263746')
            cell.fill = PatternFill('solid', fgColor='EAF2F8' if total or column == 9 else 'F4F6F8' if row_number % 2 else 'FFFFFF')
            cell.border = border
        sheet.row_dimensions[row_number].height = 30
    for column, width in enumerate([33, 19, 19, 23, 14, 19, 19, 19, 16], 1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.row_dimensions[6].height = 26
    sheet.row_dimensions[7].height = 32
    sheet.freeze_panes = 'B8'
    sheet.auto_filter.ref = f'A7:I{7 + len(groups)}'
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation = 'landscape'
    sheet.page_setup.fitToWidth = 1


def report_year(request, rows):
    selected = str(request.GET.get('ano') or '')
    years = {str(row.get('data_exame') or '')[:4] for row in rows} - {''}
    return selected if len(selected) == 4 and selected.isdigit() else (
        next(iter(years)) if len(years) == 1 else str(timezone.localdate().year))


def history_pdf(request, rows):
    from .music_exams import actor, export_context, result_label
    now = timezone.localtime()
    stream = io.BytesIO()
    width, height = landscape(A4)
    usable = width - 56
    style = ParagraphStyle('cell', fontName='Helvetica', fontSize=7, leading=9)
    widths = [usable-590, 86, 245, 56, 80, 58, 65]
    # Fit text to its cell so each exam occupies one line, without clipping names.
    def p(value, width=None, approved=False):
        text = ' '.join(str(value or '—').split())
        font = 'Helvetica-Bold' if approved else 'Helvetica'
        size = min(7, 7*(width-12)/max(stringWidth(text, font, 7), 1)) if width else 7
        cell_style = ParagraphStyle('value', parent=style, fontName=font,
                                    fontSize=size, alignment=1 if approved else 0,
                                    textColor='#087a58' if approved else '#263238')
        return Paragraph(escape(text), cell_style)
    context = export_context(request)
    year = report_year(request, rows)
    def page(canvas, doc):
        center = []
        for text, size, font, leading in [
            ('CONGREGAÇÃO CRISTÃ NO BRASIL', 15, 'Helvetica-Bold', 18),
            ('Regional Itapevi - São Paulo', 9, 'Helvetica', 12),
            ('MÚSICA', 12, 'Helvetica-Bold', 16),
            ('Histórico individual de Exames e Testes', 9, 'Helvetica', 12)]:
            center.append(Paragraph(text, ParagraphStyle('title', fontName=font,
                          fontSize=size, leading=leading, alignment=1, textColor='#1e4b7a')))
        meta = Paragraph(f'Página {doc.page}<br/>Emissão: {now:%d/%m/%Y %H:%M}<br/>Recorte: Histórico individual<br/>{RESPONSIBLE_HTML}',
                         ParagraphStyle('meta', fontName='Helvetica', fontSize=7, leading=10, alignment=2))
        header = Table([['', center, meta]], colWidths=[190, usable-380, 190])
        header.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),
                                    ('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0),
                                    ('TOPPADDING',(0,0),(-1,-1),0),('BOTTOMPADDING',(0,0),(-1,-1),0)]))
        _, header_height = header.wrap(usable, 80)
        header.drawOn(canvas, 28, height-16-header_height)
        canvas.setFillColor(colors.HexColor('#1e4b7a'))
        canvas.setFont('Helvetica', 7)
        canvas.drawString(28, 17, f'Exames - Regional Itapevi - {year}')
        printed_by(canvas, actor(request), width-28, page=f'Página {doc.page}')
    headers = ['Aluno(a)', 'Município', 'Comum', 'Instrumento', 'Exame', 'Data', 'Resultado']
    heading_style = ParagraphStyle('head', parent=style, textColor=colors.white, fontName='Helvetica-Bold', alignment=1)
    data = [[Paragraph(escape(x), heading_style) for x in headers]]
    for r in rows:
        raw_date = r.get('data_exame')
        date = datetime.strptime(raw_date[:10], '%Y-%m-%d').strftime('%d/%m/%Y') if raw_date else '—'
        values = [r.get('nome_aluno'), r.get('municipio'), r.get('comum'),
                  r.get('instrumento'), r.get('tipo_exame'), date, result_label(r)]
        data.append([p(value, widths[column], column == 6 and value in {'APROVADO','APROVADA'})
                     for column, value in enumerate(values)])
    if not rows:
        data.append([p('Nenhum exame no recorte.')] + [p('') for _ in headers[1:]])
    table = Table(data, colWidths=widths, repeatRows=1, splitByRow=1)
    table.setStyle(TableStyle([('BACKGROUND', (0,0),(-1,0), colors.HexColor('#1e4b7a')),
                               ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f4f6f8')]),
                               ('GRID',(0,0),(-1,-1),.4,colors.HexColor('#c8d1da')),
                               ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),4),
                               ('BOTTOMPADDING',(0,0),(-1,-1),4)]))
    context_table = Table([[p(f'{len(rows)} registros · {context}')]], colWidths=[usable])
    context_table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#eaf2f8')),
                                      ('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]))
    SimpleDocTemplate(stream, pagesize=(width,height), leftMargin=28,rightMargin=28,topMargin=84,bottomMargin=34).build([context_table,table], onFirstPage=page,onLaterPages=page)
    response = HttpResponse(stream.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Historico_Exames_{now:%d_%m_%Y_%H_%M}.pdf"'
    return response
