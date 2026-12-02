"""PDF do cadastro regional do DARPE na mesma composição do relatório de justificativas."""
from html import escape
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .access_control import _norm
from .report_identity import RESPONSIBLE_HTML, printed_by

HEADERS = ['Nome completo', 'Comum', 'Contato', 'Instrumento', 'Funções', 'Situação']
ROLES = (('darpe_ministerio', 'Ministério'), ('darpe_atendente', 'Atendente'), ('darpe_colaborador', 'Colaborador'),
         ('darpe_encarregado', 'Encarregado de Orquestra'), ('darpe_musico', 'Músico'), ('darpe_organista', 'Organista'),
         ('darpe_grupo_canto', 'Grupo de Canto'))
# Mesmas cores dos badges do painel: texto, fundo e borda.
BADGES = {'ATIVO': ('#087A58', '#E7F7F1', '#BFE5D6'), 'SEM FICHA': ('#A96100', '#FFF3DF', '#F1D9AE'),
          'INATIVO': ('#657B8C', '#EDF2F5', '#D3DDE4')}
WIDTH, HEIGHT = landscape(A4)
USEFUL = WIDTH - 56
STYLE = ParagraphStyle('darpe-body', fontName='Helvetica', fontSize=7.5, leading=10, textColor=colors.HexColor('#263238'))


class StatusBadge(Flowable):
    def __init__(self, label):
        super().__init__()
        self.label = label
        self.width, self.height = 66, 18

    def draw(self):
        ink, fill, border = (colors.HexColor(value) for value in BADGES[self.label])
        canvas = self.canv
        canvas.saveState()
        canvas.setFillColor(fill)
        canvas.setStrokeColor(border)
        canvas.setLineWidth(.5)
        canvas.roundRect(0, 0, self.width, self.height, 5, fill=1, stroke=1)
        canvas.setFillColor(ink)
        canvas.circle(9, 9, 2, fill=1, stroke=0)
        canvas.setFont('Helvetica-Bold', 7)
        canvas.drawCentredString(self.width / 2 + 5, 6.5, self.label)
        canvas.restoreState()


def musical_role(row):
    if row.get('darpe_organista'):
        return 'ORGANISTA'
    if row.get('darpe_musico'):
        return 'MUSICO'
    if not row.get('darpe_musico_organista'):
        return ''
    return 'ORGANISTA' if 'ORGAO' in _norm(row.get('instrumento_oficializado')) or _norm(row.get('sexo')) == 'FEMININO' else 'MUSICO'


def role_labels(row):
    """Mesmas funções exibidas na tabela do painel, inclusive as derivadas do cadastro e do SAM."""
    labels = []
    for key, label in ROLES:
        if key == 'darpe_encarregado':
            if not (row.get(key) or row.get('encarregado_tipo')):
                continue
            kind = row.get('encarregado_tipo')
            label = {'LOCAL': 'Encarregado Local', 'REGIONAL': 'Encarregado Regional'}.get(kind, 'Encarregado (Âmbito a Conferir)')
        elif key == 'darpe_musico':
            if musical_role(row) != 'MUSICO':
                continue
        elif key == 'darpe_organista':
            if musical_role(row) != 'ORGANISTA':
                continue
        elif not row.get(key):
            continue
        elif key == 'darpe_ministerio':
            label = row.get('ministerio_descricao') or label
        elif key == 'darpe_colaborador' and (_norm(row.get('sexo')) in {'F', 'FEMININO', 'FEMININA'} or musical_role(row) == 'ORGANISTA'):
            label = 'Colaboradora'
        labels.append(label)
    return labels


def p(value, style=STYLE):
    return Paragraph(escape(str(value)).replace('\n', '<br/>'), style)


def column_widths(rows, phone):
    """Dimensiona pelo maior texto: nome nunca quebra, comum e funções quebram só se faltar largura."""
    def fit(values, font):
        return max([stringWidth(str(value), font, 7.5) for value in values] + [0]) + 12
    contacts = [phone(''.join(filter(None, [str(r.get('ddd') or ''), str(r.get('telefone') or '')]))) or '—' for r in rows]
    name = fit([r.get('nome_completo') or '—' for r in rows], 'Helvetica-Bold')
    common = fit([r.get('comum_exibicao') or r.get('comum_congregacao') or '—' for r in rows], 'Helvetica')
    instrument = fit([str(r.get('instrumento_oficializado') or '—').upper() for r in rows], 'Helvetica')
    roles = fit([', '.join(role_labels(r)) or '—' for r in rows], 'Helvetica')
    contact, status = max(fit(contacts, 'Helvetica'), 62), 74
    fixed = contact + status + instrument
    available = USEFUL - fixed
    wanted = {'name': max(name, 90), 'common': max(common, 90), 'roles': max(roles, 70)}
    excess = sum(wanted.values()) - available
    if excess > 0:
        # Tira primeiro de funções e comum, preservando a coluna do nome.
        for key, floor in (('roles', 70), ('common', 150)):
            cut = min(excess, wanted[key] - floor)
            wanted[key] -= max(cut, 0)
            excess -= max(cut, 0)
        if excess > 0:
            wanted['name'] -= excess
    else:
        extra = -excess
        wanted['common'] += extra * .5
        wanted['name'] += extra * .3
        wanted['roles'] += extra * .2
    return [wanted['name'], wanted['common'], contact, instrument, wanted['roles'], status]


def build_pdf(rows, filters, actor, now, status_of, phone):
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=landscape(A4), leftMargin=28, rightMargin=28, topMargin=100, bottomMargin=34)
    city_scope = ', '.join(filters.getlist('cidade')) or 'Todos os municípios'
    common_scope = ', '.join(filters.getlist('comum')) or 'Todas as comuns'

    def header(canvas, document):
        canvas.saveState()
        centered = ParagraphStyle('center', parent=STYLE, fontSize=9, leading=13, alignment=1)
        entity = ParagraphStyle('entity', parent=centered, fontName='Helvetica-Bold', fontSize=15, leading=20, spaceAfter=4, textColor=colors.black)
        module = ParagraphStyle('module', parent=centered, fontName='Helvetica-Bold', fontSize=11, leading=15, spaceAfter=5, textColor=colors.HexColor('#1E4B7A'))
        meta = ParagraphStyle('meta', parent=STYLE, alignment=2, fontSize=7, leading=11)
        title = [p('CONGREGAÇÃO CRISTÃ NO BRASIL', entity), p('Regional Itapevi - São Paulo', ParagraphStyle('region', parent=centered, spaceAfter=5)),
                 p('D.A.R.P.E', module), p('Cadastro Regional', centered)]
        metadata = Paragraph(f'<b>Página:</b> {document.page}<br/><b>Emissão:</b> {now:%d/%m/%Y %H:%M}<br/>'
                             f'<b>Município:</b> {escape(city_scope)}<br/><b>Comum:</b> {escape(common_scope)}<br/>{RESPONSIBLE_HTML}', meta)
        table = Table([['', title, metadata]], colWidths=[240, USEFUL - 480, 240])
        table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))
        _, height = table.wrap(USEFUL, 90)
        table.drawOn(canvas, 28, HEIGHT - 16 - height)
        canvas.setFillColor(colors.HexColor('#526371')); canvas.setFont('Helvetica', 7)
        canvas.drawString(28, 18, f'D.A.R.P.E · {len(rows)} cadastros · {city_scope}')
        printed_by(canvas, actor, WIDTH - 28, 18, f'Página {document.page}')
        canvas.restoreState()

    statuses = [status_of(row) for row in rows]
    context = (f'<b>Recorte:</b> {escape(city_scope)} · {escape(common_scope)}<br/>'
               f'<b>Cadastros:</b> {len(rows)} · <b>Ativos com ficha assinada:</b> {statuses.count("ATIVO")} · '
               f'<b>Sem ficha:</b> {statuses.count("SEM FICHA")}')
    band = Table([[Paragraph(context, STYLE)]], colWidths=[USEFUL])
    band.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#EAF2F8')), ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 8)]))
    heading = ParagraphStyle('heading', parent=STYLE, fontName='Helvetica-Bold', textColor=colors.white, alignment=1)
    group_style = ParagraphStyle('group', parent=STYLE, fontName='Helvetica-Bold', textColor=colors.white, fontSize=8)

    body, groups = [[p(h, heading) for h in HEADERS]], []
    for city in sorted({row.get('cidade') or 'Município não informado' for row in rows}, key=_norm):
        items = sorted((row for row in rows if (row.get('cidade') or 'Município não informado') == city),
                       key=lambda row: _norm(row.get('nome_completo')))
        groups.append(len(body))
        body.append([p(f'{city}  ({len(items)} {"cadastro" if len(items) == 1 else "cadastros"})', group_style)] + [''] * 5)
        for row in items:
            contact = phone(''.join(filter(None, [str(row.get('ddd') or ''), str(row.get('telefone') or '')]))) or '—'
            roles = ', '.join(role_labels(row)) or '—'
            body.append([Paragraph(f'<b><font color="#1E4B7A">{escape(str(row.get("nome_completo") or "—"))}</font></b>', STYLE),
                         p(row.get('comum_exibicao') or row.get('comum_congregacao') or '—'), p(contact),
                         p(str(row.get('instrumento_oficializado') or '—').upper()), p(roles), StatusBadge(status_of(row))])
    if not groups:
        body.append([p('Nenhum cadastro neste recorte.')] + [''] * 5)
    table = Table(body, colWidths=column_widths(rows, phone), repeatRows=1, splitByRow=1)
    style = [('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E4B7A')),
             ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F4F6F8')]),
             ('GRID', (0, 0), (-1, -1), .35, colors.HexColor('#D8DEE5')), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
             ('ALIGN', (-1, 1), (-1, -1), 'CENTER'), ('TOPPADDING', (0, 0), (-1, -1), 3.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 3.5)]
    for index in groups:
        style += [('SPAN', (0, index), (-1, index)), ('BACKGROUND', (0, index), (-1, index), colors.HexColor('#147F89'))]
    table.setStyle(TableStyle(style))
    doc.build([band, Spacer(1, 12), table], onFirstPage=header, onLaterPages=header)
    return stream.getvalue()
