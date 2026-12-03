"""PDF e Excel institucionais; o mesmo recorte da consulta individual."""
from datetime import datetime
from html import escape
from io import BytesIO
import re
from zoneinfo import ZoneInfo

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, PageBreak, Flowable

from .music_events_filenames import report_scope
from .music_ministry_domain import TITLE, ROLES, KINDS, STATES, code, regional_city
from .music_events_import import norm

NAVY, PALE = '1E4B7A', 'EAF2F8'
WIDTH, HEIGHT = landscape(A4)
USEFUL = WIDTH - 56
STYLE = ParagraphStyle('ministry-body', fontName='Helvetica', fontSize=8, leading=11, textColor=colors.HexColor('#263238'))


def percentage_palette(value):
    """Escala contínua: 0 vermelho, 50 laranja e 100 verde; sem dados é neutro."""
    if not isinstance(value, str) or not re.fullmatch(r'\d+(?:[.,]\d+)?%', value):
        return None
    number = float(value[:-1].replace(',', '.'))
    if not 0 <= number <= 100:
        return None
    red, orange, green = 'DC3545', 'F59E0B', '198754'
    left, right = (red, orange) if number <= 50 else (orange, green)
    weight = number / 50 if number <= 50 else (number - 50) / 50
    channels = [round(int(left[i:i+2], 16) * (1 - weight) + int(right[i:i+2], 16) * weight)
                for i in (0, 2, 4)]
    hex_color = lambda rgb: ''.join(f'{channel:02X}' for channel in rgb)
    return {'accent': hex_color(channels),
            'background': hex_color([round(channel * .16 + 255 * .84) for channel in channels]),
            'text': hex_color([round(channel * .47) for channel in channels])}


class PercentageBadge(Flowable):
    """Badge vetorial com texto selecionável, legível também na impressão."""
    def __init__(self, value):
        super().__init__()
        self.value, self.palette = value, percentage_palette(value)
        self.width, self.height, self.hAlign = 24, 12, 'CENTER'

    def draw(self):
        canvas = self.canv
        canvas.saveState()
        canvas.setFillColor(colors.HexColor('#' + self.palette['background']))
        canvas.setStrokeColor(colors.HexColor('#' + self.palette['accent']))
        canvas.setLineWidth(.5)
        canvas.roundRect(0, 0, self.width, self.height, 4, fill=1, stroke=1)
        canvas.setFillColor(colors.HexColor('#' + self.palette['text']))
        canvas.setFont('Helvetica-Bold', 7)
        canvas.drawCentredString(self.width / 2, 3.5, self.value)
        canvas.restoreState()


class MunicipalityLabel(Flowable):
    def __init__(self, text, height):
        super().__init__()
        self.text, self.width, self.height = text, 12, height

    def draw(self):
        from reportlab.pdfbase.pdfmetrics import stringWidth
        font_size = min(8, (self.height - 8) / max(stringWidth(self.text, 'Helvetica-Bold', 1), 1))
        self.canv.saveState()
        self.canv.translate(self.width / 2, self.height / 2)
        self.canv.rotate(90)
        self.canv.setFont('Helvetica-Bold', font_size)
        self.canv.setFillColor(colors.HexColor('#173F67'))
        self.canv.drawCentredString(0, -font_size / 3, self.text)
        self.canv.restoreState()


def status_colors(value):
    if value == 'Presente':
        return '167853', 'E5F4EC'
    if value == 'Justificou':
        return '226DA9', 'EDF5FB'
    if value in (STATES['SEM_REGISTRO'], 'Não justificou', 'NJ'):
        return 'B4233D', 'FCE8EC'
    if value in (STATES['CONFERIR'], 'Sem encarregado'):
        return '8A5B00', 'FFF3CD'
    if value in (STATES['SEM_DADOS'], STATES['NAO_APLICA'], 'Não informado', 'Enfermo'):
        return '637381', 'F0F2F4'
    return None


def p(text, style=STYLE):
    return Paragraph(escape('' if text is None else str(text).replace('Encarregado local', 'Encarregado Local')).replace('\n', '<br/>'), style)


def scope_text(data):
    cities = data.get('filters', {}).get('municipios') or data['selected_cities']
    from .music_events_dashboard import regional_city
    cities = sorted({regional_city(c) for c in cities})
    short = report_scope(cities)
    return short, 'Toda a Regional' if short == 'REGIONAL ITAPEVI' else ' / '.join(cities)


def context(data):
    filters = data.get('filters', {})
    parts = [f'Ano: {data["year"]}', scope_text(data)[1], ROLES.get(filters.get('cargo'), 'Todos os cargos'),
             KINDS.get(filters.get('tipo'), 'Todos os tipos de evento')]
    if filters.get('comuns'):
        parts.append('Comuns: ' + ', '.join(filters['comuns']))
    if filters.get('busca'):
        parts.append('Busca: ' + filters['busca'])
    event = selected_event(data)
    if event:
        parts.append(event['titulo'] + ' - ' + '/'.join(str(event['date'])[:10].split('-')[::-1]))
    if filters.get('situacao'):
        parts.append(STATES[filters['situacao']])
    return ' · '.join(parts)


def selected_event(data):
    key = data.get('filters', {}).get('evento')
    return next((event for event in data.get('event_options', []) if event['id'] == key), None)


def event_rows(data):
    filters = data.get('filters', {})
    selected_event = filters.get('evento') or ''
    role_filter = filters.get('cargo')
    # Enforce the selected role in this export boundary too, including multi-role people.
    if role_filter:
        filtered_rows = []
        for row in data['rows']:
            cells = [{**cell, 'roles': [role_filter]} for cell in row['cells']
                     if role_filter in cell.get('roles', row.get('roles', []))
                     and (not selected_event or cell['event_id'] == selected_event)]
            if cells:
                filtered_rows.append({**row, 'cells': cells})
        data = {**data, 'rows': filtered_rows}
    if not selected_event.startswith('legado:') or filters.get('cargo') not in ('', 'ENCARREGADO_LOCAL'):
        return [[row['municipio'], row['nome'].upper(), ' / '.join(ROLES.get(role, role) for role in cell['roles']),
                 cell['comum'], STATES[cell['situacao']]] for row in data['rows'] for cell in row['cells']]

    raw_event_id = selected_event.removeprefix('legado:')
    city_filter = {regional_city(city).casefold() for city in filters.get('municipios', [])}
    common_filter = set(filters.get('comuns', []))
    search = str(filters.get('busca') or '').casefold()
    conductor_labels = {
        'PRESENTE': 'Presente', 'JUSTIFICOU': 'Justificou', 'NAO_JUSTIFICOU': 'Não justificou',
        'NAO_INFORMADO': 'Não informado', 'SEM_ENCARREGADO': 'Sem encarregado', 'ENFERMO': 'Enfermo',
    }
    candidates_by_common = {}
    for row in data['rows']:
        for cell in row['cells']:
            roles = cell.get('roles', row.get('roles', []))
            if cell.get('event_id') == selected_event and 'ENCARREGADO_LOCAL' in roles:
                common = code(cell.get('comum') or row.get('comum'))
                candidates_by_common.setdefault(common, []).append((row, cell))

    conductor_rows, replaced_commons = [], set()
    statuses = sorted((status for status in data.get('legacy_conductor_statuses', [])
                       if status.get('event_id') == raw_event_id),
                      key=lambda status: (status.get('municipio', ''), status.get('comum', '')))
    for status in statuses:
        common_code = code(status.get('comum_codigo') or status.get('comum'))
        label = conductor_labels.get(status.get('situacao'))
        municipality = regional_city(status.get('municipio') or '')
        if (not label or city_filter and municipality.casefold() not in city_filter
                or common_filter and common_code not in common_filter
                or filters.get('situacao') and filters['situacao'] != status.get('situacao')):
            continue
        candidates = candidates_by_common.get(common_code, [])
        if any(cell.get('situacao') in ('PRESENTE', 'JUSTIFICOU') or cell.get('version', 0) for _, cell in candidates):
            continue
        names = [] if status.get('situacao') == 'SEM_ENCARREGADO' else sorted(
            {row['nome'] for row, _ in candidates}, key=str.casefold)
        name = ' / '.join(names) or '—'
        if search and search not in ' '.join((name, municipality, status.get('comum', ''))).casefold():
            continue
        conductor_rows.append([municipality, name.upper(), 'Encarregado Local',
                               status.get('comum') or common_code, label])
        replaced_commons.add(common_code)

    rows = [[row['municipio'], row['nome'].upper(), ' / '.join(ROLES.get(role, role) for role in cell['roles']),
             cell['comum'], STATES[cell['situacao']]]
            for row in data['rows'] for cell in row['cells']
            if not (code(cell.get('comum') or row.get('comum')) in replaced_commons
                    and 'ENCARREGADO_LOCAL' in cell.get('roles', row.get('roles', [])))]
    return rows + conductor_rows


def summary_rows(data):
    return [[r['municipio'], r['nome'].upper(), ' / '.join(ROLES.get(role, role) for role in r['roles']), r['comum'],
             f'{r["present"]}/{r["verified"]}' if r['verified'] else 'Sem conferência',
             r['states'].get('JUSTIFICOU', 0), r['states'].get('SEM_REGISTRO', 0),
             r['states'].get('CONFERIR', 0), r['states'].get('SEM_DADOS', 0)] for r in data['rows']]


def detail_rows(data):
    return [[r['municipio'], r['nome'].upper(), str(c['date'])[:10][8:10] + '/' + str(c['date'])[5:7] + '/' + str(c['date'])[:4],
             c['titulo'], KINDS[c['tipo']], c['local'], c['modalidade'].title(), STATES[c['situacao']],
             c.get('observacoes', '')] for r in data['rows'] for c in r['cells']]


def matrix_events(data):
    used = {cell['event_id'] for row in data['rows'] for cell in row['cells']}
    return [event for event in data.get('event_options', []) if event['id'] in used]


def matrix_table(data, events):
    headers = ['Município', 'Nome', 'Comum', 'Ministério / cargo'] + [
        event_heading(event) for event in events]
    rows = []
    for row in data['rows']:
        cells = {cell['event_id']: cell for cell in row['cells']}
        rows.append([row['municipio'], row['nome'].upper(), row['comum'],
                     ' / '.join(ROLES.get(role, role) for role in row['roles'])] + [
            STATES['NAO_APLICA'] if event['id'] not in cells
            else STATES[cells[event['id']]['situacao']]
            for event in events])
    if data.get('filters', {}).get('visao') == 'anual':
        # O cargo já aparece no recorte; reservar largura para os encontros.
        headers.pop(3)
        for values in rows:
            values.pop(3)
        headers += ['Pres.', 'Conf.', '% presença']
        for values, row in zip(rows, data['rows']):
            verified = sum(cell['situacao'] in {'PRESENTE', 'JUSTIFICOU', 'SEM_REGISTRO'} for cell in row['cells'])
            present = sum(cell['situacao'] == 'PRESENTE' for cell in row['cells'])
            values += [present, verified, f'{100 * present / verified:.0f}%' if verified else '—']
    return headers, rows


def event_heading(event):
    day = '/'.join(str(event['date'])[:10].split('-')[::-1])
    title = re.sub(r'\s*[·-]?\s*' + re.escape(day), '', event['titulo']).strip(' ·-')
    return title + '\n' + day


SUMMARY = ['Município', 'Nome', 'Cargo', 'Comum', 'Presenças / conferidos', 'Justificou', 'Sem presença', 'Pendentes', 'Sem dados']
DETAIL = ['Município', 'Nome', 'Data', 'Evento', 'Tipo', 'Local', 'Modalidade', 'Situação', 'Observações']
EVENT = ['Município', 'Comum Congregação', 'Nome', 'Ministério / Cargo', 'Situação']


def ordered_event_rows(data):
    rows = [[city, common, name, role, 'Não justificou' if state == STATES['SEM_REGISTRO'] else state]
            for city, name, role, common, state in event_rows(data)]
    return sorted(rows, key=lambda row: (norm(row[0]), norm(row[1].split(' - ', 1)[-1]), norm(row[2])))


def grouped_event_tables(rows, heading, first_page_height=None):
    """Repeat the side municipality identifier and table header on every page."""
    from .music_events_annual_reports import CITY_COLORS
    from reportlab.pdfbase.pdfmetrics import stringWidth
    widths = [18, 230, USEFUL - 18 - 230 - 115 - 100, 115, 100]
    cell_style = ParagraphStyle('compact-event', parent=STYLE, fontSize=7.5, leading=9.5)
    page_height = HEIGHT - 100 - 34 - 12
    blocks = []
    def row_heights(chunk):
        heights = [max(16, max(p(value, cell_style).wrap(widths[col] - 8, 1000)[1] + 5.5
                   for col, value in enumerate(row) if col)) for row in chunk]
        start = 0
        while start < len(chunk):
            end = start + 1
            while end < len(chunk) and chunk[end][0] == chunk[start][0]:
                end += 1
            minimum = stringWidth(chunk[start][0], 'Helvetica-Bold', 8) + 20
            heights[start] += max(0, minimum - sum(heights[start:end]))
            start = end
        return heights

    # Keep each page's vertical city labels legible, including short end blocks.
    chunks, chunk = [], []
    for row in rows:
        limit = first_page_height if not chunks and first_page_height is not None else page_height
        if chunk and 18 + sum(row_heights(chunk + [row])) > limit:
            chunks.append(chunk)
            chunk = []
        chunk.append(row)
    if chunk:
        chunks.append(chunk)
    for chunk in chunks:
        body = [[p(label, heading) for label in ['', *EVENT[1:]]]]
        heights = [18, *row_heights(chunk)]
        for row in chunk:
            line = ['']
            for col, value in enumerate(row[1:], 1):
                palette = status_colors(value) if col == 4 else None
                style = ParagraphStyle('event-cell', parent=cell_style,
                    alignment=1 if col in (3, 4) else 0,
                    fontName='Helvetica-Bold' if col == 4 else 'Helvetica',
                    textColor=colors.HexColor('#' + palette[0]) if palette else STYLE.textColor)
                line.append(p(value, style))
            body.append(line)
        commands = [('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E4B7A')),
            ('ROWBACKGROUNDS', (1, 1), (-1, -1), [colors.white, colors.HexColor('#F4F6F8')]),
            ('GRID', (0, 0), (-1, -1), .35, colors.HexColor('#C8D1DA')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 2.75), ('BOTTOMPADDING', (0, 0), (-1, -1), 2.75),
            ('LEFTPADDING', (1, 0), (-1, -1), 4), ('RIGHTPADDING', (1, 0), (-1, -1), 4),
            ('LEFTPADDING', (0, 0), (0, -1), 3), ('RIGHTPADDING', (0, 0), (0, -1), 3)]
        start = 0
        while start < len(chunk):
            city, end = chunk[start][0], start
            while end + 1 < len(chunk) and chunk[end + 1][0] == city:
                end += 1
            height = sum(heights[start + 1:end + 2])
            label = MunicipalityLabel(city, height - 12)
            body[start + 1][0] = label
            commands.extend([('SPAN', (0, start + 1), (0, end + 1)),
                ('BACKGROUND', (0, start + 1), (0, end + 1), colors.HexColor(CITY_COLORS.get(city, '#EAF2F8'))),
                ('ALIGN', (0, start + 1), (0, end + 1), 'CENTER')])
            start = end + 1
        table = Table(body, colWidths=widths, rowHeights=heights, repeatRows=1)
        table.setStyle(TableStyle(commands))
        blocks.append(table)
    return blocks


def build_pdf(data, actor, now):
    by_event = bool(data.get('filters', {}).get('evento'))
    report_title = 'Lista de presentes' if data.get('filters', {}).get('situacao') == 'PRESENTE' else 'Participação no encontro'
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=landscape(A4), leftMargin=28, rightMargin=28, topMargin=100, bottomMargin=34)
    heading = ParagraphStyle('heading', parent=STYLE, textColor=colors.white, fontName='Helvetica-Bold', alignment=1)
    bold = ParagraphStyle('bold', parent=STYLE, fontName='Helvetica-Bold', textColor=colors.HexColor('#1E4B7A'))
    def header(canvas, document):
        canvas.saveState()
        entity = ParagraphStyle('entity', parent=bold, fontSize=15, leading=20, spaceAfter=4, alignment=1, textColor=colors.black)
        centered = ParagraphStyle('centered', parent=STYLE, fontSize=9, leading=13, alignment=1)
        region = ParagraphStyle('header-region', parent=centered, spaceAfter=5)
        module = ParagraphStyle('module', parent=bold, fontSize=11, leading=15, spaceAfter=5, alignment=1)
        meta = ParagraphStyle('meta', parent=STYLE, alignment=2, fontSize=7, leading=10)
        title = [p('CONGREGAÇÃO CRISTÃ NO BRASIL', entity), p('Regional Itapevi - São Paulo', region),
                 p('Relatório de Presença', module), p(report_title if by_event else
                   'Acompanhamento integrado anual' if data.get('filters', {}).get('visao') == 'anual'
                   else 'Acompanhamento anual por pessoa', centered)]
        metadata = Paragraph(f'<b>Página:</b> {document.page}<br/><b>Emissão:</b> {now:%d/%m/%Y %H:%M}<br/><b>Recorte:</b> {escape(scope_text(data)[0])}<br/><b>Responsável:</b> Secretaria Regional da Música', meta)

        table = Table([['', title, metadata]], colWidths=[190, USEFUL - 380, 190])
        table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                                   ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))
        _, height = table.wrap(USEFUL, 90)
        table.drawOn(canvas, 28, HEIGHT - 16 - height)
        canvas.setFillColor(colors.HexColor('#526371'))
        canvas.setFont('Helvetica', 7)
        footer_left = f'Regional Itapevi - {data["year"]} - {scope_text(data)[1].title()} - SP'
        footer_right = f'Impresso por: {actor} - Página {document.page}'
        # Keep both sides on the same baseline, even with longer names or scopes.
        from reportlab.pdfbase.pdfmetrics import stringWidth
        total_width = stringWidth(footer_left, 'Helvetica', 7) + stringWidth(footer_right, 'Helvetica', 7)
        canvas.setFont('Helvetica', min(7, 7 * (USEFUL - 20) / max(total_width, 1)))
        canvas.drawString(28, 18, footer_left)
        from .report_identity import printed_by
        printed_by(canvas, actor, WIDTH - 28, 18, f'Página {document.page}')
        canvas.restoreState()
    def table(labels, rows, widths, matrix=False):
        body = [[p(label, heading) for label in labels]]
        absent = ParagraphStyle('absence', parent=STYLE, textColor=colors.HexColor('#B4233D'), fontName='Helvetica-Bold')
        status_col = 4 if labels == EVENT else 7 if labels == DETAIL else -1
        matrix_status_col = 3 if data.get('filters', {}).get('visao') == 'anual' else 4
        body += [[p(value, ParagraphStyle('status', parent=STYLE, alignment=1 if matrix or labels in (EVENT, DETAIL) and col == status_col else 0, fontName='Helvetica-Bold', textColor=colors.HexColor('#' + status_colors(value)[0])) if (col == status_col or matrix and col >= matrix_status_col) and status_colors(value) else ParagraphStyle('matrix-cell', parent=STYLE, alignment=1) if matrix and col >= matrix_status_col else absent if labels == SUMMARY and col == 4 and str(value).startswith('0/') else STYLE)
                  for col, value in enumerate(row)] for row in rows]
        if matrix and data.get('filters', {}).get('visao') == 'anual':
            for index, row in enumerate(rows, 1):
                if percentage_palette(row[-1]):
                    body[index][-1] = PercentageBadge(row[-1])
        if not rows:
            body.append([p('Nenhum registro para o recorte.')] + [''] * (len(labels) - 1))
        result = Table(body, colWidths=widths, repeatRows=1, splitByRow=1)
        result.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E4B7A')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F4F6F8')]),
            ('GRID', (0, 0), (-1, -1), .35, colors.HexColor('#C8D1DA')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6)]))
        if matrix and data.get('filters', {}).get('visao') == 'anual':
            result.setStyle(TableStyle([('VALIGN', (-1, 1), (-1, -1), 'MIDDLE')]))
        return result
    event = selected_event(data)
    event_title = event['titulo'] if event else 'Todos os eventos do ano'
    event_date = '/'.join(str(event['date'])[:10].split('-')[::-1]) if event else str(data['year'])
    report_rows = ordered_event_rows(data) if by_event else None
    selected_common_count = (len({(row[0], code(row[1])) for row in report_rows}) if by_event else
                             len({(r['municipio'], code(r['comum'])) for r in data['rows']}))
    report_count = len(report_rows) if by_event else len(data['rows'])
    band_text = (f'<b>Evento:</b> {escape(event_title)}<br/>'
                 f'<b>Data / período:</b> {event_date} &nbsp; | &nbsp; <b>Municípios:</b> {escape(scope_text(data)[1])}<br/>'
                 f'<b>Cargo:</b> {escape(ROLES.get(data.get("filters", {}).get("cargo"), "Todos os cargos").replace("Encarregado local", "Encarregado Local"))} &nbsp; | &nbsp; '
                 f'<b>Situação:</b> {escape(STATES.get(data.get("filters", {}).get("situacao"), "Todas as situações"))}<br/>'
                 f'<b>Pessoas na lista:</b> {report_count} &nbsp; | &nbsp; <b>Comuns na lista:</b> {selected_common_count}')
    band = Table([[Paragraph(band_text, STYLE)]], colWidths=[USEFUL])
    band.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#EAF2F8')),
                             ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 8)]))
    if by_event:
        rows = ordered_event_rows(data)
        story = [band, Spacer(1, 10)]
        if data.get('filters', {}).get('cadastro_completo'):
            story.extend([p('Público esperado: cadastro de encarregados por comum, com os vínculos históricos disponíveis. '
                'Na falta de histórico, usa-se o cadastro atual. Presenças nominais têm prioridade.'), Spacer(1, 8)])
        counts = {state: sum(row[-1] == state for row in rows) for state in ('Presente', 'Justificou', 'Não justificou')}
        unresolved_count = len(rows) - sum(counts.values())
        story.extend([p(f'{len(rows)} registros · {counts["Presente"]} presentes · {counts["Justificou"]} justificaram · '
                       f'{counts["Não justificou"]} não justificaram' +
                       (f' · {unresolved_count} a conferir' if unresolved_count else ''), bold), Spacer(1, 8)])
        available_height = HEIGHT - doc.topMargin - doc.bottomMargin - 12
        consumed = sum(flowable.wrap(USEFUL - 12, available_height)[1] for flowable in story)
        blocks = grouped_event_tables(rows, heading, first_page_height=available_height - consumed)
        for index, block in enumerate(blocks):
            if index:
                story.append(PageBreak())
            story.append(block)
        if not blocks:
            story.append(p('Nenhum registro para o recorte.'))
        doc.build(story, onFirstPage=header, onLaterPages=header)
        return stream.getvalue()
    events = matrix_events(data)
    story = [band, Spacer(1, 10), p('Uma linha por pessoa; cada coluna representa um encontro. '
             'Pendências e eventos sem dados não são ausências.' +
             (' Pres. = presenças; Conf. = encontros conferidos; % presença = Pres. ÷ Conf. '
              'Não se aplica fica fora do cálculo.' if data.get('filters', {}).get('visao') == 'anual' else '')), Spacer(1, 8)]
    # Keep event columns readable even when the annual selection grows.
    blocks = [events[start:start + 5] for start in range(0, len(events), 5)] or [[]]
    for index, block in enumerate(blocks):
        if index:
            story.extend([PageBreak(), p(f'Continuação dos eventos · bloco {index + 1} de {len(blocks)}', bold), Spacer(1, 8)])
        labels, rows = matrix_table(data, block)
        fixed = [60, 130, 145, 65]
        if data.get('filters', {}).get('visao') == 'anual':
            labels[-1] = '%'
            fixed = [60, 110, 120]
            widths = fixed + [(USEFUL - sum(fixed) - 108) / len(block)] * len(block) + [36, 36, 36] if block else fixed + [(USEFUL - sum(fixed)) / 3] * 3
        else:
            widths = fixed + [(USEFUL - sum(fixed)) / len(block)] * len(block) if block else [80, 200, USEFUL - 400, 120]
        story.append(table(labels, rows, widths, matrix=True))
    doc.build(story, onFirstPage=header, onLaterPages=header)
    return stream.getvalue()


def build_excel(data, actor, now):
    workbook = Workbook()
    events = matrix_events(data)
    headers, rows = matrix_table(data, events)
    widths = [22, 38, 48, 28] + [25] * len(events)
    if data.get('filters', {}).get('visao') == 'anual':
        widths.pop(3)
        widths += [14, 14, 14]
    sheets = [('Acompanhamento', headers, rows, widths)]
    if data.get('filters', {}).get('evento'):
        title = 'Presenças' if data.get('filters', {}).get('situacao') == 'PRESENTE' else 'Participação'
        sheets = [(title, EVENT, ordered_event_rows(data), [28, 55, 42, 30, 28])]
    for index, (name, headers, rows, widths) in enumerate(sheets):
        sheet = workbook.active if index == 0 else workbook.create_sheet(name)
        sheet.title = name
        last = get_column_letter(len(headers))
        for row_no, value in [(1, 'CONGREGAÇÃO CRISTÃ NO BRASIL'), (2, 'Regional Itapevi - São Paulo'),
                              (3, TITLE), (4, context(data)), (5, f'Emissão: {now:%d/%m/%Y %H:%M} · Secretaria Regional da Música')]:
            sheet.merge_cells(f'A{row_no}:{last}{row_no}')
            cell = sheet.cell(row_no, 1, value)
            cell.font = Font(size=15 if row_no == 1 else 10, bold=row_no <= 3, color='FFFFFF' if row_no <= 2 else NAVY)
            cell.fill = PatternFill('solid', fgColor=NAVY if row_no <= 2 else PALE)
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            sheet.row_dimensions[row_no].height = 30 if row_no == 4 else 24
        sheet.append([f'Lista do encontro · {len(rows)} registros' if headers == EVENT else
                      'Uma linha por pessoa e uma coluna por encontro. Pendências e eventos sem dados não são ausências.'])
        sheet.merge_cells(f'A6:{last}6')
        sheet.cell(6, 1).alignment = Alignment(wrap_text=True)
        sheet.row_dimensions[6].height = 28
        sheet.append(headers)
        for cell in sheet[7]:
            cell.fill = PatternFill('solid', fgColor=NAVY)
            cell.font = Font(color='FFFFFF', bold=True)
            cell.alignment = Alignment(horizontal='center', wrap_text=True)
        sheet.row_dimensions[7].height = 60 if not data.get('filters', {}).get('evento') else 30
        for row_index, row in enumerate(rows, 8):
            for col, value in enumerate(row, 1):
                cell = sheet.cell(row_index, col, value)
                if isinstance(value, str):
                    cell.data_type = 's'
                cell.alignment = Alignment(vertical='top', wrap_text=True)
                cell.border = Border(bottom=Side(style='thin', color='D8DEE5'))
                if row_index % 2 == 0:
                    cell.fill = PatternFill('solid', fgColor='F4F6F8')
                first_event_col = 4 if data.get('filters', {}).get('visao') == 'anual' else 5
                if (name == 'Acompanhamento' and col >= first_event_col) or (headers == EVENT and col == 5):
                    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                    palette = status_colors(value)
                    if palette:
                        cell.font = Font(bold=True, color=palette[0])
                        cell.fill = PatternFill('solid', fgColor=palette[1])
                if headers == SUMMARY and col == 5 and str(value).startswith('0/'):
                    cell.fill = PatternFill('solid', fgColor='FCE8EC')
                    cell.font = Font(bold=True, color='B4233D')
                if name == 'Acompanhamento' and data.get('filters', {}).get('visao') == 'anual' and col == len(headers):
                    palette = percentage_palette(value)
                    if palette:
                        cell.fill = PatternFill('solid', fgColor=palette['background'])
                        cell.font = Font(bold=True, color=palette['text'])
                        cell.border = Border(bottom=Side(style='thin', color=palette['accent']))
            sheet.row_dimensions[row_index].height = 42 if index == 0 else 60
        for col, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(col)].width = width
        sheet.freeze_panes = ('D8' if data.get('filters', {}).get('visao') == 'anual' else 'E8') if name == 'Acompanhamento' else 'A8'
        sheet.auto_filter.ref = f'A7:{last}{max(7, sheet.max_row)}'
        sheet.sheet_view.showGridLines = False
        sheet.page_setup.orientation = 'landscape'
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
        sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.print_title_rows = '1:7'
        sheet.print_options.horizontalCentered = True
        sheet.print_area = f'A1:{last}{sheet.max_row}'
        sheet.oddFooter.center.text = 'Regional Itapevi · Página &P de &N'
        sheet.oddFooter.right.text = 'Impresso por: ' + actor.replace('&', '&&')
    stream = BytesIO()
    from .report_identity import workbook_identity
    workbook_identity(workbook, actor)
    workbook.save(stream)
    return stream.getvalue()


def export_response(data, request, file_format):
    profile = request.session.get('user_profile') or {}
    actor = profile.get('full_name') or profile.get('nome') or profile.get('name') or 'Usuário'
    now = datetime.now(ZoneInfo('America/Sao_Paulo'))
    content = build_pdf(data, actor, now) if file_format == 'pdf' else build_excel(data, actor, now)
    extension = 'pdf' if file_format == 'pdf' else 'xlsx'
    scope = report_scope(data.get('filters', {}).get('municipios') or data['selected_cities'], filename=True)
    response = HttpResponse(content, content_type='application/pdf' if extension == 'pdf' else
                            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    event = selected_event(data)
    from .music_events_filenames import download_header
    if event:
        labels = {'REUNIAO_MINISTERIO': 'REUNIÃO_MUSICAL', 'ENSAIO_REGIONAL': 'ENSAIO_REGIONAL',
                  'ENSAIO_MUNICIPAL': 'ENSAIO_MUNICIPAL', 'REUNIAO_TECNICA': 'REUNIÃO_TÉCNICA', 'CAPACITACAO': 'CAPACITAÇÃO'}
        label = labels.get(event.get('tipo'), 'PRESENÇA')
        if str(event.get('local', '')).upper() in ('BRÁS', 'BRAS'):
            label += '_BRÁS'
        stamp = '_'.join(str(event['date'])[:10].split('-')[::-1])
        filename = f'[RELATÓRIO] {label}_{stamp}.{extension}'
    else:
        filename = f'[RELATÓRIO] INTEGRADO_{scope.upper()}_ANUAL_{str(data["year"])[-2:]}.{extension}'
    response['Content-Disposition'] = download_header(filename)
    response['Cache-Control'] = 'private, no-store'
    return response
