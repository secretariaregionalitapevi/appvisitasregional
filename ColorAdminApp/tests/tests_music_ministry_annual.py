"""O integrado anual segue o ciclo municipal e inclui os encontros gerais."""
from django.test import SimpleTestCase

from ColorAdminApp.modules.music_ministry_domain import history, consolidated_meeting
from ColorAdminApp.modules.music_ministry_reports import matrix_table, matrix_events
from ColorAdminApp.tests.tests_music_ministry import fixture
from ColorAdminApp.modules.music_ministry_domain import roster


class IntegratedAnnualTests(SimpleTestCase):
    def setUp(self):
        self.catalog, registry, members = fixture()
        registry[1]['cargo_ministerio'] = 'Encarregado Local'
        self.people = roster(registry, members, self.catalog)
        self.legacy = [dict(id=f'enr-{month}', titulo='Ensaio regional', tipo='ENSAIO_REGIONAL',
                            data_evento=f'2026-{month:02d}-18', status='ABERTO') for month in (1, 3, 5, 7, 9, 11)]
        self.legacy += [dict(id='tech', titulo='Reunião Técnica · 28/11/2026', tipo='REUNIAO_TECNICA',
                             data_evento='2026-11-28', status='ABERTO')]
        self.own = [dict(id='bras', titulo='Reunião do Ministério da Música - Brás',
                         tipo='REUNIAO_MINISTERIO', data_evento='2026-10-06', local='Brás', modalidade='PRESENCIAL'),
                    dict(id='general', titulo='Reunião Geral da Música (Itapevi)',
                         tipo='REUNIAO_MINISTERIO', data_evento='2026-11-28', local='Itapevi', modalidade='PRESENCIAL')]

    def annual(self, cities=()):
        result = history(self.people, self.own, [], self.legacy, [], self.catalog, {'level': 'regional'},
                         {'ano': 2026, 'municipios': cities, 'cargo': 'ENCARREGADO_LOCAL', 'visao': 'anual'})
        result['filters'] = {'cargo': 'ENCARREGADO_LOCAL', 'visao': 'anual'}
        return result

    def test_itapevi_has_three_rehearsals_and_two_general_meetings(self):
        result = self.annual(['ITAPEVI'])
        self.assertEqual([event['date'] for event in result['event_options']],
                         ['2026-01-18', '2026-05-18', '2026-09-18', '2026-10-06', '2026-11-28'])
        self.assertEqual(len(result['rows']), 1)
        self.assertEqual(result['rows'][0]['verified'], 0)
        self.assertEqual(result['event_options'][-1]['titulo'], 'Reunião Geral da Música')

    def test_general_meetings_appear_for_every_city_without_false_absences(self):
        for city, months in [('ITAPEVI', ['01', '05', '09']), ('COTIA', ['03', '07', '11'])]:
            result = self.annual([city])
            dates = [event['date'] for event in result['event_options']]
            self.assertEqual([event['date'][5:7] for event in result['event_options']
                              if event['tipo'] == 'ENSAIO_REGIONAL'], months)
            self.assertIn('2026-10-06', dates)
            self.assertIn('2026-11-28', dates)
            self.assertTrue(all(cell['situacao'] == 'SEM_DADOS' for cell in result['rows'][0]['cells']))

    def test_regional_matrix_does_not_mark_other_circuit_as_absent(self):
        result = self.annual()
        headers, rows = matrix_table(result, matrix_events(result))
        self.assertEqual(headers[-3:], ['Pres.', 'Conf.', '% presença'])
        self.assertTrue(all(row[3:-3].count('Não se aplica') == 3 for row in rows))
        self.assertTrue(all(row[-3:] == [0, 0, '—'] for row in rows))

    def test_dated_title_is_consolidated_without_combining_other_meetings(self):
        self.assertIsNotNone(consolidated_meeting(self.legacy, self.own))
        self.legacy[-1]['titulo'] = 'Reunião Técnica Regional · 28/11/2026'
        self.assertIsNone(consolidated_meeting(self.legacy, self.own))

    def test_percentage_excludes_pending_and_non_applicable_events(self):
        result = self.annual(['ITAPEVI'])
        for cell, state in zip(result['rows'][0]['cells'],
                               ['PRESENTE', 'SEM_REGISTRO', 'JUSTIFICOU', 'SEM_DADOS', 'NAO_APLICA']):
            cell['situacao'] = state
        self.assertEqual(matrix_table(result, matrix_events(result))[1][0][-3:], [1, 3, '33%'])

    def test_individual_rehearsal_remains_accessible_outside_annual_circuit(self):
        result = history(self.people, [], [], self.legacy, [], self.catalog, {'level': 'regional'},
                         {'ano': 2026, 'municipios': ['ITAPEVI'], 'cargo': 'ENCARREGADO_LOCAL',
                          'evento': 'legado:enr-3', 'visao': 'anual'})
        self.assertEqual(result['rows'][0]['cells'][0]['event_id'], 'legado:enr-3')

    def test_confirmed_role_period_overrides_presence_as_secretary(self):
        person = next(person for person in self.people if person['municipio'] == 'ITAPEVI')
        record = dict(id='secretary-presence', evento_id='enr-1', local_id='itapevi',
                      sam_pessoa_id='1', nome=person['nome'], cargo='SECRETÁRIO DA MÚSICA',
                      comum_informada=person['comum'], municipio_informado='ITAPEVI', situacao='PRESENTE')
        review = dict(event_id='enr-1', person_key=person['key'], nome=person['nome'],
                      comum=person['comum'], municipio='ITAPEVI', roles=['ENCARREGADO_LOCAL'],
                      situacao='NAO_APLICA', observacoes='Secretário; ainda não exercia o cargo de encarregado.', version=1)
        result = history(self.people, [], [], self.legacy[:1], [record], self.catalog,
                         {'level': 'regional'}, {'ano': 2026, 'cargo': 'ENCARREGADO_LOCAL', 'visao': 'anual'}, [review])
        row = next(row for row in result['rows'] if row['key'] == person['key'])
        self.assertEqual(row['cells'][0]['situacao'], 'NAO_APLICA')
        self.assertEqual(row['cells'][0]['source_records'][0]['cargo'], 'SECRETÁRIO DA MÚSICA')
        self.assertEqual((row['present'], row['verified']), (0, 0))

    def test_confirmed_conductor_absence_is_not_replaced_by_musician_presence(self):
        person = next(person for person in self.people if person['municipio'] == 'ITAPEVI')
        record = dict(id='musician-presence', evento_id='enr-1', local_id='itapevi',
                      sam_pessoa_id='1', nome=person['nome'], cargo='MÚSICO',
                      comum_informada=person['comum'], municipio_informado='ITAPEVI', situacao='PRESENTE')
        review = dict(event_id='enr-1', person_key=person['key'], nome=person['nome'],
                      comum=person['comum'], municipio='ITAPEVI', roles=['ENCARREGADO_LOCAL'],
                      situacao='SEM_REGISTRO', observacoes='Não participou como encarregado.', version=1)
        result = history(self.people, [], [], self.legacy[:1], [record], self.catalog,
                         {'level': 'regional'}, {'ano': 2026, 'cargo': 'ENCARREGADO_LOCAL', 'visao': 'anual'}, [review])
        row = next(row for row in result['rows'] if row['key'] == person['key'])
        self.assertEqual(row['cells'][0]['situacao'], 'SEM_REGISTRO')
        self.assertEqual((row['present'], row['verified']), (0, 1))
        record['cargo'] = 'ENCARREGADO LOCAL'
        result = history(self.people, [], [], self.legacy[:1], [record], self.catalog,
                         {'level': 'regional'}, {'ano': 2026, 'cargo': 'ENCARREGADO_LOCAL'}, [review])
        row = next(row for row in result['rows'] if row['key'] == person['key'])
        self.assertEqual(row['cells'][0]['situacao'], 'PRESENTE')
