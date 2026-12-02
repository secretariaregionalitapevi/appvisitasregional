from datetime import datetime
from io import BytesIO
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, RequestFactory
from openpyxl import Workbook
from pypdf import PdfReader

from ColorAdminApp.modules import music_ministry as api
from ColorAdminApp.modules.music_ministry_domain import parse_meeting, history
from ColorAdminApp.modules.music_ministry_justifications import prepare_justifications, save_justifications
from ColorAdminApp.modules.music_ministry_reports import build_pdf, ordered_event_rows, status_colors
from ColorAdminApp.tests.tests_music_ministry import source_data


class JustificationTests(SimpleTestCase):
    def setUp(self):
        self.sources = source_data()
        self.sources['legacy_events'] = [dict(id='rt', titulo='Reunião Técnica',
            tipo='REUNIAO_TECNICA', data_evento='2026-11-28')]
        self.sources['legacy_records'] = [dict(id='nominal', evento_id='rt', nome='Outro',
            comum_informada=self.sources['catalog'][0]['comum'], municipio_informado='ITAPEVI',
            cargo='Encarregado Local', situacao='PRESENTE')]
        self.people = api._people(self.sources)
        self.filters = {'ano': 2026, 'evento': 'legado:rt', 'cargo': 'ENCARREGADO_LOCAL', 'cadastro_completo': True}

    def workbook(self, reason='Trabalho'):
        book, stream = Workbook(), BytesIO()
        book.active.append(['Nome', 'Comum', 'Cidade', 'Cargo', 'Justificativa'])
        book.active.append(['José Silva', self.sources['catalog'][0]['comum'], 'ITAPEVI',
                            'Encarregado Local', reason])
        book.save(stream)
        return stream.getvalue()

    def parsed(self):
        return parse_meeting(self.workbook(), self.sources['catalog'])

    def result(self):
        s = self.sources
        return history(self.people, [], [], s['legacy_events'], s['legacy_records'], s['catalog'],
                       {'level': 'regional'}, self.filters, s['legacy_reviews'])

    def test_justification_workbook_keeps_reason_and_marks_justified(self):
        parsed = self.parsed()
        self.assertEqual((parsed['kind'], parsed['count']), ('justificativas', 1))
        self.assertEqual(parsed['records'][0]['situacao'], 'JUSTIFICOU')
        self.assertEqual(parsed['records'][0]['observacoes'], 'Trabalho')

    def test_blank_reason_and_formula_are_rejected(self):
        for reason in ('', '=1+1', 'x' * 1001):
            with self.subTest(reason=reason[:10]), self.assertRaises(ValueError):
                parse_meeting(self.workbook(reason), self.sources['catalog'])

    def test_current_roster_includes_nonattendees_without_backdating_their_role(self):
        row = next(row for row in self.result()['rows'] if row['nome'] == 'José Silva')
        cell = row['cells'][0]
        self.assertEqual(cell['situacao'], 'SEM_REGISTRO')
        self.assertTrue(cell['current_roster_reference'])
        self.assertFalse(cell['historical_role_known'])

    def test_dated_musician_is_not_promoted_to_conductor_by_complete_roster(self):
        for person in self.people:
            if person['nome'] == 'José Silva':
                person['transitions'] = [dict(campo='cargo_ministerio', anterior='Músico',
                    posterior='Encarregado Local', effective_at='2026-12-01', date_basis='manual')]
        self.assertFalse(any(row['nome'] == 'José Silva' for row in self.result()['rows']))

    def test_unlinked_archive_from_other_meetings_does_not_expand_current_roster(self):
        self.people.append(dict(key='importado:old', aliases=['importado:old'], nome='Arquivo antigo',
            comum=self.sources['catalog'][0]['comum'], municipio='ITAPEVI', roles=['ENCARREGADO_LOCAL'],
            source='arquivo', temporal=True))
        self.assertFalse(any(row['key'] == 'importado:old' for row in self.result()['rows']))

    def test_import_preserves_nominal_presence_and_is_idempotent(self):
        record = self.parsed()['records'][0]
        person = next(p for p in self.people if p['nome'] == 'José Silva')
        self.sources['legacy_records'].append(dict(id='jose', evento_id='rt', nome='José Silva',
            sam_pessoa_id='1', comum_informada=person['comum'], municipio_informado='ITAPEVI',
            cargo='Encarregado Local', situacao='PRESENTE'))
        plan = prepare_justifications(self.sources, self.people, 'legado:rt', [record], {'level': 'regional'})
        rpc = Mock()
        result = save_justifications(plan, rpc, 'operator', 'Operador')
        self.assertEqual(result['conflicts'], ['José Silva'])
        rpc.assert_not_called()
        self.sources['legacy_records'].pop()
        self.sources['legacy_reviews'] = [dict(event_id='rt', person_key=person['key'], nome=person['nome'],
            comum=person['comum'], municipio='ITAPEVI', roles=['ENCARREGADO_LOCAL'],
            situacao='JUSTIFICOU', observacoes='Trabalho', version=1)]
        plan = prepare_justifications(self.sources, self.people, 'legado:rt', [record], {'level': 'regional'})
        self.assertEqual(save_justifications(plan, rpc, 'operator', 'Operador')['existing'], ['José Silva'])
        rpc.assert_not_called()

    def test_duplicate_identity_and_wrong_scope_are_rejected_before_writing(self):
        record = self.parsed()['records'][0]
        with self.assertRaises(ValueError):
            prepare_justifications(self.sources, self.people, 'legado:rt', [record, {**record, 'row': 3}], {'level': 'regional'})
        with self.assertRaises(ValueError):
            prepare_justifications(self.sources, self.people, 'legado:rt', [record],
                                   {'level': 'municipal', 'municipio': 'COTIA'})

    def test_report_has_common_name_role_status_order_and_distinct_colors(self):
        data = self.result()
        data['filters'] = self.filters
        rows = ordered_event_rows(data)
        self.assertIn('BR-22-1', rows[0][1])
        self.assertEqual(rows[0][2], 'JOSÉ SILVA')
        self.assertEqual(rows[0][-1], 'Não justificou')
        self.assertNotEqual(status_colors('Presente'), status_colors('Justificou'))
        text = '\n'.join(page.extract_text() for page in PdfReader(BytesIO(
            build_pdf(data, 'Operador', datetime(2026, 12, 2, 12)))).pages)
        self.assertLess(text.index('Comum Congregação'), text.index('Nome\n'))
        self.assertIn('cadastro atual', text)
        self.assertIn('Não justificou', text)

    def test_import_requires_preview_owned_by_operator(self):
        request = RequestFactory().post('/', '{"event_id":"legado:rt","token":"other","conferido":true}',
                                        content_type='application/json')
        request.session = {'authenticated': True, 'user_id': 'operator', 'user_profile': {'full_name': 'Operador'}}
        with patch.object(api.music_events, '_allowed', return_value=True), \
             patch.object(api, 'user_scope', return_value={'level': 'regional'}), \
             patch.object(api.cache, 'get', return_value=None), patch.object(api, '_rpc') as rpc:
            self.assertEqual(api.api_manage(request, 'justificativas').status_code, 400)
            rpc.assert_not_called()

    def test_selected_role_excludes_other_ministries_and_hides_extra_roles(self):
        data = self.result()
        data['filters'] = self.filters
        row = data['rows'][0]
        row['cells'][0]['roles'] = ['ENCARREGADO_LOCAL', 'ANCIAO']
        data['rows'].append({**row, 'nome': 'Outro ministério', 'roles': ['ANCIAO'],
                            'cells': [{**row['cells'][0], 'roles': ['ANCIAO']}]})
        rows = ordered_event_rows(data)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][3], 'Encarregado Local')

    def test_compact_report_uses_page_area_for_large_roster(self):
        data = self.result()
        data['filters'] = self.filters
        row = data['rows'][0]
        data['rows'] = [{**row, 'nome': f'Encarregado {index:03}',
                        'key': f'sam:{index}'} for index in range(195)]
        document = PdfReader(BytesIO(build_pdf(data, 'Operador', datetime(2026, 12, 2, 12))))
        self.assertLessEqual(len(document.pages), 8)
        text = '\n'.join(page.extract_text() for page in document.pages)
        for index in range(195):
            self.assertIn(f'ENCARREGADO {index:03}', text)
        self.assertGreaterEqual(document.pages[0].extract_text().count('ENCARREGADO '), 18)
