from pathlib import Path

path = Path('ColorAdminApp/templates/pages/music_exams.html')
source = path.read_text(encoding='utf-8')
source = source.replace('{% block js %}', "{% block js %}<script src=\"{% static 'js/exam-summary-report.js' %}?v=20261203-1\"></script>", 1)
start = source.index("$('#pdf').onclick=()=>{")
end = source.index(';load()})();', start)
source = source[:start] + """$('#pdf').onclick=()=>window.AppExport.run($('#pdf'),async()=>{
const definition=window.ExamSummaryReport.build({groups:state.groups||[],totals:state.totals||{},context:managementReading(),actor:'{{ report_user|escapejs }}'});
await new Promise((resolve,reject)=>{try{pdfMake.createPdf(definition).download('Exames_GEM_'+new Date().toLocaleDateString('pt-BR').replaceAll('/','_')+'.pdf',resolve)}catch(error){reject(error)}});
})""" + source[end:]
path.write_text(source, encoding='utf-8')
