import json
from io import BytesIO
from unittest.mock import Mock, patch
from uuid import UUID

from django.core import signing
from django.test import Client, RequestFactory, SimpleTestCase, override_settings
from pypdf import PdfReader

from ColorAdminApp.modules import darpe_inscricoes as module
from ColorAdminApp.modules.darpe_inscricoes_pdf import build_pdf

COMMONS = [{'comum': 'BR-21-0001 - CENTRAL', 'cidade': 'ITAPEVI'},
           {'comum': 'BR-21-0002 - CENTRAL', 'cidade': 'COTIA'}]
IDENTIFIER = 'b302a31e-1576-42ec-bff4-5eb9129aa2ca'


def payload():
    result = {key: 'Informado' for key, _, _, _ in module.FIELDS}
    result.update(nome_completo='João da Silva', cpf='52998224725', rg='123456789',
                  nivel_sam='Oficializado', instrumento_oficializado='Violino - Dó',
                  data_nascimento='1980-05-02', data_batismo='2000-06-03',
                  declaracao_data='2026-01-02', declaracao_local='Itapevi',
                  sexo='Masculino', estado_civil='Casado(a)',
                  cidade='ITAPEVI', cidade_endereco='Itapevi', uf='SP', cep='06653000',
                  ddd='11', telefone='912345678', whatsapp_secretario='11912345678',
                  funcao='musico', comum_congregacao=COMMONS[0]['comum'],
                  consentimento=True, voluntariado=True,
                  token=signing.dumps(IDENTIFIER, salt='darpe-inscricao'))
    return result


class Session(dict):
    session_key = 'inscricao-test'


def request(data=None, *, staff=False, method='post'):
    factory = RequestFactory()
    req = factory.get('/') if method == 'get' else factory.post('/', json.dumps(data or {}), content_type='application/json')
    req.session = Session()
    if staff:
        req.session.update(authenticated=True, user_id='user-1', user_profile={
            'user_id': 'user-1', 'role_id': 3, 'sector': 'D.A.R.P.E',
            'access_level': 'municipal', 'municipio': 'ITAPEVI', 'full_name': 'Secretário DARPE'})
    return req


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class DarpeRegistrationTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_validation_ignores_administrative_fields_and_keeps_residence_separate(self):
        data = payload()
        data.update(status='ATIVO', created_by_user_id='admin', cidade_endereco='São Paulo')
        normalized = module.normalize(data, COMMONS)
        self.assertNotIn('status', normalized)
        self.assertNotIn('created_by_user_id', normalized)
        self.assertEqual(normalized['cidade'], 'ITAPEVI')
        self.assertEqual(normalized['cidade_endereco'], 'São Paulo')
        self.assertEqual(normalized['instrumento_oficializado'], 'VIOLINO - DÓ')

    def test_invalid_identity_dates_roles_and_consent_are_rejected(self):
        for changes in [{'cpf': '11111111111'}, {'cpf': '52998224724'}, {'funcao': 'admin'},
                        {'consentimento': 'true'}, {'voluntariado': False},
                        {'cidade': 'COTIA'}, {'comum_congregacao': 'Comum inventada'},
                        {'data_batismo': '1970-01-01'}, {'data_nascimento': '2100-01-01'},
                        {'uf': 'ZZ'}, {'whatsapp_secretario': '123'}, {'nome_completo': ['Pessoa']},
                        {'data_nascimento': '31/02/2000'}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                module.normalize({**payload(), **changes}, COMMONS)

    def test_functions_preserve_model_checkboxes_and_primary_role(self):
        result = module.normalize({**payload(), 'darpe_atendente': True, 'darpe_encarregado': True}, COMMONS)
        self.assertTrue(result['darpe_musico'])
        self.assertTrue(result['darpe_atendente'])
        self.assertTrue(result['darpe_encarregado'])
        self.assertFalse(result['darpe_organista'])
        with self.assertRaises(ValueError):
            module.normalize({**payload(), 'darpe_organista': True}, COMMONS)

    @patch.object(module, '_commons', return_value=COMMONS)
    @patch.object(module.requests, 'post')
    def test_submit_is_pending_idempotent_and_pdf_is_session_owned(self, post, _commons):
        post.return_value = Mock(status_code=201)
        req = request(payload())
        result = module.submit(req)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(post.call_args.kwargs['json']['status'], 'PENDENTE')
        self.assertIn(IDENTIFIER, req.session['darpe_inscricoes'])
        repeated = module.submit(req)
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(module.document(request(method='get'), UUID(IDENTIFIER), public=True).status_code, 404)

    @patch.object(module, '_commons', return_value=COMMONS)
    @patch.object(module.requests, 'post')
    def test_forged_token_and_invalid_json_never_write(self, post, _commons):
        self.assertEqual(module.submit(request({**payload(), 'token': 'forged'})).status_code, 400)
        self.assertEqual(module.submit(request([])).status_code, 400)
        post.assert_not_called()

    @patch.object(module, '_commons', return_value=COMMONS)
    @patch.object(module.requests, 'get')
    @patch.object(module.requests, 'post')
    def test_conflict_cannot_reveal_or_claim_another_submission(self, post, get, _commons):
        post.return_value = Mock(status_code=409)
        get.return_value = Mock(json=lambda: [])
        req = request(payload())
        self.assertEqual(module.submit(req).status_code, 409)
        self.assertNotIn('darpe_inscricoes', req.session)

    @patch.object(module, '_commons', return_value=COMMONS)
    @patch('ColorAdminApp.modules.darpe_sam.read_sam_sources')
    def test_sam_returns_only_level_and_instrument_for_exact_name_and_common(self, sources, _commons):
        sources.return_value = [{'source_name': 'João da Silva', 'source_common': COMMONS[0]['comum'],
                                 'source_payload': {'city': 'ITAPEVI', 'cpf': 'private'},
                                 'source_level': 'Oficializado', 'source_instrument': 'Violino'}]
        result = json.loads(module.sam_lookup(request(payload())).content)
        self.assertEqual(result, {'found': True, 'nivel_sam': 'Oficializado', 'instrumento_oficializado': 'Violino'})
        self.assertFalse(json.loads(module.sam_lookup(request({**payload(), 'nome_completo': 'João Silva'})).content)['found'])

    @patch.object(module, 'can_access_module', return_value=False)
    @patch.object(module.requests, 'get')
    def test_management_denies_unauthorized_before_database(self, get, _allowed):
        self.assertEqual(module.manage_api(request(method='get')).status_code, 403)
        self.assertEqual(module.document(request(method='get'), UUID(IDENTIFIER)).status_code, 403)
        get.assert_not_called()

    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_read')
    @patch.object(module.requests, 'patch')
    def test_cross_municipality_review_denied(self, update, read, _allowed):
        read.return_value = {'cidade': 'COTIA', 'comum': COMMONS[1]['comum']}
        self.assertEqual(module.manage_api(request({'status': 'RECEBIDA'}, staff=True), UUID(IDENTIFIER)).status_code, 400)
        update.assert_not_called()

    @patch.object(module, 'can_access_module', return_value=True)
    @patch.object(module, '_read')
    @patch.object(module.requests, 'patch')
    def test_legacy_receipt_cannot_bypass_signed_document_conclusion(self, update, read, _allowed):
        read.return_value = {'cidade': 'ITAPEVI', 'comum': COMMONS[0]['comum']}
        update.return_value = Mock(json=lambda: [{'id': IDENTIFIER}])
        req = request({'status': 'RECEBIDA'}, staff=True)
        self.assertEqual(module.manage_api(req, UUID(IDENTIFIER)).status_code, 400)
        update.assert_not_called()

    @patch.object(module, 'can_access_module', return_value=True)
    @patch('ColorAdminApp.modules.darpe._read_all_rows')
    def test_list_never_returns_other_municipality(self, read, _allowed):
        read.return_value = [{'id': '1', 'cidade': 'ITAPEVI', 'comum': COMMONS[0]['comum'], 'created_at': '2026-01-01'},
                             {'id': '2', 'cidade': 'COTIA', 'comum': COMMONS[1]['comum'], 'created_at': '2026-01-01'}]
        result = module.manage_api(request(staff=True, method='get'))
        self.assertEqual([r['id'] for r in json.loads(result.content)['items']], ['1'])

    def test_public_page_access_csrf_and_management_route_remain_distinct(self):
        client = Client(enforce_csrf_checks=True)
        response = client.get('/darpe/inscricao/')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], 'http://127.0.0.1:3011/ficha_darpe/')
        self.assertEqual(client.post('/darpe/inscricao/api/enviar/', '{}', content_type='application/json').status_code, 403)
        self.assertEqual(client.get('/darpe/inscricoes/').status_code, 302)

    def test_pdf_has_model_fields_institutional_identity_dates_and_signatures(self):
        data = module.normalize(payload(), COMMONS)
        pdf = build_pdf({'dados': data, 'cidade': 'ITAPEVI', 'nome_completo': data['nome_completo']}, 'Secretário teste')
        reader = PdfReader(BytesIO(pdf))
        self.assertEqual(len(reader.pages), 1)
        text = ' '.join(' '.join(page.extract_text().split()) for page in reader.pages)
        self.assertEqual(reader.metadata.title, 'PEDIDO DE INSCRIÇÃO NO D.A.R.P.E')
        for value in ['REGIONAL ITAPEVI', 'Identificação', 'JANEIRO', 'Ancião', 'Cooperador oficial', 'Encarregado regional',
                      'Encarregado local', 'Assinatura do voluntário', 'livre e espontânea vontade',
                      'FORMULÁRIO DARPE']:
            self.assertIn(value, text)
        self.assertNotIn('2026-01-02', text)
        for extra in ['Impresso por:', 'Secretário teste', 'Secretaria Regional da Música', 'WhatsApp do secretário DARPE']:
            self.assertNotIn(extra, text)

    def test_approved_fonts_uppercase_and_handwritten_volunteer_area(self):
        data = module.normalize({**payload(), 'bairro': 'Alphaville Industrial'}, COMMONS)
        reader = PdfReader(BytesIO(build_pdf({'dados': data, 'cidade': 'ITAPEVI'})))
        page = reader.pages[0]
        height = float(page.mediabox.height)
        handwritten = []
        name_fonts = []
        def visit(text, cm, tm, font, size):
            if 484 <= height - tm[5] <= 583:
                handwritten.append(text)
            if data['nome_completo'].upper() in text:
                name_fonts.append((str((font or {}).get('/BaseFont')), size))
        text = page.extract_text(visitor_text=visit)
        self.assertIn('JOÃO DA SILVA', text)
        self.assertIn('ALPHAVILLE INDUSTRIAL', text)
        self.assertIn('SÃO PAULO', text)
        self.assertIn('91234-5678', text)
        self.assertTrue(any('Arial-BoldMT' in name and size == 12 for name, size in name_fonts))
        manual = ''.join(handwritten).upper()
        self.assertNotIn('JOÃO DA SILVA', manual)
        self.assertNotIn('ITAPEVI', manual)
        self.assertNotIn('JANEIRO', manual)
        self.assertNotIn('2026', manual)
