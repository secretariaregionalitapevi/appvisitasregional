import hashlib
import io
import json
from datetime import datetime
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from openpyxl import load_workbook
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

from ColorAdminApp.modules import darpe_registration as module
from ColorAdminApp.modules.darpe_registration_domain import combine, matches, process_state, summarize, legacy_sam_roles
from ColorAdminApp.modules.darpe_registration_exports import build_excel, build_pdf
from ColorAdminApp.tests.tests_darpe_inscricoes import request

ID = '10000000-0000-4000-8000-000000000001'
DOC = '20000000-0000-4000-8000-000000000001'
TARGET = {'id': ID, 'cidade': 'ITAPEVI', 'comum': 'BR-21-0001 - CENTRAL', 'nome_completo': 'Pessoa teste'}


def pdf_bytes():
    output = io.BytesIO()
    doc = Canvas(output)
    doc.drawString(30, 760, 'Ficha de teste assinada')
    doc.save()
    return output.getvalue()


class RegistrationRulesTests(SimpleTestCase):
    def test_legacy_instruments_share_roles_with_new_submissions(self):
        violin = {**TARGET, 'id': 'legacy', 'darpe_musico_organista': True, 'instrumento_oficializado': 'Violino'}
        organ = {**violin, 'id': 'organ', 'instrumento_oficializado': 'Órgão'}
        rows = combine([], [violin, organ])
        self.assertEqual(rows[0]['funcoes'], ['musico'])
        self.assertEqual(rows[1]['funcoes'], ['organista'])
        self.assertTrue(matches(rows[0], {'funcao': 'musico'}))
        self.assertFalse(matches(rows[0], {'funcao': 'organista'}))

    def test_new_and_old_identity_is_unified_without_merging_conflicting_cpfs(self):
        legacy = {**TARGET, 'id': 'legacy', 'cpf': '52998224725'}
        submission = {**TARGET, 'cpf': '52998224725', 'dados': {'darpe_musico': True}}
        rows = combine([submission], [legacy])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['cadastro_id'], 'legacy')
        self.assertEqual(len(combine([submission], [{**legacy, 'cpf': '11144477735'}])), 2)
        self.assertEqual(len(combine([submission], [{**legacy, 'cidade': 'COTIA'}])), 2)

    def test_sam_uses_exact_full_name_and_common_and_does_not_guess_ambiguous_roles(self):
        row = {**TARGET, 'comum_congregacao': TARGET['comum'], 'darpe_musico_organista': True}
        source = {'nome_aluno': TARGET['nome_completo'], 'comum_congregacao': TARGET['comum'], 'instrumento': 'Órgão'}
        self.assertTrue(legacy_sam_roles([row], [source])[0]['darpe_organista'])
        self.assertNotIn('darpe_organista', legacy_sam_roles([row], [{**source, 'comum_congregacao': 'BR-21-0002'}])[0])
        self.assertNotIn('darpe_organista', legacy_sam_roles([row], [source, {**source, 'instrumento': 'Violino'}])[0])

    def test_deleted_records_are_not_exposed(self):
        self.assertEqual(combine([{**TARGET, 'deleted_at': '2026-11-30'}], []), [])

    def test_navigation_preserves_legacy_and_additional_roles_without_guessing(self):
        rows = combine([], [{**TARGET, 'darpe_musico_organista': True, 'darpe_atendente': True}])
        self.assertEqual(rows[0]['funcoes'], [])
        self.assertEqual(rows[0]['cargos'], ['atendente', 'nao_informado'])
        rows = combine([], [{**TARGET, 'darpe_musico_organista': True, 'darpe_musico': True}])
        self.assertEqual(rows[0]['cargos'], ['musico'])
        self.assertEqual(combine([], [TARGET])[0]['cargos'], [])

    def test_receipt_and_file_without_verification_never_count_as_concluded(self):
        for row in [{'status': 'RECEBIDA'}, {'documento_id': DOC}, {'inscricao_status': 'CONCLUIDO'},
                    {'inscricao_status': 'CONCLUIDO', 'documento_id': DOC}]:
            self.assertNotEqual(process_state(row), 'CONCLUIDO')

    def test_linked_official_registration_is_counted_only_once(self):
        submissions = [{**TARGET, 'cadastro_id': 'existing', 'inscricao_status': 'CONCLUIDO', 'documento_id': DOC,
                        'concluido_at': '2026-11-27T12:00:00Z', 'dados': {'darpe_musico': True}, 'pdf_status': 'READY'}]
        official = [{'id': 'existing', 'cidade': 'ITAPEVI', 'nome_completo': 'Pessoa teste'}]
        rows = combine(submissions, official)
        groups, totals = summarize(rows)
        self.assertEqual(len(rows), 1)
        self.assertEqual(totals['concluidos'], 1)
        self.assertEqual(totals['musico'], 1)
        self.assertEqual(totals['fichas'], 1)

    def test_filters_preserve_territory_role_state_and_sao_paulo_date(self):
        row = combine([{**TARGET, 'created_at': '2027-01-01T01:00:00Z', 'dados': {'darpe_organista': True}}], [])[0]
        self.assertTrue(matches(row, {'ano': '2026', 'mes': '12', 'funcao': 'organista', 'busca': 'pessoa'}))
        self.assertFalse(matches(row, {'municipio': 'COTIA'}))
        self.assertFalse(matches(row, {'situacao': 'CONCLUIDO'}))


class SignedDocumentApiTests(SimpleTestCase):
    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_read')
    def test_management_detail_is_scoped_and_does_not_expose_private_pdf_session(self, read, access):
        read.return_value = {**TARGET, 'management_revision': 3, 'owner_session': 'private-session',
                             'pdf_path': 'private-file', 'instrumento_oficializado': 'Órgão', 'darpe_musico_organista': True}
        response = module.management_detail(request(staff=True, method='get'), 'cadastro', ID)
        self.assertEqual(response.status_code, 200)
        body = json.loads(response.content)
        self.assertTrue(body['data']['darpe_organista'])
        self.assertEqual(body['revision'], 3)
        self.assertNotIn('owner_session', body['data'])
        read.return_value = {**TARGET, 'cidade': 'COTIA'}
        self.assertEqual(module.management_detail(request(staff=True, method='get'), 'cadastro', ID).status_code, 404)

    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_target')
    @patch.object(module, '_rpc')
    def test_management_write_binds_actor_revision_and_rejects_mass_assignment(self, rpc, target, access):
        target.return_value = {**TARGET, 'cpf': '52998224725', 'management_revision': 3}
        rpc.return_value = module.JsonResponse({'ok': True})
        response = module.management_write(request({'action': 'editar', 'revision': 3,
            'changes': {'nome_completo': 'Pessoa atualizada', 'darpe_musico': False, 'darpe_organista': True}}, staff=True), 'cadastro', ID)
        self.assertEqual(response.status_code, 200)
        name, body = rpc.call_args.args
        self.assertEqual(name, 'darpe_gerir_processo')
        self.assertEqual(body['p_actor'], 'user-1')
        self.assertEqual(body['p_revision'], 3)
        self.assertEqual(body['p_scope']['municipio'], 'ITAPEVI')
        for changes in [{'status': 'ATIVO'}, {'cidade': 'COTIA'}, {'management_revision': 20},
                        {'darpe_musico': True, 'darpe_organista': True}, {'darpe_musico': 'sim'}]:
            rpc.reset_mock()
            response = module.management_write(request({'action': 'editar', 'revision': 3, 'changes': changes}, staff=True), 'cadastro', ID)
            self.assertEqual(response.status_code, 400)
            rpc.assert_not_called()

    @patch.object(module, 'can_access_module', return_value=False)
    @patch.object(module, '_read')
    def test_management_requires_module_permission_before_reading(self, read, access):
        self.assertEqual(module.management_detail(request(staff=True, method='get'), 'cadastro', ID).status_code, 403)
        self.assertEqual(module.management_write(request({'action': 'excluir', 'revision': 0}, staff=True), 'cadastro', ID).status_code, 403)
        read.assert_not_called()

    @patch('ColorAdminApp.modules.darpe.can_access_module', return_value=True)
    @patch('ColorAdminApp.modules.darpe.requests.post')
    def test_new_manual_registration_is_a_draft_until_signed_document_is_verified(self, post, access):
        from ColorAdminApp.modules.darpe import api_resource
        post.return_value = Mock(status_code=201, json=lambda: [{'id': ID}])
        req = request({'nome_completo': 'Pessoa teste', 'comum_congregacao': TARGET['comum'],
                       'cidade': 'ITAPEVI', 'status': 'ATIVO'}, staff=True)
        self.assertEqual(api_resource(req, 'cadastros').status_code, 201)
        self.assertEqual(post.call_args.kwargs['json']['status'], 'INATIVO')
        self.assertTrue(post.call_args.kwargs['json']['cadastro_pendente_ativacao'])

    @patch.object(module, 'can_access_module', return_value=False)
    @patch.object(module.requests, 'get')
    @patch.object(module.requests, 'post')
    def test_all_mutations_require_darpe_access_before_database(self, post, get, access):
        req = request(staff=True)
        self.assertEqual(module.upload_scan(req, 'inscricao', ID).status_code, 403)
        self.assertEqual(module.conclude(req, 'inscricao', ID).status_code, 403)
        post.assert_not_called()
        get.assert_not_called()

    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_read', return_value={**TARGET, 'cidade': 'COTIA'})
    @patch.object(module.requests, 'post')
    def test_cross_municipality_cannot_upload_or_complete(self, post, read, access):
        self.assertEqual(module.upload_scan(request(staff=True), 'inscricao', ID).status_code, 404)
        self.assertEqual(module.conclude(request({'assinaturas_conferidas': True}, staff=True), 'inscricao', ID).status_code, 404)
        post.assert_not_called()

    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_read', return_value=TARGET)
    @patch.object(module.requests, 'post')
    def test_no_file_or_confirmation_never_calls_completion_rpc(self, post, read, access):
        self.assertEqual(module.conclude(request({'assinaturas_conferidas': True}, staff=True), 'inscricao', ID).status_code, 400)
        read.return_value = {**TARGET, 'documento_id': DOC}
        self.assertEqual(module.conclude(request({'assinaturas_conferidas': 'true'}, staff=True), 'inscricao', ID).status_code, 400)
        post.assert_not_called()

    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_read', return_value={**TARGET, 'documento_id': DOC})
    @patch.object(module.requests, 'post')
    def test_completion_uses_locked_rpc_with_actor_scope_and_server_document(self, post, read, access):
        post.return_value = Mock(status_code=200, json=lambda: {'inscricao_status': 'CONCLUIDO'})
        result = module.conclude(request({'assinaturas_conferidas': True, 'documento_id': 'forged'}, staff=True), 'inscricao', ID)
        self.assertEqual(result.status_code, 200)
        self.assertIn('rpc/darpe_concluir_inscricao', post.call_args.args[0])
        data = post.call_args.kwargs['json']
        self.assertEqual(data['p_documento'], DOC)
        self.assertEqual(data['p_scope']['municipio'], 'ITAPEVI')
        self.assertEqual(data['p_actor'], 'user-1')

    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_read', return_value=TARGET)
    @patch.object(module.requests, 'post')
    def test_upload_stores_validated_file_then_records_receipt_without_concluding(self, post, read, access):
        data = pdf_bytes()
        req = request(staff=True)
        req.FILES['arquivo'] = SimpleUploadedFile('ficha.pdf', data, 'application/pdf')
        post.side_effect = [Mock(status_code=200), Mock(status_code=200, json=lambda: {'documento_id': DOC, 'inscricao_status': 'DOCUMENTO_RECEBIDO'})]
        result = module.upload_scan(req, 'inscricao', ID)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(post.call_count, 2)
        self.assertIn('/storage/v1/object/darpe-fichas-assinadas/', post.call_args_list[0].args[0])
        receipt = post.call_args_list[1]
        self.assertIn('rpc/darpe_receber_ficha_assinada', receipt.args[0])
        self.assertEqual(receipt.kwargs['json']['p_documento']['sha256'], hashlib.sha256(data).hexdigest())

    def test_invalid_pdf_and_mismatched_image_are_rejected(self):
        for name, data in [('fake.pdf', b'not a PDF'), ('fake.png', b'not an image'), ('scan.exe', b'file')]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                module.validate_scan(SimpleUploadedFile(name, data))

    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_target', return_value=None)
    @patch.object(module, '_read', return_value={'inscricao_id': ID})
    @patch.object(module.requests, 'get')
    def test_download_rechecks_target_scope_before_storage(self, get, read, target, access):
        self.assertEqual(module.scan_document(request(staff=True, method='get'), DOC).status_code, 403)
        get.assert_not_called()

    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_read_all_rows')
    def test_dashboard_filters_rows_on_server_and_does_not_expose_personal_payloads(self, read, access):
        read.side_effect = [[{**TARGET, 'dados': {'cpf': 'private', 'darpe_musico': True}},
                             {**TARGET, 'id': 'outside', 'cidade': 'COTIA', 'dados': {}}], []]
        result = module.dashboard(request(staff=True, method='get'))
        data = json.loads(result.content)
        self.assertEqual([row['id'] for row in data['items']], [ID])
        self.assertNotIn('dados', data['items'][0])
        self.assertEqual(data['totals']['fichas'], 1)


class RegistrationExportTests(SimpleTestCase):
    def test_pdf_and_excel_follow_canonical_identity_and_date_format(self):
        row = combine([{**TARGET, 'dados': {'darpe_musico': True}, 'inscricao_status': 'CONCLUIDO',
                        'documento_id': DOC, 'concluido_at': '2026-11-27T12:30:00Z'}], [])[0]
        now = datetime(2026, 11, 27, 10, 0, tzinfo=ZoneInfo('America/Sao_Paulo'))
        pdf = PdfReader(io.BytesIO(build_pdf([row], 'ITAPEVI', 'Secretário teste', now)))
        text = ' '.join(' '.join(page.extract_text().split()) for page in pdf.pages)
        for value in ['CONGREGAÇÃO CRISTÃ NO BRASIL', 'Regional Itapevi - São Paulo', 'Secretaria Regional da Música',
                      'Impresso por:', 'Secretário teste', '27/11/2026 09:30', 'Cadastro concluído']:
            self.assertIn(value, text)
        self.assertEqual(len(pdf.pages), 1)
        book = load_workbook(io.BytesIO(build_excel([row], 'ITAPEVI', 'Secretário teste', now)))
        sheet = book.active
        self.assertEqual(sheet['A1'].value, 'CONGREGAÇÃO CRISTÃ NO BRASIL')
        self.assertIn('Secretaria Regional da Música', str(sheet['A5'].value))
        self.assertEqual(sheet.freeze_panes, 'A7')
        self.assertEqual(sheet['G7'].value, '27/11/2026 09:30')
        self.assertEqual(sheet.page_setup.fitToWidth, 1)
