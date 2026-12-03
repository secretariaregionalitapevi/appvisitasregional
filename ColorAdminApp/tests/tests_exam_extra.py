import json
from unittest.mock import patch
from django.test import RequestFactory, SimpleTestCase
from ColorAdminApp.modules import music_exams as exams
from ColorAdminApp.modules.exam_import_api import row_payload
from ColorAdminApp.modules.exam_import_batch import uniform_payloads


class ExtraExamTests(SimpleTestCase):
    def setUp(self):
        self.student = {'id': 'student', 'nome_aluno': 'ALUNO TESTE', 'municipio': 'ITAPEVI',
                        'comum_congregacao': 'BR-22-2441 - JARDIM HOKKAIDO',
                        'cargo_ministerio': 'MÚSICO', 'instrumento': 'VIOLINO'}
        self.row = {'nome': 'ALUNO TESTE', 'comum': self.student['comum_congregacao'],
                    'tipo_exame': 'OFICIALIZAÇÃO', 'resultado': 'APROVADO'}
        self.request = RequestFactory().post('/')
        self.request.session = {'user_profile': {'role_id': 1, 'full_name': 'Responsável'}}

    def test_import_retains_extra_date_and_marks_both_categories(self):
        for role, instrument in [('MÚSICO', 'VIOLINO'), ('ORGANISTA', 'ÓRGÃO')]:
            student = dict(self.student, cargo_ministerio=role, instrumento=instrument)
            choice = {'aluno_id': student['id'], 'data_exame': '2026-11-28', 'historico_sem_agenda': True}
            _, payload = row_payload(self.row, choice, {'student': student}, [], self.request)
            self.assertEqual(payload['data_exame'], '2026-11-28')
            self.assertNotIn('agenda_evento_id', payload)
            self.assertTrue(exams.restore_agenda(dict(payload))['exame_extra'])

    def test_missing_agenda_automatically_marks_extra_without_checkbox(self):
        _, payload = row_payload(self.row, {'aluno_id': 'student', 'data_exame': '2026-11-06'},
                                 {'student': self.student}, [], self.request)
        self.assertIn(exams.EXTRA_EXAM_NOTE, payload['observacoes'])

    def test_regular_agenda_exam_is_not_marked_extra(self):
        event = {'id': 'agenda', 'titulo': 'Avaliação de Músicos (Itapevi)', 'data': '2026-11-14',
                 'url': 'https://example.test'}
        _, payload = row_payload(self.row, {'aluno_id': 'student', 'data_exame': event['data'],
                                           'historico_sem_agenda': True}, {'student': self.student}, [event], self.request)
        self.assertFalse(exams.restore_agenda(dict(payload))['exame_extra'])

    def test_marker_is_idempotent_and_computed_flag_is_not_a_database_column(self):
        notes = exams.extra_exam_notes('Observação original')
        self.assertEqual(exams.extra_exam_notes(notes), notes)
        payload = exams.restore_agenda({'observacoes': notes})
        self.assertNotIn('exame_extra', uniform_payloads([payload])[0])

    def test_manual_date_outside_agenda_automatically_registers_extra(self):
        for role, instrument in [('MÚSICO', 'VIOLINO'), ('ORGANISTA', 'ÓRGÃO')]:
            student = dict(self.student, cargo_ministerio=role, instrumento=instrument)
            request = RequestFactory().post('/', data=json.dumps({'aluno_id': 'student',
                'data_exame': '2026-11-28', 'tipo_exame': 'OFICIALIZAÇÃO',
                'resultado': 'APROVADO'}), content_type='application/json')
            request.session = self.request.session
            with patch.object(exams, 'can_open_module', return_value=True), \
                 patch.object(exams, 'visible_students', return_value=[student]), \
                 patch.object(exams, 'agenda_events', return_value=[]) as agenda, \
                 patch.object(exams, 'save_exam', side_effect=lambda payload: dict(payload, id='saved')) as save, \
                 patch.object(exams, 'sync_shared_exam'), patch.object(exams, 'update_student_stage'):
                response = exams.api_record(request)
            self.assertEqual(response.status_code, 200, response.content)
            agenda.assert_called_once()
            self.assertEqual(save.call_args.args[0]['data_exame'], '2026-11-28')
            self.assertIn(exams.EXTRA_EXAM_NOTE, save.call_args.args[0]['observacoes'])

    def test_existing_unmarked_records_are_classified_by_date_city_and_category(self):
        events = [{'id': 'regular', 'titulo': 'Avaliação de Músicos (Itapevi)', 'data': '2026-11-14'}]
        base = {'municipio': 'ITAPEVI', 'categoria': 'MÚSICO', 'resultado': 'APROVADO'}
        rows = [dict(base, data_exame='2026-11-06'), dict(base, data_exame='2026-11-14'),
                dict(base, data_exame='2026-11-14', categoria='ORGANISTA'),
                dict(base, data_exame='2026-11-14', municipio='JANDIRA')]
        result = exams.classify_extra_exams(rows, events)
        self.assertEqual([row['exame_extra'] for row in result], [True, False, True, True])
        self.assertTrue(all(row['resultado'] == 'APROVADO' for row in result))

    def test_old_verified_agenda_link_is_preserved_and_blank_date_not_inferred(self):
        rows = [{'data_exame': '2026-11-14', 'agenda_evento_id': 'old', 'agenda_evento_data': '2026-11-14'},
                {'data_exame': '', 'municipio': 'ITAPEVI'}]
        self.assertFalse(any(row['exame_extra'] for row in exams.classify_extra_exams(rows, [])))
