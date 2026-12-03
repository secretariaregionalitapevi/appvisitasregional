const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('ColorAdminApp/templates/pages/music_exams.html','utf8');
const start=template.indexOf('function importRowIssue(tr){'),end=template.indexOf('function importSummary(tr){',start);
const ctx={};vm.runInNewContext(template.slice(start,end),ctx);
function row(overrides={}){
 const values={'.import-student':{value:'student'},'.import-kind':{value:'OFICIALIZAÇÃO'},'.import-day':{value:'2026-11-28'},
   '.import-event':{value:'',options:[{}]},'.import-historical':{checked:false},'.import-category':{value:'MÚSICO'},'.import-instrument':{value:'SAXOFONE'},...overrides};
 return {querySelector:selector=>values[selector]};
}
test('missing agenda event is automatically extra without blocking import',()=>{
 assert.equal(ctx.importRowIssue(row()),'');
 assert.equal(ctx.importRowIssue(row({'.import-historical':{checked:true}})),'');
});
test('unavailable agenda does not falsely classify all rows as extra',()=>{
 ctx.importPreview={agenda_available:false};
 assert.match(ctx.importRowIssue(row()),/Agenda indisponível/);
 delete ctx.importPreview;
});
test('historical confirmation never bypasses unresolved identity',()=>{
 assert.match(ctx.importRowIssue(row({'.import-student':{value:''},'.import-historical':{checked:true}})),/cadastro correto/);
});
test('one agenda match is automatic, multiple matches require choosing',()=>{
 assert.equal(ctx.importRowIssue(row({'.import-event':{value:'',options:[{},{}]}})),'');
 assert.match(ctx.importRowIssue(row({'.import-event':{value:'',options:[{},{},{}]}})),/evento correto/);
});
