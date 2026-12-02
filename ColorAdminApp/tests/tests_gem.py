import json
from datetime import date
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from openpyxl import load_workbook

from ColorAdminApp.gem import (
    INSTRUMENT_OPTIONS, LEVEL_OPTIONS, MINISTRY_OPTIONS, TONALITY_OPTIONS, _build_timeline, _fetch_last_activity_dates, _milestones, _operational_activity, _program_progress, _update_students_cache, academic_status,
    advancement_permission, api_student_detail, api_student_record, api_students, api_students_report, api_summary, export_students_excel, is_graduated, operational_status_from_days, ordered_instrument_options, _report_rows,
)


def request_with_profile(path, profile, params=None):
    request = RequestFactory().get(path, data=params or {})
    request.session = {"authenticated": True, "user_profile": profile}
    return request


@override_settings(SUPABASE_URL="https://db.example", SUPABASE_SERVICE_ROLE_KEY="secret")
class GemTests(SimpleTestCase):
    def test_program_filter_and_order_apply_to_list_and_exports(self):
        rows = [dict(id=str(i), nome_aluno=f'Aluno {i:02}', nivel='RJM',
                     programa_minimo_percentual=percent)
                for i, percent in enumerate([0, 19, 99, 100, 100, 50])]
        for selection, order, expected in [
            ('concluido', 'programa_desc', ['3', '4']),
            ('incompleto', 'programa_desc', ['2', '5', '1', '0']),
            ('', 'programa_asc', ['0', '1', '5', '2', '3', '4']),
        ]:
            request = request_with_profile('/gem/api/alunos/', {},
                {'programa': selection, 'ordenacao': order, 'situacao': 'todos'})
            with self.subTest(selection=selection, order=order), patch(
                'ColorAdminApp.gem.can_open_module', return_value=True
            ), patch('ColorAdminApp.gem._visible_students', return_value=({}, rows)), patch(
                'ColorAdminApp.gem._fetch_last_activity_dates', return_value={}
            ), patch('ColorAdminApp.modules.gem_darpe.enrich', return_value=True):
                listing = json.loads(api_students(request).content)
                self.assertEqual([row['id'] for row in listing['items']], expected)
                self.assertEqual(listing['pagination']['total'], len(expected))
                self.assertEqual([row['id'] for row in _report_rows(request)], expected)
                workbook = load_workbook(BytesIO(export_students_excel(request).content))
                sheet = workbook.active
                self.assertEqual([sheet.cell(i, 1).value for i in range(7, sheet.max_row + 1)],
                                 [rows[int(i)]['nome_aluno'] for i in expected])
                self.assertEqual(sheet['A1'].value, 'CONGREGAÇÃO CRISTÃ NO BRASIL')
                self.assertEqual(sheet.page_setup.fitToWidth, 1)

    @patch("ColorAdminApp.gem.assess_program")
    def test_advancement_requires_next_stage_and_complete_program(self, assessment):
        assessment.return_value = {"target": "rjm", "target_label": "Reunião de Jovens e Menores", "eligible": False, "requirements": [{"area": "MSA", "status": "missing"}, {"area": "Método", "status": "ok"}, {"area": "Hinário", "status": "missing"}]}
        allowed, reason = advancement_permission({}, {}, "ingresso_rjm")
        self.assertFalse(allowed)
        self.assertIn("MSA, Hinário", reason)

        assessment.return_value = {"target": "rjm", "eligible": True, "completion_percent": 100}
        self.assertEqual(advancement_permission({}, {}, "ingresso_rjm"), (True, ""))
        allowed, reason = advancement_permission({}, {}, "ingresso_culto")
        self.assertFalse(allowed)
        self.assertIn("próxima etapa", reason)
    @patch("ColorAdminApp.gem.assess_program")
    def test_reached_stages_allow_historical_documents_without_reassessment(self, assessment):
        for level, milestones in [
            ("CULTO OFICIAL", ["ingresso_rjm", "ingresso_culto"]),
            ("RJM / OFICIALIZADO(A)", ["ingresso_rjm", "ingresso_culto"]),
            ("OFICIALIZADO(A)", ["ingresso_rjm", "ingresso_culto", "oficializacao"]),
            ("RJM", ["ingresso_rjm"]),
        ]:
            for milestone in milestones:
                with self.subTest(level=level, milestone=milestone):
                    self.assertEqual(advancement_permission({"nivel": level}, {}, milestone), (True, ""))
        assessment.assert_not_called()

    def test_student_panel_restores_filter_options_before_loading_rows(self):
        template = Path(__file__).parents[1].joinpath("templates", "pages", "gem.html").read_text(encoding="utf-8")

        self.assertIn("if(all){try{await loadSummary(force)}", template)
        self.assertIn("try{await loadStudents()}", template)
        self.assertNotIn("Promise.allSettled([loadSummary(),loadStudents()])", template)
        self.assertIn("query&&query.length<3", template)
        self.assertIn("setTimeout(loadStudents,600)", template)
        self.assertIn("async function loadStudents(){let query=", template)
        self.assertIn("window.gemCommonsByMunicipality=data.commons_by_municipality||{}", template)
        self.assertIn("municipality.addEventListener('change', updateCommonOptions, true)", template)
        self.assertIn("window.addEventListener('gem-common-options-ready', updateCommonOptions)", template)
        self.assertIn("flow:'export'", template)
        self.assertIn("window.swal=", template)
        self.assertIn("EXCLUIR:['#d10000','#ffffff']", template)
        action_bar = template.split('class="gem-report-actions">', 1)[1].split('</div>', 1)[0]
        self.assertIn('href="/gem/projecao/"', action_bar)
        self.assertNotIn('<div class="px-3 pt-3 text-end">', template)

    def test_student_report_endpoints_return_json_when_upstream_data_fails(self):
        for endpoint, path in (
            (api_students_report, "/gem/api/alunos/relatorio/"),
            (export_students_excel, "/gem/alunos/exportar-excel/"),
        ):
            with self.subTest(path=path), patch("ColorAdminApp.gem.can_open_module", return_value=True), patch(
                "ColorAdminApp.gem._report_rows", side_effect=ValueError("Invalid upstream response"),
            ):
                response = endpoint(request_with_profile(path, self.regional))

            self.assertEqual(response.status_code, 502)
            self.assertEqual(
                json.loads(response.content)["error"],
                "Não foi possível consultar os dados do relatório de alunos do GEM.",
            )

    def test_student_excel_export_generates_institutional_workbook(self):
        row = {
            "nome_aluno": "Ana Teste",
            "registro_msa": "123",
            "municipio": "ITAPEVI",
            "comum_congregacao": "CENTRAL",
            "nivel": "RJM",
            "programa_minimo_percentual": 50,
            "last_activity_at": "2026-11-01",
            "operational_status": "ATIVO",
        }
        with patch("ColorAdminApp.gem.can_open_module", return_value=True), patch(
            "ColorAdminApp.gem._report_rows", return_value=[
                row,
                dict(row, nome_aluno="Alerta", operational_status="ALERTA"),
                dict(row, nome_aluno="Inativo", operational_status="INATIVO"),
                dict(row, nome_aluno="Excluir", requires_review=True),
                dict(row, nome_aluno="Sem histórico", last_activity_at=None, operational_status="SEM HISTÓRICO"),
            ],
        ):
            response = export_students_excel(request_with_profile(
                "/gem/alunos/exportar-excel/", self.regional,
            ))

        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        sheet = workbook["ALUNOS GEM"]
        self.assertEqual(sheet["A1"].value, "CONGREGAÇÃO CRISTÃ NO BRASIL")
        self.assertEqual(sheet["A2"].value, "Regional Itapevi - São Paulo")
        self.assertEqual(sheet["A7"].value, "Ana Teste")
        self.assertEqual(sheet["C7"].value, "ITAPEVI")
        self.assertEqual([sheet.cell(row, 10).value for row in range(7, 12)], [
            "ATIVO", "ALERTA", "INATIVO", "EXCLUIR", "SEM HISTÓRICO",
        ])
        self.assertEqual([sheet.cell(row, 10).fill.fgColor.rgb[-6:] for row in range(7, 12)], [
            "E7F7F1", "FFF3DF", "FDE8E8", "D10000", "EDF2F5",
        ])
        self.assertEqual(sheet["J10"].font.color.rgb[-6:], "FFFFFF")
        workbook.close()

    @patch("ColorAdminApp.gem.requests.delete")
    @patch("ColorAdminApp.gem.requests.get")
    def test_manual_student_can_be_deleted_inside_user_scope(self, mock_get, mock_delete):
        mock_get.return_value.raise_for_status.return_value = None
        mock_get.return_value.json.return_value = [{
            "id": "11111111-1111-1111-1111-111111111111", "nome_aluno": "ALUNO TESTE",
            "registro_msa": None, "comum_congregacao": "CENTRAL", "municipio": "ITAPEVI",
        }]
        mock_delete.return_value.raise_for_status.return_value = None
        request = RequestFactory().delete("/gem/api/alunos/11111111-1111-1111-1111-111111111111/")
        request.session = {"authenticated": True, "user_profile": self.regional}

        response = api_student_detail(request, "11111111-1111-1111-1111-111111111111")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(mock_delete.call_args.kwargs["params"]["id"], "eq.11111111-1111-1111-1111-111111111111")

    @patch("ColorAdminApp.gem.requests.delete")
    @patch("ColorAdminApp.gem.requests.get")
    def test_sam_student_cannot_be_deleted_and_recreated_by_sync(self, mock_get, mock_delete):
        mock_get.return_value.raise_for_status.return_value = None
        mock_get.return_value.json.return_value = [{
            "id": "11111111-1111-1111-1111-111111111111", "nome_aluno": "ALUNO SAM",
            "registro_msa": "503771", "comum_congregacao": "CENTRAL", "municipio": "ITAPEVI",
        }]
        request = RequestFactory().delete("/gem/api/alunos/11111111-1111-1111-1111-111111111111/")
        request.session = {"authenticated": True, "user_profile": self.regional}

        response = api_student_detail(request, "11111111-1111-1111-1111-111111111111")

        self.assertEqual(response.status_code, 409)
        mock_delete.assert_not_called()

    def test_instrument_filter_uses_pedagogical_order(self):
        values = {"CLARINETE", "VIOLONCELO", "VIOLINO", "VIOLA", "BARÍTONO DE PISTO"}
        self.assertEqual(
            ordered_instrument_options(values),
            ["VIOLINO", "VIOLA", "VIOLONCELO", "CLARINETE", "BARÍTONO DE PISTO"],
        )
    def test_instrument_filter_orders_legacy_names_like_enr_catalog(self):
        values = {
            "EUPHONIUM", "FLAUTA", "SAX HORN", "SAXOFONE BAIXO",
            "SAXOFONE SOPRANO CUR", "SAXOFONE SOPRANO RET", "VIOLINO CONTRALTO",
        }
        self.assertEqual(ordered_instrument_options(values), [
            "VIOLINO CONTRALTO", "FLAUTA", "SAXOFONE SOPRANO RET",
            "SAXOFONE SOPRANO CUR", "SAXOFONE BAIXO", "SAX HORN", "EUPHONIUM",
        ])

    def setUp(self):
        cache.clear()
        self.rows = [
            {"id": "1", "nome_aluno": "Ana", "nivel": "CANDIDATO(A)", "municipio": "ITAPEVI", "comum_congregacao": "CENTRAL", "instrumento": "VIOLINO", "programa_minimo_percentual": 25},
            {"id": "2", "nome_aluno": "Bia", "nivel": "RJM / OFICIALIZADO(A)", "municipio": "ITAPEVI", "comum_congregacao": "CENTRAL", "instrumento": "VIOLA", "programa_minimo_percentual": 100},
            {"id": "3", "nome_aluno": "Caio", "nivel": "CULTO OFICIAL", "municipio": "JANDIRA", "comum_congregacao": "JARDIM", "instrumento": "TROMPETE", "programa_minimo_percentual": 100},
        ]
        self.regional = {"role_id": 2, "sector": "Musicalização", "access_level": "regional"}

    @patch("ColorAdminApp.gem._fetch_last_activity_dates", return_value={})
    @patch("ColorAdminApp.gem._fetch_students")
    def test_report_can_exclude_individual_students(self, fetch_students, _activity_dates):
        fetch_students.return_value = self.rows
        request = request_with_profile("/gem/api/alunos/relatorio/", self.regional, {
            "situacao": "todos", "excluir_aluno": ["1", "3"],
        })
        self.assertEqual([row["id"] for row in _report_rows(request)], ["2"])

    def test_officialized_composite_level_is_graduated(self):
        self.assertTrue(is_graduated({"nivel": "RJM / OFICIALIZADO(A)"}))
        self.assertEqual(academic_status({"nivel": "OFICIALIZADA"}), "graduado")
        self.assertFalse(is_graduated({"nivel": "CULTO OFICIAL"}))

    def test_registration_catalog_has_all_official_levels(self):
        self.assertEqual(LEVEL_OPTIONS, [
            'CANDIDATO(A)', 'CULTO OFICIAL', 'ENSAIO', 'MEIA HORA', 'OFICIALIZADO(A)', 'RJM',
            'RJM / ENSAIO', 'RJM / MEIA HORA', 'RJM / OFICIALIZADO(A)',
        ])

    def test_organ_is_instrument_and_organist_is_ministry(self):
        self.assertIn('ÓRGÃO', INSTRUMENT_OPTIONS)
        self.assertNotIn('ORGANISTA', INSTRUMENT_OPTIONS)
        self.assertIn('ORGANISTA', MINISTRY_OPTIONS)

    def test_milestones_distinguish_achieved_current_and_future(self):
        milestones = _milestones("RJM / ENSAIO")
        self.assertEqual([item["status"] for item in milestones], ["achieved", "achieved", "current", "future", "future"])
        self.assertEqual([item["title"] for item in milestones], [
            "Início dos estudos", "Ingresso no Ensaio", "Ingresso na RJM", "Culto Oficial", "Oficialização",
        ])

    def test_ensaio_is_an_explicit_current_milestone(self):
        milestones = _milestones("ENSAIO")
        self.assertEqual([item["status"] for item in milestones], ["achieved", "current", "future", "future", "future"])

    def test_timeline_combines_sources_in_reverse_date_order(self):
        events = _build_timeline(
            {"created_at": "2026-01-01T10:00:00"},
            {
                "msa": [{"data_aula": "2026-02-01", "fase": "Fase 2"}],
                "metodo": [], "hinario": [], "provas": [], "escalas": [],
                "atividades": [{"data_atividade": "2026-03-01", "titulo": "Ingresso no Ensaio"}],
            },
        )
        self.assertEqual([event["title"] for event in events], ["Ingresso no Ensaio", "MSA", "Início do acompanhamento"])

    def test_program_progress_uses_highest_known_msa_phase(self):
        self.assertEqual(_program_progress({"programa_minimo_percentual": 0}, [{"fase": "15.1"}]), 6)
        self.assertEqual(_program_progress({}, [{"fase": "Fase(s): de 1.1 até 16.3"}]), 0)
        documented = [{"fase": label} for label in (
            "1.1 - 1.4", "2.1 - 2.6", "3.1 - 3.4", "4.1 - 4.5",
            "4.6 - 5.2", "5.3 - 6.1", "6.2 - 6.6", "6.7 - 7.3",
            "7.4 - 8.1", "8.2 - 11.2", "11.3 - 12.2", "12.3 - 13.2",
            "13.3 - 14.2", "14.3 - 15.2", "15.3 - 15.6", "15.7 - 16.3",
        )]
        self.assertEqual(_program_progress({}, documented), 100)

    def test_operational_status_uses_sam_activity_age(self):
        self.assertEqual(operational_status_from_days(90), "ATIVO")
        self.assertEqual(operational_status_from_days(91), "ALERTA")
        self.assertEqual(operational_status_from_days(180), "ALERTA")
        self.assertEqual(operational_status_from_days(181), "INATIVO")
        self.assertEqual(operational_status_from_days(None), "SEM HISTORICO")
        activity = _operational_activity(
            {"msa": [{"data_aula": "2025-01-01"}], "provas": [{"data_prova": "2025-07-01"}]},
            today=date(2026, 8, 29),
        )
        self.assertEqual(activity["last_activity_at"], "2025-07-01")
        self.assertEqual(activity["operational_status"], "INATIVO")
        self.assertTrue(activity["requires_review"])

    @patch("ColorAdminApp.gem.requests.get")
    def test_activity_dates_are_cached_across_student_searches(self, mock_get):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = [{"aluno_id": "1", "last_activity_at": "2026-10-01"}]
        mock_get.return_value = response

        self.assertEqual(_fetch_last_activity_dates(["1", "2"]), {"1": "2026-10-01"})
        self.assertEqual(_fetch_last_activity_dates(["1", "2"]), {"1": "2026-10-01"})
        mock_get.assert_called_once()

    def test_student_cache_updates_new_imported_identities_without_extra_fields(self):
        cache.set("gem:students:v7", [self.rows[0]], 300)
        _update_students_cache(dict(self.rows[0], nivel="CULTO OFICIAL"))
        _update_students_cache({
            "id": "novo",
            "nome_aluno": "ISADORA CUBAS CARREIRO CALONGAS",
            "nivel": "CULTO OFICIAL",
            "consentimento_lgpd": False,
        })

        cached = cache.get("gem:students:v7")
        self.assertEqual([row["id"] for row in cached], ["1", "novo"])
        self.assertEqual(cached[0]["nivel"], "CULTO OFICIAL")
        self.assertNotIn("consentimento_lgpd", cached[1])

    @patch("ColorAdminApp.gem._fetch_last_activity_dates")
    @patch("ColorAdminApp.gem._fetch_students")
    def test_summary_separates_formation_from_graduates(self, fetch_students, activity_dates):
        fetch_students.return_value = self.rows
        response = api_summary(request_with_profile("/gem/api/resumo/", self.regional))
        payload = json.loads(response.content)
        self.assertEqual(payload["totals"]["formation"], 2)
        self.assertEqual(payload["totals"]["graduates"], 1)
        self.assertEqual(payload["totals"]["program_complete"], 1)
        self.assertEqual(payload["commons_by_municipality"], {
            "ITAPEVI": ["CENTRAL"], "JANDIRA": ["JARDIM"],
        })
        activity_dates.assert_not_called()

    @patch("ColorAdminApp.gem.can_open_module", return_value=True)
    @patch("ColorAdminApp.gem_darpe.enrich", return_value=True)
    @patch("ColorAdminApp.gem._fetch_last_activity_dates", return_value={})
    @patch("ColorAdminApp.gem._fetch_students")
    def test_location_filter_round_trip_preserves_sam_accents(
        self, fetch_students, _activity_dates, _enrich, _can_open_module,
    ):
        common = "BR-22-1706 - VIT\u00c1POLIS I"
        city = "S\u00c3O PAULO"
        student = dict(self.rows[0], comum_congregacao=common, municipio=city)
        fetch_students.return_value = [student]
        summary = json.loads(api_summary(request_with_profile(
            "/gem/api/resumo/", self.regional,
        )).content)
        self.assertEqual(summary["commons"], [{"label": common, "value": 1}])
        self.assertEqual(summary["municipalities"], [{"label": city, "value": 1}])

        response = api_students(request_with_profile("/gem/api/alunos/", self.regional, {
            "situacao": "todos", "comum": summary["commons"][0]["label"],
            "municipio": summary["municipalities"][0]["label"],
        }))
        payload = json.loads(response.content)
        self.assertEqual([row["id"] for row in payload["items"]], [student["id"]])
        self.assertEqual(payload["pagination"]["total"], 1)

    @patch("ColorAdminApp.gem.can_open_module", return_value=True)
    @patch("ColorAdminApp.gem_darpe.enrich", return_value=True)
    @patch("ColorAdminApp.gem._fetch_last_activity_dates", return_value={})
    @patch("ColorAdminApp.gem._fetch_students")
    def test_default_student_list_excludes_graduates(
        self, fetch_students, _activity_dates, _enrich, _can_open_module,
    ):
        fetch_students.return_value = self.rows
        response = api_students(request_with_profile("/gem/api/alunos/", self.regional))
        payload = json.loads(response.content)
        self.assertEqual([row["nome_aluno"] for row in payload["items"]], ["Ana", "Caio"])
        self.assertEqual(payload["pagination"]["total"], 2)
        fetch_students.assert_called_once_with()

    @patch("ColorAdminApp.gem.can_open_module", return_value=True)
    @patch("ColorAdminApp.gem_darpe.enrich", return_value=True)
    @patch("ColorAdminApp.gem._fetch_last_activity_dates", return_value={})
    @patch("ColorAdminApp.gem.supabase_get")
    def test_student_search_filters_cached_rows_without_supabase_requests(
        self, mock_supabase_get, _activity_dates, _enrich, _can_open_module,
    ):
        student = dict(
            self.rows[0],
            id="organista",
            nome_aluno="ISADORA CUBAS CARREIRO CALONGAS",
            nivel="CULTO OFICIAL",
            instrumento="ÓRGÃO",
            cargo_ministerio="ORGANISTA",
        )
        cache.set("gem:students:v7", [student], 300)
        response = api_students(request_with_profile("/gem/api/alunos/", self.regional, {
            "situacao": "todos", "q": "isadora cubas",
            "nivel": "CULTO OFICIAL", "instrumento": "ORGAO",
        }))

        payload = json.loads(response.content)
        self.assertEqual([row["nome_aluno"] for row in payload["items"]], ["ISADORA CUBAS CARREIRO CALONGAS"])
        self.assertEqual(payload["pagination"]["total"], 1)
        mock_supabase_get.assert_not_called()

    @patch("ColorAdminApp.gem.can_open_module", return_value=True)
    @patch("ColorAdminApp.gem_darpe.enrich", return_value=True)
    @patch("ColorAdminApp.gem._fetch_last_activity_dates", return_value={})
    @patch("ColorAdminApp.gem.supabase_get")
    def test_student_search_recovers_identity_missing_from_stale_cache(
        self, supabase_search, _activity_dates, _enrich, _can_open_module,
    ):
        student = dict(
            self.rows[0],
            id="organista",
            nome_aluno="ISADORA CUBAS CARREIRO CALONGAS",
            registro_msa="489527",
            nivel="CULTO OFICIAL",
            instrumento="ÓRGÃO",
            cargo_ministerio="ORGANISTA",
        )
        cache.set("gem:students:v7", self.rows, 300)
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = [student]
        supabase_search.return_value = response
        request = request_with_profile("/gem/api/alunos/", self.regional, {
            "situacao": "todos", "q": "isadora cubas",
        })

        result = api_students(request)
        payload = json.loads(result.content)

        self.assertEqual([row["id"] for row in payload["items"]], ["organista"])
        self.assertEqual(payload["pagination"]["total"], 1)
        self.assertEqual(supabase_search.call_args.kwargs["params"]["limit"], 1000)
        self.assertIn("or", supabase_search.call_args.kwargs["params"])
        self.assertEqual([row["id"] for row in cache.get("gem:students:v7")], ["1", "2", "3", "organista"])

        api_students(request)
        supabase_search.assert_called_once()

    @patch("ColorAdminApp.gem.can_open_module", return_value=True)
    @patch("ColorAdminApp.gem_darpe.enrich", return_value=True)
    @patch("ColorAdminApp.gem._fetch_last_activity_dates", return_value={})
    @patch("ColorAdminApp.gem.supabase_get")
    @patch("ColorAdminApp.access_control.common_catalog", return_value=[])
    def test_supplemental_search_preserves_local_common_scope(
        self, _catalog, supabase_search, _activity_dates, _enrich, _can_open_module,
    ):
        student = dict(
            self.rows[0],
            id="outside-scope",
            nome_aluno="ISADORA CUBAS CARREIRO CALONGAS",
            nivel="CULTO OFICIAL",
            instrumento="ÓRGÃO",
        )
        cache.set("gem:students:v7", [], 300)
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = [student]
        supabase_search.return_value = response
        local_profile = {
            "role_id": 4, "access_level": "local",
            "comum": "BR-22-9999 - OUTRA COMUM",
        }

        result = api_students(request_with_profile("/gem/api/alunos/", local_profile, {
            "situacao": "todos", "q": "isadora cubas",
        }))

        payload = json.loads(result.content)
        self.assertEqual(payload["items"], [])
        self.assertEqual(payload["pagination"]["total"], 0)

    @patch('ColorAdminApp.gem.requests.post')
    def test_student_create_sends_approved_fields_with_scope_and_lgpd(self, mock_post):
        saved = Mock(); saved.raise_for_status.return_value = None; saved.json.return_value = [{'id': 'novo'}]; mock_post.return_value = saved
        payload = {'nome_aluno': 'Ana Maria Teste', 'municipio': 'ITAPEVI', 'comum_congregacao': 'CENTRAL', 'cargo_ministerio': MINISTRY_OPTIONS[0], 'nivel': 'CANDIDATO(A)', 'instrumento': 'VIOLINO', 'tonalidade': TONALITY_OPTIONS[0], 'telefone': '(11) 99999-9999', 'consentimento_lgpd': True, 'possui_instrumento': True, 'instrumento_proprio': False}
        request = RequestFactory().post('/gem/api/alunos/', data=json.dumps(payload), content_type='application/json'); request.session = {'authenticated': True, 'user_profile': self.regional}
        response = api_students(request)
        self.assertEqual(response.status_code, 201)
        sent = mock_post.call_args.kwargs['json']
        self.assertEqual(sent['nome_aluno'], 'ANA MARIA TESTE')
        self.assertEqual(sent['telefone'], '11999999999')
        self.assertTrue(sent['consentimento_lgpd'])

    @patch('ColorAdminApp.gem.requests.post')
    def test_student_create_requires_lgpd_consent(self, mock_post):
        payload = {'nome_aluno': 'Ana Maria', 'municipio': 'ITAPEVI', 'comum_congregacao': 'CENTRAL', 'cargo_ministerio': MINISTRY_OPTIONS[0], 'nivel': 'CANDIDATO(A)', 'instrumento': 'VIOLINO', 'consentimento_lgpd': False}
        request = RequestFactory().post('/gem/api/alunos/', data=json.dumps(payload), content_type='application/json'); request.session = {'authenticated': True, 'user_profile': self.regional}
        response = api_students(request)
        self.assertEqual(response.status_code, 400)
        mock_post.assert_not_called()

    @patch('ColorAdminApp.gem.requests.post')
    def test_student_create_requires_responsible_for_minor(self, mock_post):
        payload = {'nome_aluno': 'Aluno Menor', 'municipio': 'ITAPEVI', 'comum_congregacao': 'CENTRAL', 'cargo_ministerio': MINISTRY_OPTIONS[0], 'nivel': 'CANDIDATO(A)', 'instrumento': 'VIOLINO', 'data_nascimento': '2015-01-01', 'consentimento_lgpd': True}
        request = RequestFactory().post('/gem/api/alunos/', data=json.dumps(payload), content_type='application/json'); request.session = {'authenticated': True, 'user_profile': self.regional}
        response = api_students(request)
        self.assertEqual(response.status_code, 400)
        mock_post.assert_not_called()

    @patch("ColorAdminApp.gem.can_open_module", return_value=True)
    @patch("ColorAdminApp.gem_darpe.enrich", return_value=True)
    @patch("ColorAdminApp.gem._fetch_last_activity_dates", return_value={})
    @patch("ColorAdminApp.gem._fetch_students")
    @patch("ColorAdminApp.access_control.common_catalog", return_value=[])
    def test_local_scope_never_exposes_another_common(
        self, _catalog, fetch_students, _activity_dates, _enrich, _can_open_module,
    ):
        fetch_students.return_value = self.rows
        profile = {"role_id": 4, "sector": "Musicalização", "access_level": "local", "comum": "CENTRAL", "municipio": "ITAPEVI"}
        response = api_students(request_with_profile("/gem/api/alunos/", profile, {"situacao": "todos"}))
        payload = json.loads(response.content)
        self.assertEqual([row["nome_aluno"] for row in payload["items"]], ["Ana", "Bia"])

    @patch("ColorAdminApp.gem.requests.patch")
    @patch("ColorAdminApp.gem.requests.get")
    def test_record_edit_only_sends_allowed_fields_after_scope_check(self, mock_get, mock_patch):
        record_response = Mock()
        record_response.raise_for_status.return_value = None
        record_response.json.return_value = [{"id": "10", "aluno_id": "1", "fase": "1.1"}]
        student_response = Mock()
        student_response.raise_for_status.return_value = None
        student_response.json.return_value = [{"id": "1", "comum_congregacao": "CENTRAL", "municipio": "ITAPEVI"}]
        mock_get.side_effect = [record_response, student_response]
        saved_response = Mock()
        saved_response.raise_for_status.return_value = None
        saved_response.json.return_value = [{"id": "10", "aluno_id": "1", "fase": "2.1"}]
        mock_patch.return_value = saved_response
        request = RequestFactory().patch(
            "/gem/api/lancamentos/msa/10/",
            data=json.dumps({"fase": "2.1", "aluno_id": "outro", "campo_invalido": "x"}),
            content_type="application/json",
        )
        request.session = {"authenticated": True, "user_profile": self.regional}

        response = api_student_record(request, "msa", "10")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(mock_patch.call_args.kwargs["json"], {"fase": "2.1"})

    @patch("ColorAdminApp.gem.requests.patch")
    @patch("ColorAdminApp.gem.requests.post")
    @patch("ColorAdminApp.gem.requests.get")
    def test_activity_document_upload_parses_multipart_patch(self, mock_get, mock_post, mock_patch):
        record_response = Mock()
        record_response.raise_for_status.return_value = None
        record_response.json.return_value = [{"id": "10", "aluno_id": "1", "documento_url": None, "nome_documento": None}]
        student_response = Mock()
        student_response.raise_for_status.return_value = None
        student_response.json.return_value = [{"id": "1", "comum_congregacao": "CENTRAL", "municipio": "ITAPEVI"}]
        mock_get.side_effect = [record_response, student_response]
        mock_post.return_value.raise_for_status.return_value = None
        saved_response = Mock()
        saved_response.raise_for_status.return_value = None
        saved_response.json.return_value = [{"id": "10", "aluno_id": "1", "documento_url": "1/arquivo.pdf", "nome_documento": "Carta personalizada.pdf"}]
        mock_patch.return_value = saved_response
        document = SimpleUploadedFile("original.pdf", b"%PDF-test", content_type="application/pdf")
        body = encode_multipart(BOUNDARY, {"aluno_id": "1", "nome_documento": "Carta personalizada.pdf", "documento": document})
        request = RequestFactory().generic("PATCH", "/gem/api/lancamentos/atividades/10/", data=body, content_type=MULTIPART_CONTENT)
        request.session = {"authenticated": True, "user_profile": self.regional}

        response = api_student_record(request, "atividades", "10")

        self.assertEqual(response.status_code, 200)
        payload = mock_patch.call_args.kwargs["json"]
        self.assertEqual(payload["nome_documento"], "Carta personalizada.pdf")
        self.assertTrue(payload["documento_url"].startswith("1/"))
        self.assertTrue(mock_post.called)
    @patch("ColorAdminApp.gem.requests.delete")
    @patch("ColorAdminApp.gem.requests.patch")
    @patch("ColorAdminApp.gem.requests.get")
    def test_activity_document_can_be_removed_without_deleting_record(self, mock_get, mock_patch, mock_delete):
        record_response = Mock()
        record_response.raise_for_status.return_value = None
        record_response.json.return_value = [{"id": "10", "aluno_id": "1", "documento_url": "1/carta.pdf", "nome_documento": "Carta.pdf"}]
        student_response = Mock()
        student_response.raise_for_status.return_value = None
        student_response.json.return_value = [{"id": "1", "comum_congregacao": "CENTRAL", "municipio": "ITAPEVI"}]
        mock_get.side_effect = [record_response, student_response]
        saved_response = Mock()
        saved_response.raise_for_status.return_value = None
        saved_response.json.return_value = [{"id": "10", "aluno_id": "1", "documento_url": None, "nome_documento": None}]
        mock_patch.return_value = saved_response
        mock_delete.return_value.raise_for_status.return_value = None
        request = RequestFactory().patch(
            "/gem/api/lancamentos/atividades/10/",
            data=json.dumps({"remover_documento": True}),
            content_type="application/json",
        )
        request.session = {"authenticated": True, "user_profile": self.regional}

        response = api_student_record(request, "atividades", "10")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(mock_patch.call_args.kwargs["json"], {"documento_url": None, "nome_documento": None})
        self.assertIn("/storage/v1/object/gem_documents/1/carta.pdf", mock_delete.call_args.args[0])
    @patch("ColorAdminApp.gem.requests.post")
    @patch("ColorAdminApp.gem.requests.get")
    def test_record_create_links_student_and_location(self, mock_get, mock_post):
        student_response = Mock()
        student_response.raise_for_status.return_value = None
        student_response.json.return_value = [{"id": "1", "comum_congregacao": "CENTRAL", "municipio": "ITAPEVI"}]
        mock_get.return_value = student_response
        saved_response = Mock()
        saved_response.raise_for_status.return_value = None
        saved_response.json.return_value = [{"id": "11", "aluno_id": "1", "fase": "3.1"}]
        mock_post.return_value = saved_response
        request = RequestFactory().post(
            "/gem/api/lancamentos/msa/",
            data=json.dumps({"aluno_id": "1", "fase": "3.1"}), content_type="application/json",
        )
        request.session = {"authenticated": True, "user_profile": self.regional}

        response = api_student_record(request, "msa")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(mock_post.call_args.kwargs["json"]["comum_congregacao"], "CENTRAL")
