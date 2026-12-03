from pathlib import Path

path = Path('ColorAdminApp/templates/pages/music_exams.html')
source = path.read_text(encoding='utf-8')
source = source.replace('Este lote é um exame extra, fora do calendário oficial.', 'A classificação como exame extra é automática pela data, município e categoria.')
source = source.replace('<input id="import-batch-historical" type="checkbox" class="form-check-input">', '<input id="import-batch-historical" type="checkbox" hidden>')
source = source.replace('<input type="checkbox" class="import-historical"> Exame extra (fora do calendário)', '<input type="checkbox" class="import-historical" hidden><span class="text-muted">Classificação automática pela agenda</span>')
source = source.replace("if(!events.value&&!tr.querySelector('.import-historical').checked){\nif(events.options.length===1)return 'Sem evento: revise a data ou marque Exame extra';", "if(typeof importPreview!=='undefined'&&importPreview?.agenda_available===false)return 'Agenda indisponível; tente novamente';\nif(!events.value){")
source = source.replace("const extra=!pending&&tr.querySelector('.import-historical').checked&&events.options.length===1;", "const extra=!pending&&events.options.length===1;")
source = source.replace("event.innerHTML='<option value=\"\">Vincular automaticamente pela data e comum</option>'", "tr.querySelector('.import-historical').checked=!matches.length&&importPreview?.agenda_available!==false;event.innerHTML='<option value=\"\">Vincular automaticamente pela data e comum</option>'")
# Usa a categoria do cadastro selecionado, inclusive para organistas.
source = source.replace("matches=matches.filter(e=>tr.querySelector('.import-category').value==='ORGANISTA'?", "if(student){tr.querySelector('.import-category').value=ExamHistory.category(student)==='Organistas'?'ORGANISTA':'MÚSICO';}matches=matches.filter(e=>tr.querySelector('.import-category').value==='ORGANISTA'?")
source = source.replace('<div class="col-12"><label class="form-check"><input id="record-extra" name="exame_extra" type="checkbox" class="form-check-input"><span class="form-check-label">Exame extra, fora do calendário oficial</span></label></div>', '<input id="record-extra" name="exame_extra" type="checkbox" hidden>')
source = source.replace('Data do exame extra</label>', 'Data do exame</label>')
start = source.index('function setExtraExamMode(){')
end = source.index("$('#record-extra').onchange", start)
source = source[:start] + '''function setExtraExamMode(){const day=$('#record-extra-date').value,event=$('#agenda-event');event.required=false;event.disabled=false;$('#record-extra-date-field').hidden=false;$('#record-extra-date').required=true;if(day&&event.selectedOptions[0]?.dataset.date&&event.selectedOptions[0].dataset.date!==day)event.value='';}
$('#record-extra-date').onchange=setExtraExamMode;
$('#agenda-event').addEventListener('change',()=>{const day=$('#agenda-event').selectedOptions[0]?.dataset.date;if(day)$('#record-extra-date').value=day;});
''' + source[end:]
source = source.replace("if(selected&&ExamHistory.isExtra(selected)){$('#record-extra').checked=true;$('#record-extra-date').value=selected.data_exame||'';}setExtraExamMode();if($('#record-extra').checked)return;", "if(selected)$('#record-extra-date').value=selected.data_exame||'';setExtraExamMode();")
source = source.replace('music-exam-history.js\' %}?v=20261203-extra-1', 'music-exam-history.js\' %}?v=20261203-extra-auto-1')
path.write_bytes(source.encode('utf-8'))
Path('tmp/exam-extra-page-check.js').write_bytes(source.split('<script>')[-1].split('</script>')[0].encode('utf-8'))
