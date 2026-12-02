import json
from unittest.mock import Mock, patch

import requests
from django.test import SimpleTestCase, RequestFactory

from ColorAdminApp.modules import music_ministry as api
from ColorAdminApp.modules.music_ministry_domain import history, REMOVAL_NOTE
from ColorAdminApp.modules.music_ministry_removals import withdraw_participants
from ColorAdminApp.tests.tests_music_ministry import source_data


class AllParticipantActionsTests(SimpleTestCase):
    def setUp(self):
        self.sources = source_data()
        self.event = dict(id='meeting', titulo='Reunião', tipo='REUNIAO_TECNICA', data_evento='2026-11-28')
        self.sources['legacy_events'] = [self.event]
        self.people = api._people(self.sources)
        self.person = next(p for p in self.people if p['nome'] == 'José Silva')
        self.sources['legacy_records'] = [dict(id='other', evento_id='meeting', nome='Outro',
            comum_informada=self.person['comum'], municipio_informado='ITAPEVI', situacao='PRESENTE')]

    def current(self):
        s = self.sources
        return history(self.people, s['events'], s['entries'], s['legacy_events'], s['legacy_records'],
            s['catalog'], {'level': 'regional'}, {'ano': 2026, 'cadastro_completo': True}, s['legacy_reviews'])

    def test_calculated_absence_has_all_actions_and_can_be_withdrawn_without_exclusion_migration(self):
        row = next(row for row in self.current()['rows'] if row['key'] == self.person['key'])
        self.assertEqual(row['cells'][0]['situacao'], 'SEM_REGISTRO')
        self.assertTrue(row['cells'][0]['editable'])
        self.assertTrue(row['cells'][0]['can_exclude'])
        request = RequestFactory().post('/', json.dumps({'event_id': 'legado:meeting',
            'person_keys': [self.person['key']]}), content_type='application/json')
        request.session = {'user_id': 'operator', 'user_profile': {'full_name': 'Operador'}}
        with patch.object(api.music_events, '_allowed', return_value=True), \
             patch.object(api, 'user_scope', return_value={'level': 'regional'}), \
             patch.object(api, '_sources', return_value=self.sources), \
             patch.object(api.music_events, '_read', return_value=[self.event]), \
             patch.object(api, '_rpc', return_value={}) as rpc:
            result = api.api_manage(request, 'excluir')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(json.loads(result.content), {'excluded': 1, 'failed': []})
        self.assertEqual(rpc.call_args.args[0], 'musica_ministerio_conferir_legado')
        person = rpc.call_args.args[1]['p_pessoa']
        self.assertEqual(person['situacao'], 'NAO_APLICA')
        self.assertTrue(person['observacoes'].startswith(REMOVAL_NOTE))
        self.assertEqual(rpc.call_args.args[1]['p_version'], 0)

    def test_withdrawal_overrides_nominal_presence_only_in_selected_meeting(self):
        self.sources['legacy_events'].append({**self.event, 'id': 'previous', 'data_evento': '2026-10-06'})
        records = [dict(id=event['id'], evento_id=event['id'], sam_pessoa_id='1', nome='José Silva',
            cargo='Encarregado Local', comum_informada=self.person['comum'], municipio_informado='ITAPEVI',
            situacao='PRESENTE') for event in self.sources['legacy_events']]
        self.sources['legacy_records'] = records
        self.sources['legacy_reviews'] = [dict(event_id='meeting', person_key=self.person['key'], nome='José Silva',
            comum=self.person['comum'], municipio='ITAPEVI', roles=['ENCARREGADO_LOCAL'],
            situacao='NAO_APLICA', observacoes=REMOVAL_NOTE, version=1)]
        row = next(row for row in self.current()['rows'] if row['key'] == self.person['key'])
        self.assertEqual([cell['event_id'] for cell in row['cells']], ['legado:previous'])
        self.assertEqual(len(records), 2)

    def test_public_justification_does_not_restore_withdrawn_participant(self):
        from ColorAdminApp.modules.music_justification_portal import merge_ministry_entries
        existing = dict(event_id='meeting', person_key=self.person['key'], nome=self.person['nome'],
            comum=self.person['comum'], situacao='NAO_APLICA', observacoes=REMOVAL_NOTE)
        projected = {**existing, 'situacao': 'JUSTIFICOU', 'observacoes': 'Trabalho'}
        result = merge_ministry_entries([existing], [projected], self.people)
        self.assertEqual(result, [existing])

    def test_partial_failure_is_returned_by_name_and_keeps_version_checks(self):
        row = {'key': 'sam:1', 'nome': 'Pessoa 1', 'comum': 'Comum', 'municipio': 'ITAPEVI', 'roles': ['ENCARREGADO_LOCAL']}
        cell = {'version': 7, 'observacoes': 'Motivo original'}
        def rpc(name, payload):
            if payload['p_pessoa']['person_key'] == 'sam:2':
                raise requests.ConnectionError()
            self.assertEqual(payload['p_version'], 7)
        result = withdraw_participants([(row, cell), ({**row, 'key': 'sam:2', 'nome': 'Pessoa 2'}, cell)],
                                       'meeting', True, rpc, 'operator', 'Operador')
        self.assertEqual(result, {'excluded': 1, 'failed': ['Pessoa 2']})
