from pathlib import Path

path = Path('ColorAdminApp/templates/pages/music_exams.html')
source = path.read_text(encoding='utf-8')
needle = '<div id="import-result" class="mt-3" aria-live="polite"></div>'
replacement = '<label class="form-check mt-3 mb-0"><input id="import-batch-historical" type="checkbox" class="form-check-input"><span class="form-check-label">Confirmo que este lote é histórico, sem evento na agenda.</span></label>' + needle
assert needle in source
source = source.replace(needle, replacement, 1)
start = source.index('function importSummary(tr){')
issue_function = '''function importRowIssue(tr){
const selected=tr.querySelector('.import-student').value;
if(!selected)return 'Selecione o cadastro correto';
if(selected==='__new__'&&tr.querySelector('.import-category').value!=='ORGANISTA'&&!tr.querySelector('.import-instrument').value.trim())return 'Informe o instrumento';
if(!tr.querySelector('.import-kind').value)return 'Selecione a etapa';
if(!tr.querySelector('.import-day').value)return 'Informe a data';
const events=tr.querySelector('.import-event');
if(!events.value&&!tr.querySelector('.import-historical').checked){
if(events.options.length===1)return 'Sem evento: revise a data ou confirme histórico';
if(events.options.length>2)return 'Selecione o evento correto';
}
return '';
}
'''
source = source[:start] + issue_function + source[start:]
old = "pending=!selected||missingInstrument||!kind||!day||(!events.value&&events.options.length!==2&&!tr.querySelector('.import-historical').checked);"
assert old in source
source = source.replace(old, "issue=importRowIssue(tr),pending=!!issue;", 1)
source = source.replace("label.textContent=pending?'Conferir':selected==='__new__'?'Novo cadastro':'Cadastro identificado';", "label.textContent=pending?issue:selected==='__new__'?'Novo cadastro':'Cadastro identificado';label.title=issue;", 1)
source = source.replace("pending=rows.filter(tr=>tr.dataset.pending==='1').length", "pending=rows.filter(tr=>tr.querySelector('.import-check').checked&&tr.dataset.pending==='1').length", 1)
source = source.replace("$('#import-commit').disabled=!selected;", "$('#import-commit').disabled=!selected||pending>0;", 1)
source = source.replace("let approval=tr.querySelector('.import-result-value option[value=\"APROVADO\"]');", "let approval=tr.querySelector('.import-result-value option[value=\"APROVADO\"]');", 1)
needle = "if($('#import-date').value)tr.querySelector('.import-day').value=$('#import-date').value;"
assert needle in source
source = source.replace(needle, needle + "if($('#import-batch-historical').checked){tr.querySelector('.import-historical').checked=true;tr.querySelector('.import-event').value='';}", 1)
needle = "$('#import-apply').onclick=()=>importApplyBatch(true);"
assert needle in source
source = source.replace(needle, needle + "\n$('#import-batch-historical').onchange=()=>{document.querySelectorAll('#import-result tr[data-line]').forEach(tr=>{tr.querySelector('.import-historical').checked=$('#import-batch-historical').checked;if($('#import-batch-historical').checked)tr.querySelector('.import-event').value='';importSummary(tr)});};", 1)
path.write_bytes(source.encode('utf-8'))
