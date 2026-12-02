'use strict';
(() => {
 const BASE='/ficha_darpe', $=selector=>document.querySelector(selector);
 const selection=$('#selection-form'),form=$('#registration-form'),role=$('#entry-role'),city=$('#entry-city'),common=$('#entry-common'),search=$('#entry-search');
 let config=null,step=0,view='entry',selectedId=null,currentPdf='',requestKey='',selectionKey='',busy=false,lookupVersion=0;
 const statusLabels={PENDENTE_DOCUMENTO:'Aguardando a ficha digitalizada assinada',DOCUMENTO_RECEBIDO:'Documento recebido · aguardando conferência das assinaturas',CONCLUIDO:'Cadastro concluído com ficha assinada',DEVOLVIDA:'Devolvida para correção'};
 const administrations=[['COTIA','Cotia / Caucaia / VGP'],['ITAPEVI','Itapevi'],['JANDIRA','Jandira'],['SANTANA_PIRAPORA','Santana / Pirapora']];
 const group=municipio=>['COTIA','CAUCAIA DO ALTO','VARGEM GRANDE PAULISTA'].includes(municipio)?'COTIA':['SANTANA DE PARNAIBA','PIRAPORA DO BOM JESUS'].includes(municipio)?'SANTANA_PIRAPORA':municipio;
 const selectedCommon=()=>config?.commons.find(row=>row.comum===common.value);
 const notify=(message,type='error',title='Ficha D.A.R.P.E')=>AppFeedback.show({type,title,message,toast:true});
 const normalize=value=>String(value).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
 const ministry=DarpeMinistry.createController({fetchMinistry:async common=>(await api('ministry?'+new URLSearchParams({comum:common}))).ministry,setFields:values=>{for(const key of DarpeMinistry.KEYS){const input=form.elements[key];if(input){input.value=values[key]||'';input.readOnly=true;}}},onState:state=>{$('#ministry-status').textContent=state.message;const button=$('#load-ministry');button.disabled=state.status==='loading'||busy;button.innerHTML=state.status==='loading'?'<i class="fa fa-spinner fa-spin" aria-hidden="true"></i> Consultando ministério...':state.status==='error'?'Tentar carregar ministério':'Atualizar ministério da comum';$('#emit').disabled=busy||state.status!=='ready';summary();}});
 async function api(route,options={}){
  const response=await fetch(BASE+'/api/'+route,{credentials:'same-origin',cache:'no-store',...options,headers:{...(options.method==='POST'?{'Content-Type':'application/json','X-CSRF-Token':config?.csrf||''}:{}),...options.headers}});
  const data=await response.json().catch(()=>({error:'Resposta indisponível. Tente novamente.'}));
  if(!response.ok)throw Error(data.error||'Não foi possível concluir.');return data;
 }
 function options(select,items,placeholder){select.replaceChildren(new Option(placeholder,''),...items.map(value=>new Option(value,value)));}
 function closeCommons(){document.querySelector('#entry-common-results').classList.remove('active');search.setAttribute('aria-expanded','false');}
 function commons(){const results=document.querySelector('#entry-common-results');results.replaceChildren();if(!city.value)return closeCommons();const choices=config.commons.filter(row=>group(row.municipio)===city.value&&normalize(row.comum).includes(normalize(search.value)));for(const row of choices){const button=document.createElement('button'),name=document.createElement('strong'),detail=document.createElement('small');button.type='button';button.className='sac-search-item';button.setAttribute('role','option');name.textContent=row.comum;detail.textContent=row.municipio;button.append(name,detail);button.addEventListener('click',()=>{common.value=row.comum;search.value=row.comum;ministry.load(row.comum);search.focus();closeCommons();});results.append(button);}if(!choices.length){const empty=document.createElement('p');empty.textContent='Nenhuma comum encontrada nesta administração.';results.append(empty);}results.classList.add('active');search.setAttribute('aria-expanded','true');}
 function show(name){view=name;document.querySelectorAll('[data-nav]').forEach(item=>{if(item.dataset.nav===(name==='entry'?'home':'form'))item.setAttribute('aria-current','page');else item.removeAttribute('aria-current');});for(const id of ['entry','workspace'])$('#'+id).hidden=id!==name;const heading=$('#'+name+' h1');if(heading){heading.tabIndex=-1;heading.focus();}window.scrollTo({top:0,behavior:'instant'});}
 function showStep(next){step=next;if(step===3){review();document.querySelector('#review-dialog').showModal();$('#review-title').focus();return;}document.querySelector('#review-dialog').close();const heading=form.querySelector(`[data-step="${step}"] h2`);heading.tabIndex=-1;heading.focus();heading.scrollIntoView({block:'start'});}
 function documentDigits(value,kind){return String(value).toUpperCase().replace(kind==='cpf'?/\D/g:/[^0-9X]/g,'').slice(0,kind==='cpf'?11:9);}
 function formatDocument(value,kind){const digits=documentDigits(value,kind);const groups=kind==='cpf'?[3,3,3,2]:[2,3,3,1];let result='',offset=0;for(let i=0;i<groups.length&&offset<digits.length;i++){if(i)result+=i===3?'-':'.';result+=digits.slice(offset,offset+groups[i]);offset+=groups[i];}return result;}
 function maskDocument(event){const input=event.currentTarget,kind=input.name,position=input.selectionStart;const count=documentDigits(input.value.slice(0,position??input.value.length),kind).length;input.value=formatDocument(input.value,kind);if(position!==null){let cursor=0,seen=0;while(cursor<input.value.length&&seen<count){if(/[0-9X]/.test(input.value[cursor]))seen++;cursor++;}input.setSelectionRange(cursor,cursor);}}
 let cepVersion=0,lastCep='';
 async function lookupCep(event){
  const input=event.currentTarget,digits=input.value.replace(/\D/g,'').slice(0,8);input.value=digits.length>5?digits.slice(0,5)+'-'+digits.slice(5):digits;
  if(digits===lastCep)return;lastCep=digits;const version=++cepVersion,key=requestKey;
  $('#cep-status').textContent='';if(digits.length!==8)return;
  $('#cep-status').textContent='Consultando endereço pelo CEP...';input.setAttribute('aria-busy','true');
  const before=Object.fromEntries(['logradouro','bairro','cidade_endereco','uf','ddd'].map(name=>[name,form.elements[name].value]));
  try{const {address}=await api('cep?'+new URLSearchParams({cep:digits}));if(version!==cepVersion||key!==requestKey)return;
   for(const [name,value] of Object.entries(address))if(value&&Object.hasOwn(before,name)&&form.elements[name].value===before[name])form.elements[name].value=value;
   $('#cep-status').textContent='Endereço localizado. Confira os dados e informe o número e o complemento, se houver.';summary();
  }catch(error){if(version===cepVersion&&key===requestKey){lastCep='';$('#cep-status').textContent=error.message;}}
  finally{if(version===cepVersion)input.removeAttribute('aria-busy');}
 }
 function buildFields(){
  for(const field of config.fields){
   const label=document.createElement('label');label.htmlFor='field-'+field.name;label.append(document.createTextNode(field.label+(field.required?'':' (opcional)')));
   const input=document.createElement(field.type==='select'?'select':'input');input.id='field-'+field.name;input.name=field.name;input.required=field.required;
   if(field.type==='select')options(input,field.choices,'Selecione...');else{input.type=field.type;input.maxLength=180;if(field.type==='date')input.max=config.today;}
   if(['cpf','cep','ddd','telefone','whatsapp_secretario'].includes(field.name))input.inputMode='numeric';
   if(['cpf','rg'].includes(field.name)){input.type='text';input.maxLength=field.name==='cpf'?14:12;input.placeholder=field.name==='cpf'?'000.000.000-00':'00.000.000-0';input.inputMode=field.name==='cpf'?'numeric':'text';input.autocapitalize='characters';input.spellcheck=false;input.addEventListener('input',maskDocument);input.addEventListener('change',maskDocument);}
   if(field.name==='cep'){input.maxLength=9;input.placeholder='00000-000';input.autocomplete='postal-code';input.addEventListener('input',lookupCep);input.addEventListener('change',lookupCep);}
   if(DarpeMinistry.KEYS.includes(field.name))input.readOnly=true;
   label.append(input);$('#fields-'+field.group).append(label);
  }
  for(const [name,labelText] of Object.entries(config.functions)){
   const label=document.createElement('label'),input=document.createElement('input'),span=document.createElement('span');input.type='checkbox';input.name=name;span.textContent=labelText;label.append(input,span);$('#functions').append(label);
   if(['darpe_musico','darpe_organista'].includes(name))input.addEventListener('change',()=>{if(input.checked)form.elements[name==='darpe_musico'?'darpe_organista':'darpe_musico'].checked=false;});
  }
  $('#fields-endereco').prepend(form.elements.cep.closest('label'));
  $('#consent-text').textContent=config.consent;$('#declaration-text').textContent=config.declaration;
 }
 async function bootstrap(){
  $('#retry-bootstrap').hidden=true;$('#entry-status').textContent='Carregando catálogo...';
  try{
   const next=await api('bootstrap');if(!config){config=next;buildFields();}else config=next;
   city.replaceChildren(new Option('Selecione a administração...',''),...administrations.map(([id,label])=>new Option(label,id)));
   city.disabled=false;$('#open-form').disabled=false;
   $('#entry-status').textContent='';
   if(config.admin_url){document.querySelectorAll('[data-admin-link]').forEach(link=>{link.href=config.admin_url;link.hidden=false;});}
  }catch(error){$('#entry-status').textContent=error.message;$('#retry-bootstrap').hidden=false;}
 }
 function unlockPerson(){selectedId=null;lookupVersion++;for(const name of ['nome_completo','nivel_sam','instrumento_oficializado'])form.elements[name].readOnly=false;$('#clear-person').hidden=true;$('#people-results').replaceChildren();$('#person-status').textContent='Identificação manual: a secretaria fará a conferência com o SAM.';}
 function startFresh(){
  cepVersion++;lastCep='';$('#cep-status').textContent='';form.elements.cep.removeAttribute('aria-busy');form.reset();unlockPerson();$('#person-search').value='';$('#person-status').textContent='';requestKey=crypto.randomUUID();currentPdf='';
  for(const name of Object.keys(config.functions))form.elements[name].disabled=false;
  const primary='darpe_'+role.value;form.elements[primary].checked=true;form.elements[primary].disabled=true;
  for(const name of ['musico','organista']){const input=form.elements['darpe_'+name];input.disabled=role.value!=='encarregado';input.checked=name===role.value;}
  form.elements.declaracao_data.value=config.today;form.elements.declaracao_local.value=selectedCommon().municipio;form.elements.cidade_endereco.value=selectedCommon().municipio;form.elements.uf.value='SP';
  $('#completed').hidden=true;form.hidden=false;document.querySelector('#form-layout').hidden=false;ministry.load(common.value);showStep(0);summary();
 }
 function validateStep(index){if(index===2&&!ministry.isReady(common.value)){showStep(2);notify(ministry.snapshot().message||'Aguarde o carregamento dos responsáveis da comum.');return false;}const panel=form.querySelector(`[data-step="${index}"]`);for(const input of panel.querySelectorAll('input,select'))if(!input.checkValidity()){showStep(index);input.reportValidity();return false;}return true;}
 function payload(){const data=Object.fromEntries(new FormData(form));data.funcao=role.value;data.cidade=selectedCommon().municipio;data.comum_congregacao=common.value;data.pessoa_id=selectedId;data.request_key=requestKey;for(const key of [...Object.keys(config.functions),'consentimento','voluntariado'])data[key]=form.elements[key].checked;return data;}
 function summary(){if(!config)return;const fields=config.fields.filter(field=>field.required),filled=fields.filter(field=>form.elements[field.name].value.trim()).length;$('#ficha-summary-person').textContent=form.elements.nome_completo.value||'Preencha os dados da inscrição.';$('#ficha-summary-progress').textContent=`${filled} de ${fields.length} campos obrigatórios preenchidos.`;const titles=['Identificação','Endereço e contato','Declarações e assinaturas'];const states=titles.map((title,index)=>{const valid=[...form.querySelector(`[data-step="${index}"]`).querySelectorAll('input,select')].every(input=>input.checkValidity());return valid&&(index!==2||ministry.isReady(common.value));});const completed=states.filter(Boolean).length;$('#completion-label').textContent=`${completed} de 3 etapas`;$('#completion-progress').value=completed;const links=$('#completion-steps');links.replaceChildren();titles.forEach((title,index)=>{const link=document.createElement('a'),badge=document.createElement('span');link.href='#registration-step-'+index;link.classList.toggle('complete',states[index]);badge.textContent=states[index]?'✓':String(index+1);link.append(badge,document.createTextNode(title));link.setAttribute('aria-label',title+(states[index]?' — concluída':' — pendente'));link.addEventListener('click',event=>{event.preventDefault();if(!busy)showStep(index);});form.querySelector(`[data-step="${index}"]`).id='registration-step-'+index;links.append(link);});}
 function review(){
  const data=payload(),list=$('#review');list.replaceChildren();$('#review-person').textContent=data.nome_completo;$('#review-context').textContent=config.roles[data.funcao]+' · '+data.cidade;
  const section=(title,icon)=>{const block=document.createElement('section'),heading=document.createElement('h3'),symbol=document.createElement('i'),dl=document.createElement('dl');block.className='review-section';symbol.className='fa '+icon;symbol.setAttribute('aria-hidden','true');heading.append(symbol,document.createTextNode(title));block.append(heading,dl);list.append(block);return dl;};
  const add=(dl,key,value)=>{const item=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=key;dd.textContent=value||'Não informado';item.append(dt,dd);dl.append(item);};
  const origin=section('Inscrição e comum congregação','fa-location-dot');add(origin,'Tipo de inscrição',config.roles[data.funcao]);add(origin,'Município da comum',data.cidade);add(origin,'Comum congregação',data.comum_congregacao);add(origin,'Identificação',selectedId?'Selecionada no cadastro SAM':'Declarada; pendente de conferência');
  for(const [group,title,icon] of [['identificacao','Identificação','fa-user'],['endereco','Endereço e contato','fa-map-location-dot'],['assinaturas','Responsáveis pelas assinaturas','fa-pen-to-square']]){const dl=section(title,icon);for(const field of config.fields.filter(field=>field.group===group)){const value=data[field.name];add(dl,field.label,field.type==='date'&&value?value.split('-').reverse().join('/'):value);}}
  const declarations=section('Autorizações e voluntariado','fa-circle-check');add(declarations,'Funções nos atendimentos',Object.entries(config.functions).filter(([key])=>data[key]).map(([,label])=>label).join(', '));add(declarations,'Autorização de dados',data.consentimento?'Confirmada':'Não confirmada');add(declarations,'Declaração de voluntariado',data.voluntariado?'Confirmada':'Não confirmada');$('#review-dialog .review-scroll').scrollTop=0;
 }
 async function lookup(){
  if(busy||!config)return;const query=$('#person-search').value.trim();if(query.length<2){$('#person-status').textContent='Digite ao menos duas letras do nome.';return;}
  const version=++lookupVersion,key=selectionKey,button=$('#search-person');button.disabled=true;button.innerHTML='<i class="fa fa-spinner fa-spin" aria-hidden="true"></i> Consultando...';$('#people-results').replaceChildren();
  try{const result=await api('people?'+new URLSearchParams({funcao:role.value,comum:common.value,q:query}));if(version!==lookupVersion||key!==selectionKey)return;
   $('#person-status').textContent=result.people.length?'Selecione seu nome na lista.':'Nome não encontrado. Preencha a identificação manualmente e solicite conferência à secretaria.';
   for(const person of result.people){const button=document.createElement('button'),name=document.createElement('strong'),detail=document.createElement('small');button.type='button';name.textContent=person.nome;detail.textContent=[person.nivel,person.instrumento,person.tonalidade,person.cargo].filter(Boolean).join(' · ');button.append(name,detail);button.addEventListener('click',()=>{
    if(!person.nivel||!person.instrumento){notify('O cadastro SAM não tem nível e instrumento completos. Preencha manualmente para conferência.','warning');return;}
    selectedId=person.id;form.elements.nome_completo.value=person.nome;form.elements.nivel_sam.value=person.nivel;form.elements.instrumento_oficializado.value=[person.instrumento,person.tonalidade].filter(Boolean).join(' - ');
    for(const field of ['nome_completo','nivel_sam','instrumento_oficializado'])form.elements[field].readOnly=true;
    $('#people-results').replaceChildren();$('#person-status').textContent='Identificação selecionada no SAM: '+person.nome;$('#clear-person').hidden=false;summary();
   });$('#people-results').append(button);}
  }catch(error){if(version===lookupVersion){$('#person-status').textContent=error.message;notify(error.message);}}
  finally{button.disabled=false;button.innerHTML='<i class="fa fa-magnifying-glass" aria-hidden="true"></i> Consultar';}
 }
 async function download(url,button){if(busy)return;busy=true;const html=button.innerHTML;button.disabled=true;button.innerHTML='<i class="fa fa-spinner fa-spin" aria-hidden="true"></i> Preparando PDF...';
  try{const response=await fetch(url,{credentials:'same-origin',cache:'no-store'});if(!response.ok){const data=await response.json();throw Error(data.error||'Não foi possível baixar a ficha.');}const object=URL.createObjectURL(await response.blob()),link=document.createElement('a');link.href=object;const disposition=response.headers.get('Content-Disposition')||'';const encoded=disposition.match(/filename\*=UTF-8''([^;]+)/)?.[1];link.download=encoded?decodeURIComponent(encoded):'Ficha_DARPE.pdf';document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(object),30000);
  }catch(error){notify(error.message);}finally{busy=false;button.disabled=false;button.innerHTML=html;}}
 selection.addEventListener('submit',event=>{event.preventDefault();if(busy||!config||!city.value)return;if(!selectedCommon()){search.focus();notify('Pesquise e selecione sua comum na lista.');return;}const key=[role.value,city.value,common.value].join('|');if(key!==selectionKey||!requestKey){selectionKey=key;startFresh();}$('#workspace-title').textContent='Ficha de '+config.roles[role.value].toLocaleLowerCase('pt-BR');$('#context-administration').textContent=city.selectedOptions[0].textContent;$('#context-role').textContent=role.selectedOptions[0].textContent;$('#context-common').textContent=common.value+' · '+selectedCommon().municipio;show('workspace');});
 city.addEventListener('change',()=>{common.value='';search.value='';ministry.clear();search.disabled=!city.value;search.placeholder=city.value?'Pesquise pelo nome ou código BR':'Escolha a administração';closeCommons();});search.addEventListener('input',()=>{common.value='';ministry.clear();if(config)commons();});search.addEventListener('focus',()=>{if(config&&city.value)commons();});search.addEventListener('keydown',event=>{if(event.key==='Escape')closeCommons();if(event.key==='ArrowDown'){event.preventDefault();document.querySelector('#entry-common-results button')?.focus();}});document.addEventListener('click',event=>{if(!event.target.closest('.sac-search-container'))closeCommons();});$('#retry-bootstrap').addEventListener('click',bootstrap);
 $('#new-form').addEventListener('click',()=>{if(!busy){selectionKey='';requestKey='';show('entry');}});
 document.querySelectorAll('[data-next]').forEach(button=>button.addEventListener('click',()=>{const current=Number(button.closest('[data-step]').dataset.step);if(busy||!validateStep(current))return;if(current===2){for(let i=0;i<3;i++)if(!validateStep(i))return;}showStep(current+1);}));document.querySelectorAll('[data-back]').forEach(button=>button.addEventListener('click',()=>{if(!busy)showStep(Number(button.closest('[data-step]').dataset.step)-1);}));
 form.addEventListener('input',summary);form.addEventListener('change',summary);$('#review-summary').addEventListener('click',()=>{if(busy)return;for(let i=0;i<3;i++)if(!validateStep(i))return;showStep(3);});$('#cancel-review').addEventListener('click',()=>{if(!busy){document.querySelector('#review-dialog').close();step=2;}});document.querySelector('#review-dialog').addEventListener('cancel',event=>{if(busy)event.preventDefault();else step=2;});
 $('#search-person').addEventListener('click',lookup);$('#person-search').addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();lookup();}});$('#clear-person').addEventListener('click',unlockPerson);
 $('#load-ministry').addEventListener('click',()=>{if(!busy)ministry.load(common.value,{force:true});});
 form.addEventListener('submit',async event=>{
  event.preventDefault();if(busy||step!==3)return;for(let i=0;i<3;i++)if(!validateStep(i))return;busy=true;const button=$('#emit'),html=button.innerHTML;button.disabled=true;button.innerHTML='<i class="fa fa-spinner fa-spin" aria-hidden="true"></i> Gerando ficha...';
  try{const data=await api('fichas',{method:'POST',body:JSON.stringify(payload())});currentPdf=data.pdf;document.querySelector('#review-dialog').close();document.querySelector('#form-layout').hidden=true;$('#completed').hidden=false;$('#completed h2').tabIndex=-1;$('#completed h2').focus();notify('Ficha emitida. O cadastro aguarda o recebimento do documento digitalizado e a conferência das assinaturas.','success','Ficha emitida');}
  catch(error){notify(error.message);}finally{busy=false;button.disabled=false;button.innerHTML=html;}
 });
 $('#download-current').addEventListener('click',event=>download(currentPdf,event.currentTarget));
 document.querySelector('[data-nav=home]').addEventListener('click',()=>{if(!busy&&view!=='entry')show('entry');});
 document.querySelector('[data-nav=form]').addEventListener('click',()=>{if(busy||view==='workspace')return;if(!config)return;if(!role.value||!city.value||!selectedCommon()){show('entry');notify('Selecione o tipo de inscrição, a administração e a comum para abrir a ficha.');return;}selection.requestSubmit();});
 document.querySelector('[data-nav=refresh]').addEventListener('click',()=>{if(busy)return;const hasDraft=requestKey&&!$('#form-layout').hidden;if(hasDraft){if(common.value)ministry.load(common.value,{force:true});return;}window.location.reload();});
 document.querySelector('[data-nav=admin]').addEventListener('click',event=>{if(busy)event.preventDefault();});
 bootstrap();
})();
