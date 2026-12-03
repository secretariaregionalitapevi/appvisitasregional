from pathlib import Path

path = Path('ColorAdminApp/templates/pages/music_exams.html')
source = path.read_text(encoding='utf-8')
source = source.replace('music-exam-history.js\' %}?v=20261113-level-navigation-2', 'music-exam-history.js\' %}?v=20261203-extra-1')
needle = '.import-row-status.pending{color:#9e6200}'
source = source.replace(needle, needle + '\n.exam-extra-badge{display:inline-flex;align-items:center;gap:5px;padding:4px 9px;border:1px solid #f3b9c3;border-radius:999px;background:#fdecef;color:#b4233d;font-size:11px;font-weight:700;line-height:1.3;white-space:nowrap}.import-row-status.exam-extra-badge{color:#b4233d}')
needle = '<span class="exam-session-types">'
badge = '${session.extraCount?`<span class="exam-extra-badge"><i class="fa fa-calendar-plus" aria-hidden="true"></i>${session.extraCount===session.rows.length?\'Exame extra\':session.extraCount===1?\'1 exame extra\':session.extraCount+\' exames extras\'}</span>`:\'\'}'
assert needle in source
source = source.replace(needle, badge + needle, 1)
source = source.replace('Autorizo o registro histórico deste lote quando não houver evento na agenda.', 'Este lote é um exame extra, fora do calendário oficial.')
source = source.replace('Histórico sem evento na agenda</label>', 'Exame extra (fora do calendário)</label>')
source = source.replace('Sem evento: revise a data ou confirme histórico', 'Sem evento: revise a data ou marque Exame extra')
source = source.replace("label.title=issue;", "label.title=issue;const extra=!pending&&tr.querySelector('.import-historical').checked&&events.options.length===1;label.classList.toggle('exam-extra-badge',extra);if(extra)label.textContent='Exame extra';", 1)
needle = '<div class="col-md-6"><label class="form-label fw-semibold" id="exam-instructor-label"'
replacement = '<div class="col-12"><label class="form-check"><input id="record-extra" name="exame_extra" type="checkbox" class="form-check-input"><span class="form-check-label">Exame extra, fora do calendário oficial</span></label></div><div class="col-md-3" id="record-extra-date-field" hidden><label class="form-label fw-semibold" for="record-extra-date">Data do exame extra</label><input id="record-extra-date" name="data_exame" type="date" class="form-control"></div>' + needle
assert needle in source
source = source.replace(needle, replacement, 1)
needle = 'async function loadAgenda(selected=null){'
replacement = '''function setExtraExamMode(){const extra=$('#record-extra').checked;$('#agenda-event').required=!extra;$('#agenda-event').disabled=extra;$('#record-extra-date-field').hidden=!extra;$('#record-extra-date').required=extra;if(extra){agendaRequest++;$('#agenda-event').value='';}}
$('#record-extra').onchange=()=>{setExtraExamMode();if(!$('#record-extra').checked)loadAgenda();};
async function loadAgenda(selected=null){if(selected&&ExamHistory.isExtra(selected)){$('#record-extra').checked=true;$('#record-extra-date').value=selected.data_exame||'';}setExtraExamMode();if($('#record-extra').checked)return;'''
assert needle in source
source = source.replace(needle, replacement, 1)
source = source.replace("if(readonly&&row)renderExamDetails(row);", "if(readonly&&row)renderExamDetails(row);if(!readonly)setExtraExamMode();", 1)
path.write_bytes(source.encode('utf-8'))
Path('tmp/exam-extra-page-check.js').write_bytes(source.split('<script>')[-1].split('</script>')[0].encode('utf-8'))
