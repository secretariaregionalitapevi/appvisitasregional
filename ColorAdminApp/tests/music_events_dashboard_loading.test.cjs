const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('static/js/music-events-dashboard.js','utf8');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function setup(fetcher){
 const nodes=new Map(),timers=new Map();let timerId=0;
 class Node{
  constructor(){this.value='';this.disabled=false;this.hidden=false;this.dataset={};this.options=[{value:'',textContent:'Todos'}];this.classList={add(){},remove(){},toggle(){}};this._html='';this.textContent='';}
  set innerHTML(value){this._html=value;if(value.includes('<option'))this.options=[...value.matchAll(/<option value="([^"]*)"[^>]*>(.*?)<\/option>/g)].map(m=>({value:m[1],textContent:m[2]}));}
  get innerHTML(){return this._html;}
  get selectedOptions(){return this.options.filter(o=>o.value===this.value);}
  add(option){this.options.push(option);}
  addEventListener(){}
  setAttribute(){}
  removeAttribute(){}
  querySelector(){return {classList:{add(){},remove(){}}};}
 }
 const $=s=>{if(!nodes.has(s))nodes.set(s,new Node());return nodes.get(s);};
 $('.music-events').dataset.eventCategory='ENSAIO_REGIONAL';
 const multi={setupAll(){},values:()=>[],normalizedValues:()=>[],setOptions(){},setValues(){},refresh(){},clear(){},labels:()=> 'Todos os munic\u00edpios',normalize:v=>v};
 const context={window:{MusicMultiSelect:multi,location:{search:''}},document:{querySelector:$,dispatchEvent(){},querySelectorAll:()=>[]},fetch:fetcher,AbortController,URLSearchParams,CustomEvent:class{},Option:class{constructor(text,value){this.textContent=text;this.value=value;}},setTimeout:(cb,ms)=>{const id=++timerId;timers.set(id,{cb:()=>{timers.delete(id);cb();},ms});return id;},clearTimeout:id=>timers.delete(id)};
 vm.createContext(context);
 vm.runInContext(source.replace("  initialize(new URLSearchParams(window.location.search).get('evento') || undefined);",""),context);
 return {$,dashboard:context.window.MusicEventsDashboard,timers};
}
const event={id:'ens',titulo:'Ensaio Regional',data_evento:'2026-11-15',tipo:'ENSAIO_REGIONAL',familia:'GERAL'};
const data={totals:{MUSICO:10,ORGANISTA:3,total:13,eventos:1,comuns:1,municipios:1,encarregados:1},options:{cities:[],commons:[],locations:[]},filters:{evento:'ens',origem:'regional'},events:[event],rows:[],municipalities:[],locations:[]};
const response=value=>({ok:true,redirected:false,json:async()=>value});
test('dashboard renders before auxiliary event catalog and keeps UTF-8',async()=>{
 let resolveCatalog;
 const app=setup(async url=>url.includes('/eventos/?')?await new Promise(resolve=>resolveCatalog=resolve):url.includes('/historico/')?response({evolution:{series:[]}}):response(data));
 const pending=app.dashboard.load();
 assert.equal(app.$('#events-refresh').disabled,true);
 await tick();await tick();
 assert.match(app.$('#events-metrics').innerHTML,/M\u00fasicos/);
 assert.doesNotMatch(app.$('#events-metrics').innerHTML,/Carregando/);
 assert.equal(app.$('#events-pdf').disabled,false);
 resolveCatalog(response({items:[event],bases:[],can_manage:false}));
 await pending;
 assert.equal(app.$('#events-event').value,'ens');
 assert.equal(app.$('#events-refresh').disabled,false);
 assert.equal(app.timers.size,0);
 assert.doesNotMatch(source,/\u00c3|\u00e2\u20ac|\u00c2/);
});
test('failure leaves actionable error and refresh enabled',async()=>{
 const app=setup(async url=>{if(url.includes('/eventos/?'))return response({items:[],bases:[],can_manage:false});throw Error('Falha de conex\u00e3o');});
 await app.dashboard.load();
 assert.match(app.$('#events-feedback').innerHTML,/Falha de conex/);
 assert.doesNotMatch(app.$('#events-metrics').innerHTML,/Carregando/);
 assert.equal(app.$('#events-refresh').disabled,false);
 assert.equal(app.$('#events-pdf').disabled,true);
});
test('a transient network reset retries an idempotent dashboard request once',async()=>{
 let calls=0;
 const app=setup(async()=>{calls++;if(calls===1)throw new TypeError('Failed to fetch');return response({ready:true});});
 const pending=app.dashboard.request('/test/');
 await tick();
 const retry=[...app.timers.values()].find(timer=>timer.ms===400);
 assert.ok(retry);
 retry.cb();
 assert.deepEqual(await pending,{ready:true});
 assert.equal(calls,2);
});
test('stalled request times out instead of loading forever',async()=>{
 const app=setup((url,options)=>new Promise((resolve,reject)=>options.signal.addEventListener('abort',()=>reject(Object.assign(Error('aborted'),{name:'AbortError'})))));
 const pending=app.dashboard.request('/test/');
 const timer=[...app.timers.values()].find(t=>t.ms===60000);
 timer.cb();
 await assert.rejects(pending,/demorou al\u00e9m do esperado/);
 assert.equal(app.timers.size,0);
});
