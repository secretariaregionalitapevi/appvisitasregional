const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync('static/js/music-ministry.js','utf8');
const body=source.slice(source.indexOf('    const personRow='),source.indexOf('    const grouped='));
const context={selectedEvent:'legado:test',deletable:true,manageable:true,esc:v=>String(v??''),data:{states:{},roles:{}}};
vm.createContext(context);
vm.runInContext(body+';globalThis.renderRow=personRow;',context);
for(const state of ['PRESENTE','JUSTIFICOU','SEM_REGISTRO','CONFERIR','SEM_DADOS','NAO_APLICA']){
 const row={nome:'Pessoa',comum:'Comum',roles:[],cells:[{event_id:'legado:test',situacao:state,can_exclude:true,editable:false}]};
 const html=context.renderRow({row,index:0});
 assert.ok(html.includes('data-select-person="0"'),state+' checkbox');
 assert.ok(html.includes('data-delete-person="0"'),state+' delete button');
 assert.ok(html.includes('data-review="0:0"'),state+' edit button');
 assert.ok(html.includes('ministry-icon-action view'),state+' view button');
 row.cells[0].can_exclude=false;
 const unsaved=context.renderRow({row,index:0});
 assert.ok(unsaved.includes('data-select-person="0"'),state+' calculated checkbox');
 assert.ok(unsaved.includes('data-delete-person="0"'),state+' calculated delete');
}
context.deletable=false;context.manageable=false;
assert.ok(!context.renderRow({row:{nome:'Pessoa',comum:'Comum',roles:[],cells:[{event_id:'legado:test',situacao:'JUSTIFICOU',can_exclude:true}]},index:0}).includes('data-delete-person'));
console.log('PASS: checkbox and delete for every displayed status including calculated rows; read-only users remain protected');
