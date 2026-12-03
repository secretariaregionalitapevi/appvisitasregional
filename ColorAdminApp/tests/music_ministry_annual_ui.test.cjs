const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('static/js/music-ministry.js','utf8');
const tick=()=>new Promise(resolve=>setImmediate(resolve));

function setup(search=''){
  const nodes=new Map(),queries=[],downloads=[];
  class Node{
    constructor(){this.value='';this.disabled=false;this.hidden=false;this.dataset={};this.attrs={};this.options=[{value:'',textContent:'Todos'}];this.classList={add(){},remove(){},toggle(){}};}
    set innerHTML(value){this.html=value;if(value.includes('<option'))this.options=[...value.matchAll(/<option value="([^"]*)"[^>]*>(.*?)<\/option>/g)].map(m=>({value:m[1],textContent:m[2]}));}
    get innerHTML(){return this.html||'';}
    get selectedOptions(){return this.options.filter(option=>option.value===this.value);}
    addEventListener(){} querySelector(){return new Node();} querySelectorAll(){return [];}
    setAttribute(key,value){this.attrs[key]=value;} removeAttribute(key){delete this.attrs[key];}
    add(option){this.options.push(option);} close(){} reset(){}
  }
  const $=selector=>{if(!nodes.has(selector))nodes.set(selector,new Node());return nodes.get(selector);};
  $('#ministry-year').value='2026';$('#ministry-role').value='ENCARREGADO_LOCAL';
  $('#ministry-role').options=[{value:'ENCARREGADO_LOCAL',textContent:'Encarregado Local'}];
  const event={id:'bras',titulo:'Reunião do Brás',date:'2026-10-06',local:'Brás'};
  const row={nome:'José',comum:'BR-22-1 - Central',municipio:'ITAPEVI',roles:['ENCARREGADO_LOCAL'],present:1,
    cells:[{event_id:'bras',date:event.date,titulo:event.titulo,situacao:'PRESENTE',local:'Brás'}]};
  const multi={setupAll(){},values:()=>[],setOptions(){},setValues(){},refresh(){},clear(){},labels:()=> 'Toda a Regional'};
  const context={window:{MusicMultiSelect:multi,location:{search},AppExport:{download:async(button,url)=>downloads.push(url)}},
    document:{querySelector:$,querySelectorAll:()=>[],addEventListener(){}},
    fetch:async url=>{queries.push(url);return {ok:true,redirected:false,json:async()=>url.includes('/api/eventos/')?{events:[event]}:
      {summary:{commons:1,present:1,people_present:1,without_presence:0},rows:[row],events:[],event_options:[event],
       options:{cities:['ITAPEVI'],commons:[]},roles:{ENCARREGADO_LOCAL:'Encarregado Local'},states:{PRESENTE:'Presente'},
       filters:{situacao:''},year:2026,available:true,can_manage:false}};},
    URLSearchParams,AbortController,Option:class{},setTimeout:()=>1,clearTimeout(){}};
  context.AppExport=context.window.AppExport;
  vm.runInNewContext(source,context);
  return {$,queries,downloads};
}

test('opens annual view instead of silently choosing latest event',async()=>{
  const app=setup();await tick();await tick();
  const query=new URL(app.queries.find(url=>url.includes('/api/painel/')),'https://example.test').searchParams;
  assert.equal(query.get('evento'),'');assert.equal(query.get('visao'),'anual');
  assert.equal(app.$('#ministry-annual').attrs['aria-pressed'],'true');
  assert.match(app.$('#ministry-groups').innerHTML,/ministry-exam-session" open/);
});

test('preserves individual event deep links and exports annual independently',async()=>{
  const app=setup('?evento=bras');await tick();await tick();
  const query=new URL(app.queries.find(url=>url.includes('/api/painel/')),'https://example.test').searchParams;
  assert.equal(query.get('evento'),'bras');
  await app.$('#ministry-annual-pdf').onclick();
  const exported=new URL(app.downloads[0],'https://example.test').searchParams;
  assert.equal(exported.get('evento'),'');assert.equal(exported.get('cargo'),'ENCARREGADO_LOCAL');
  assert.equal(exported.get('visao'),'anual');assert.equal(app.$('#ministry-event').value,'bras');
  await app.$('#ministry-annual').onclick();await tick();await tick();
  assert.equal(app.$('#ministry-event').value,'');
});
