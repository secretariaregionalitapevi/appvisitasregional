import json
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from ColorAdminApp.modules.music_events_review_store import (
    missing_person_column, save_grouped_review, ministry_reviews, merge_reviews, legacy_ministry_entries)
from ColorAdminApp.modules.music_events_justifications import pack_metadata, metadata, individual_items


class EventReviewStoreTests(SimpleTestCase):
    def row(self):
        return dict(id='review', evento_id='event', comum_chave='BR-22-1', comum_nome='Central',
            municipio='ITAPEVI', situacao='JUSTIFICOU', local_id=None, updated_at='2026-12-02T10:00:00Z',
            observacoes=pack_metadata({'pessoas': [
                {'nome': 'Pessoa A', 'motivo': 'Trabalho', 'situacao': 'JUSTIFICOU'},
                {'nome': 'Pessoa B', 'motivo': '', 'situacao': 'PRESENTE', 'local_id': 'site'}]}))

    def payload(self):
        return dict(encarregado_nome='Pessoa A', municipio='ITAPEVI', comum_nome='Central',
            situacao='JUSTIFICOU', local_id=None, observacoes='Novo motivo',
            created_by_user_id='actor', created_by_name='Operador', updated_by_user_id='actor', updated_by_name='Operador')

    def test_missing_column_is_distinguished_from_other_database_errors(self):
        response = Mock(status_code=400)
        response.json.return_value = {'code': '42703', 'message': 'column encarregado_nome does not exist'}
        self.assertTrue(missing_person_column(response))
        response.json.return_value = {'code': '23505', 'message': 'duplicate key'}
        self.assertFalse(missing_person_column(response))

    @patch('ColorAdminApp.modules.music_events_review_store.requests.patch')
    def test_old_schema_updates_one_person_and_preserves_other_presence_and_authorship(self, patch_row):
        patch_row.return_value.json.return_value = [{'id': 'review'}]
        save_grouped_review('event', 'BR-22-1', self.payload(), [self.row()])
        call = patch_row.call_args.kwargs
        self.assertNotIn('encarregado_nome', call['json'])
        self.assertNotIn('created_by_user_id', call['json'])
        people = metadata(call['json']['observacoes'])['pessoas']
        self.assertEqual(people[0]['motivo'], 'Novo motivo')
        self.assertEqual(people[1]['situacao'], 'PRESENTE')
        self.assertEqual(call['json']['situacao'], 'PRESENTE')
        self.assertEqual(call['json']['local_id'], 'site')
        self.assertIn('updated_at', call['params'])

    @patch('ColorAdminApp.modules.music_events_review_store.requests.post')
    def test_old_schema_can_insert_first_person_without_new_column(self, post_row):
        post_row.return_value.json.return_value = [{'id': 'new'}]
        save_grouped_review('event', 'BR-22-1', self.payload(), [])
        payload = post_row.call_args.kwargs['json']
        self.assertNotIn('encarregado_nome', payload)
        self.assertEqual(payload['evento_id'], 'event')
        self.assertEqual(len(metadata(payload['observacoes'])['pessoas']), 1)

    def test_mixed_group_lists_justification_even_with_present_parent(self):
        row = {**self.row(), 'situacao': 'PRESENTE'}
        items = individual_items([row], 'event')
        self.assertEqual([item['nome'] for item in items], ['Pessoa A'])
        self.assertEqual(items[0]['id'], 'review:0')

    def test_tracking_reviews_are_projected_only_for_local_conductors(self):
        rows = [dict(event_id='event', person_key='sam:1', nome='Pessoa', comum='BR-22-1 - Central',
            municipio='ITAPEVI', roles=['ENCARREGADO_LOCAL'], situacao='JUSTIFICOU', observacoes='Trabalho'),
            dict(event_id='event', person_key='sam:2', nome='Outro', comum='BR-22-1 - Central',
            municipio='ITAPEVI', roles=['ANCIAO'], situacao='JUSTIFICOU', observacoes='Trabalho')]
        result = ministry_reviews([{'id': 'event'}], Mock(return_value=rows))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['encarregado_nome'], 'Pessoa')
        self.assertEqual(result[0]['situacao'], 'JUSTIFICOU')

    def test_sources_deduplicate_by_person_and_latest_review_wins(self):
        row = dict(evento_id='event', comum_chave='BR-22-1', encarregado_nome='Pessoa',
                   situacao='JUSTIFICOU', updated_at='2026-12-01')
        updated = {**row, 'situacao': 'NAO_JUSTIFICOU', 'updated_at': '2026-12-02'}
        self.assertEqual(merge_reviews([updated, row]), [updated])

    def test_event_projection_reuses_tracking_identity_and_version(self):
        previous = dict(event_id='event', person_key='sam:1', nome='Pessoa A', comum='BR-22-1',
            municipio='ITAPEVI', roles=['ENCARREGADO_LOCAL'], situacao='JUSTIFICOU',
            version=3, updated_at='2026-12-01', observacoes='Antigo')
        row = self.row()
        result = legacy_ministry_entries([row], [], [previous])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['version'], 3)
        self.assertEqual(result[0]['observacoes'], 'Trabalho')

    def test_excluded_group_member_does_not_restore_old_tracking_justification(self):
        previous = dict(event_id='event', person_key='sam:1', nome='Pessoa A', comum='BR-22-1',
            municipio='ITAPEVI', roles=['ENCARREGADO_LOCAL'], situacao='JUSTIFICOU',
            version=3, updated_at='2026-12-01', observacoes='Antigo')
        row = self.row()
        info = metadata(row['observacoes'])
        info['pessoas'][0]['excluida'] = True
        row['observacoes'] = pack_metadata(info)
        self.assertEqual(legacy_ministry_entries([row], [], [previous])[0]['situacao'], 'SEM_REGISTRO')
