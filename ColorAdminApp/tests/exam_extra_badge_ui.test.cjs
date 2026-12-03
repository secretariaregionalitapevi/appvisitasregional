const {test}=require('node:test'),assert=require('node:assert/strict');
require('../../static/js/music-exam-history.js');
const history=globalThis.ExamHistory;
const row={municipio:'ITAPEVI',data_exame:'2026-11-28',tipo_exame:'OFICIALIZAÇÃO',resultado:'APROVADO'};
test('red badge data identifies extra sessions for musicians and organists',()=>{
 const groups=history.group([{...row,categoria:'MÚSICO',exame_extra:true},{...row,categoria:'ORGANISTA',observacoes:'Exame extra: realizado fora do calendário oficial.'}]);
 assert.equal(groups[0].sessions.length,2);
 assert.ok(groups[0].sessions.every(session=>session.extraCount===1));
});
test('regular or emergency exams do not receive extra status automatically',()=>{
 const sessions=history.group([{...row,categoria:'MÚSICO'},{...row,categoria:'ORGANISTA',tipo_exame:'TESTE EMERGENCIAL'}])[0].sessions;
 assert.ok(sessions.every(session=>session.extraCount===0));
});
test('mixed sessions count extras without relabeling regular records',()=>{
 const session=history.group([{...row,categoria:'MÚSICO',exame_extra:true},{...row,categoria:'MÚSICO'}])[0].sessions[0];
 assert.equal(session.extraCount,1);assert.equal(session.rows.length,2);
});
