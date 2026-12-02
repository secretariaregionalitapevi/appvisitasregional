const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');

const source=fs.readFileSync('static/js/music-ministry.js','utf8');
const details=source.slice(source.indexOf('  function details('),source.indexOf('  function render('));
const context={data:{roles:{ENCARREGADO_LOCAL:'Encarregado Local'},states:{PRESENTE:'Presente'},can_manage:true,available:true},esc:v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),day:v=>String(v).slice(0,10).split('-').reverse().join('/')};
vm.createContext(context);vm.runInContext(details,context);
const row={comum:'BR-22-0414 - MORRO GRANDE',municipio:'COTIA',roles:['ENCARREGADO_LOCAL'],present:1,cells:[{date:'2026-11-28',titulo:'Reuni\u00e3o T\u00e9cnica - 28/11/2026',local:'ITAPEVI',modalidade:'PRESENCIAL',situacao:'PRESENTE',legacy:true,nominal_present:false,version:1,editable:true,observacoes:'<script>alert(1)</script>'}]};
const html=context.details(row,3);
assert.ok(html.includes('data-review="3:0"'));
assert.ok(html.includes('<h4>Reuni\u00e3o T\u00e9cnica</h4>'));
assert.ok(!html.includes('<script>'));
assert.ok(html.includes('Confer\u00eancia individual'));
assert.ok(html.includes('ministry-exam-status PRESENTE'));
assert.ok(html.includes('&lt;script&gt;'));
console.log('PASS: event title, badges, manual source, edit action and escaped observations');
