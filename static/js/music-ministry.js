(() => {
  'use strict';
  const $=s=>document.querySelector(s), multi=window.MusicMultiSelect;
  if(!multi){
    $('#ministry-groups').textContent='Não foi possível iniciar os filtros do acompanhamento.';
    return;
  }
  multi.setupAll($('#ministry-app'));
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const day=v=>String(v||'').slice(0,10).split('-').reverse().join('/');
  const eventLabel=e=>`${String(e.titulo||'').replace(day(e.date),'').replace(/^[\s·|–—:-]+|[\s·|–—:-]+$/g,'').trim()} · ${day(e.date)}`;
  const values=select=>[...select.selectedOptions].map(option=>option.value);
  let data=null,preview=null,review=null,version=0,controller=null,targetEvent=null,previewVersion=0,eventCatalog=[];
  let deleteTargets=[];
  let initialEvent=new URLSearchParams(window.location.search).get('evento');
  const initialYear=new URLSearchParams(window.location.search).get('ano');
  const eventSearch=$('#ministry-event-search'),eventResults=$('#ministry-event-results');
  function eventChoices(search=''){
    const normalize=value=>String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('pt-BR');
    const term=normalize(search.trim());
    const matches=eventCatalog.filter(e=>!term||normalize(`${e.titulo} ${e.local} ${day(e.date)} ${e.date}`).includes(term));
    eventResults.innerHTML='<button type="button" data-pick="">Vis\u00e3o anual <small>Consultar todos os encontros do ano</small></button>'+matches.map(e=>`<button type="button" data-pick="${esc(e.id)}">${esc(e.titulo)} <small>${day(e.date)}${e.local?' \u00b7 '+esc(e.local):''}</small></button>`).join('')+(!matches.length?'<p class="p-2 mb-0 small">Nenhum encontro encontrado para esta busca.</p>':'');
    eventResults.hidden=false;eventSearch.setAttribute('aria-expanded','true');
  }
  function chooseEvent(id){const event=eventCatalog.find(e=>e.id===id);$('#ministry-event').value=id;eventSearch.value=event?eventLabel(event):'Visão anual';eventResults.hidden=true;eventSearch.setAttribute('aria-expanded','false');void load();}
  if(/^20\d{2}$/.test(initialYear||''))$('#ministry-year').value=initialYear;
  const feedback=(message,tone='danger')=>$('#ministry-feedback').innerHTML=message?`<div class="alert alert-${tone}">${esc(message)}</div>`:'';
  async function request(url,options={}){
    const response=await fetch(url,{cache:'no-store',...options});
    if(response.redirected)throw Error('Sua sessão expirou. Entre novamente.');
    const result=await response.json();
    if(!response.ok)throw Error(result.error||'Não foi possível concluir a operação.');
    return result;
  }
  const csrf=()=>document.querySelector('[name=csrfmiddlewaretoken]').value;
  const post=(action,body)=>request(`/musica/ministerio/api/${action}/`,{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf()},body:JSON.stringify(body)});
  function params(){
    const result=new URLSearchParams({ano:$('#ministry-year').value,cargo:$('#ministry-role').value,tipo:$('#ministry-kind').value,busca:$('#ministry-search').value,evento:$('#ministry-event').value,situacao:$('#ministry-state').value});
    if(!$('#ministry-event').value)result.set('visao','anual');
    multi.values($('#ministry-city')).forEach(v=>result.append('municipio',v));
    multi.values($('#ministry-common')).forEach(v=>result.append('comum',v));
    return result;
  }
  function ratio(cells){
    const present=cells.filter(c=>c.situacao==='PRESENTE').length;
    const verified=cells.filter(c=>['PRESENTE','JUSTIFICOU','SEM_REGISTRO'].includes(c.situacao)).length;
    const pending=cells.filter(c=>['CONFERIR','SEM_DADOS'].includes(c.situacao)).length;
    return `${verified?`<span class="ministry-ratio ${present===0?'zero':present===verified?'':'partial'}">${present}/${verified} · ${Math.round(100*present/verified)}%</span>`:'<span class="ministry-neutral">Sem conferência</span>'}${pending?`<small>${pending} ${pending===1?'encontro pendente':'encontros pendentes'}</small>`:''}`;
  }
  function details(row,index){
    const icons={PRESENTE:'fa-circle-check',JUSTIFICOU:'fa-file-circle-check',SEM_REGISTRO:'fa-user-minus',CONFERIR:'fa-circle-question',SEM_DADOS:'fa-circle-question',NAO_APLICA:'fa-minus'};
    const pending=row.cells.filter(cell=>['SEM_DADOS','CONFERIR'].includes(cell.situacao)).length;
    const roles=row.roles.map(role=>`<span class="ministry-exam-cargo"><i class="fa fa-id-badge" aria-hidden="true"></i>${esc(data.roles[role]||role)}</span>`).join('');
    return `<section class="ministry-profile-overview" aria-label="Dados da pessoa"><div class="ministry-profile-registration"><dl><div><dt><i class="fa fa-location-dot" aria-hidden="true"></i> Comum Congregação</dt><dd>${esc(row.comum||'Não informada')}</dd></div><div><dt><i class="fa fa-map-pin" aria-hidden="true"></i> Município</dt><dd><span class="ministry-profile-city">${esc(row.municipio||'Não informado')}</span></dd></div></dl><div class="ministry-profile-roles"><span>Ministério / Cargo</span><div>${roles}</div></div></div><div class="ministry-profile-attendance"><span><i class="fa fa-user-check" aria-hidden="true"></i> Presenças no recorte</span><strong>${row.present}<small> de ${row.cells.length}</small></strong><p>${row.cells.length===1?'encontro consultado':'encontros consultados'}</p>${pending?`<span class="ministry-profile-pending"><i class="fa fa-circle-question" aria-hidden="true"></i> ${pending} ${pending===1?'pendente de conferência':'pendentes de conferência'}</span>`:''}</div></section><section class="ministry-profile-history" aria-label="Histórico dos encontros"><div class="ministry-profile-section-head"><h3>Participação nos encontros</h3><span>${row.cells.length} ${row.cells.length===1?'registro':'registros'}</span></div><div class="ministry-profile-events">${row.cells.map((cell,cellIndex)=>`<article class="ministry-profile-event"><div class="ministry-profile-date"><i class="fa fa-calendar-days" aria-hidden="true"></i><time datetime="${esc(String(cell.date).slice(0,10))}">${day(cell.date)}</time></div><div class="ministry-profile-event-content"><h4>${esc(String(cell.titulo||'Encontro').replace(day(cell.date),'').replace(/^[\s·|:–—-]+|[\s·|:–—-]+$/g,'').trim())}</h4><div class="ministry-profile-event-meta"><span><i class="fa fa-location-dot" aria-hidden="true"></i> ${esc(cell.local||'Local não informado')}</span><span class="ministry-profile-mode"><i class="fa ${cell.modalidade==='ONLINE'?'fa-video':'fa-users'}" aria-hidden="true"></i> ${esc(cell.modalidade||'Modalidade não informada')}</span></div><p class="ministry-profile-source"><i class="fa fa-clipboard-check" aria-hidden="true"></i> ${cell.legacy&&cell.nominal_present?'Lista de presença do evento':cell.legacy&&cell.version?'Conferência individual':'Registro do acompanhamento'}</p>${cell.observacoes?`<div class="ministry-profile-note"><i class="fa fa-comment-dots" aria-hidden="true"></i><div><strong>Observações</strong><p>${esc(cell.observacoes)}</p></div></div>`:''}</div><div class="ministry-profile-event-actions"><span class="ministry-exam-status ${esc(cell.situacao)}"><i class="fa ${icons[cell.situacao]||'fa-circle-question'}" aria-hidden="true"></i> ${esc(data.states[cell.situacao]||cell.situacao)}</span>${data.can_manage&&data.available?`<button class="btn btn-outline-primary" type="button" data-review="${index}:${cellIndex}"><i class="fa fa-pencil" aria-hidden="true"></i> Editar situação</button>`:''}</div></article>`).join('')||'<p class="ministry-profile-empty">Nenhum encontro para o recorte selecionado.</p>'}</div></section>`;
  }
  function render(){
    const summary=data.summary;
    const commons=summary.commons??new Set(data.rows.map(row=>`${row.municipio}:${row.comum}`)).size;
    $('#ministry-metrics').innerHTML=[['Registros de presença na lista',data.source_records??summary.present,'blue','fa-list-check'],['Pessoas identificadas presentes',summary.people_present??data.rows.filter(row=>row.present>0).length,'green','fa-user-check'],['Ausências conferidas',summary.without_presence,'red','fa-user-minus'],['Registros sem vínculo inequívoco',data.unmatched||0,'amber','fa-circle-question']].map(([label,value,tone,icon])=>`<article class="ministry-metric ${tone}"><div><span>${label}</span><strong>${value.toLocaleString('pt-BR')}</strong></div><i class="fa ${icon}" aria-hidden="true"></i></article>`).join('');
    $('#ministry-totals').textContent=`${summary.present} presenças identificadas em ${commons} comuns. A lista contém ${data.source_records??summary.present} lançamentos de presença; pessoas repetidas são contadas uma vez no cartão verde. Ausências aparecem somente quando conferidas. Consulte a visão anual para comparar os encontros de ${data.year}.`;

    const selectedCities=multi.values($('#ministry-city'));
    $('#ministry-cities').innerHTML=`<button type="button" data-city="" class="${selectedCities.length?'':'active'}" aria-pressed="${!selectedCities.length}">Toda a Regional</button>`+data.options.cities.map(city=>`<button type="button" data-city="${esc(city)}" class="${selectedCities.includes(city)?'active':''}" aria-pressed="${selectedCities.includes(city)}"><i class="fa fa-location-dot" aria-hidden="true"></i>${esc(city)}</button>`).join('');
    $('#ministry-count').textContent=`${data.rows.length} ${data.rows.length===1?'pessoa':'pessoas'}`;
    const selectedEvent=$('#ministry-event').value;
    $('#ministry-annual').setAttribute('aria-pressed',String(!selectedEvent));
    $('#ministry-annual-pdf').disabled=$('#ministry-annual-excel').disabled=false;
    if($('#ministry-import-justifications'))$('#ministry-import-justifications').disabled=!selectedEvent||!data.can_manage;
    const columns=data.event_options.filter(event=>data.rows.some(row=>row.cells.some(cell=>cell.event_id===event.id)));
    const count=selectedEvent?5:columns.length+4;
    const selectedInfo=data.event_options.find(event=>event.id===selectedEvent);
    $('#ministry-state').querySelectorAll('option').forEach(option=>{if(option.value==='SEM_REGISTRO')option.textContent=selectedEvent?'N\u00e3o participou deste evento':'Sem presen\u00e7a em nenhum evento do per\u00edodo';});
    $('#ministry-event-total').textContent=`${data.event_options.length} encontro(s)`;
    $('#ministry-view-context').textContent=selectedInfo?`Exibindo somente: ${selectedInfo.titulo} | ${day(selectedInfo.date)}. Os totais, a lista e as exportações seguem este encontro e os filtros abaixo.`:`Integrado anual de ${data.year}: ${columns.length} encontro(s). Ensaios do ciclo municipal e reuniões gerais da Regional. Percentual sobre encontros conferidos; pendências não contam como ausência. Selecione um encontro para ver presentes e ausentes daquela data.`;

    $('#ministry-list-title').textContent=selectedEvent?(data.filters.situacao==='PRESENTE'?'Presentes no encontro':'Participação no encontro'):'Acompanhamento anual por pessoa';
    $('#ministry-list-hint').textContent=selectedInfo?`${selectedInfo.titulo} · ${day(selectedInfo.date)}`:'Cada coluna representa um encontro. Abra o nome para consultar o histórico.';
    const manageable=selectedEvent&&data.can_manage;
    const deletable=manageable&&data.available;
    const header=selectedEvent?`<tr>${deletable?'<th class="ministry-select-col"><span class="visually-hidden">Selecionar</span></th>':''}<th>Pessoa</th><th>Comum</th><th>Ministério / Cargo</th><th>Situação</th><th>Local do encontro</th><th>Ações</th></tr>`:`<tr><th>Pessoa</th><th>Comum</th><th>Ministério / Cargo</th>${columns.map(event=>`<th><strong>${day(event.date)}</strong><small>${esc(event.titulo)}</small><button class="btn btn-sm btn-white border" type="button" data-header-export="${esc(event.id)}"><i class="fa fa-file-pdf text-danger me-1" aria-hidden="true"></i>PDF</button></th>`).join('')}<th>Presenças no recorte</th><th>Ações</th></tr>`;
    const personRow=({row,index})=>{
      const byId=new Map(row.cells.map(cell=>[cell.event_id,cell]));
      const status=cell=>cell?`<span class="ministry-exam-status ${cell.situacao}">${esc(data.states[cell.situacao])}</span>`:'<span class="ministry-exam-status NAO_APLICA">Não se aplica</span>';
      const cells=selectedEvent?`<td>${status(byId.get(selectedEvent))}</td><td>${esc(byId.get(selectedEvent)?.local||'—')}</td>`:columns.map(event=>`<td>${status(byId.get(event.id))}${byId.get(event.id)?.situacao==='PRESENTE'?`<small>${esc(byId.get(event.id).local)}</small>`:''}</td>`).join('')+`<td>${ratio(row.cells)}</td>`;
      const cell=row.cells.find(item=>item.event_id===selectedEvent);
      const canDelete=deletable&&!!cell&&cell.can_exclude!==false;
      const actions=`<td class="ministry-row-actions"><button type="button" class="ministry-icon-action view" data-person="${index}" title="Visualizar histórico" aria-label="Visualizar histórico de ${esc(row.nome)}"><i class="fa fa-eye" aria-hidden="true"></i></button>${manageable&&cell&&cell.can_review!==false?`<button type="button" class="ministry-icon-action edit" data-review="${index}:${row.cells.indexOf(cell)}" title="Editar situação" aria-label="Editar situação de ${esc(row.nome)}"><i class="fa fa-pencil" aria-hidden="true"></i></button>`:''}${canDelete?`<button type="button" class="ministry-icon-action delete" data-delete-person="${index}" title="Excluir registro" aria-label="Excluir registro de ${esc(row.nome)}"><i class="fa fa-trash" aria-hidden="true"></i></button>`:''}</td>`;
      return `<tr data-row-status="${esc(cell?.situacao||'SEM_DADOS')}">${deletable?`<td class="ministry-select-col">${canDelete?`<input type="checkbox" data-select-person="${index}" aria-label="Selecionar registro de ${esc(row.nome)}">`:''}</td>`:''}<td><div class="ministry-person-cell"><span class="ministry-person-icon" aria-hidden="true"><i class="fa fa-users"></i></span><button type="button" class="ministry-person" data-person="${index}" aria-haspopup="dialog">${esc(row.nome)}</button></div></td><td>${esc(row.comum)}</td><td>${row.roles.map(role=>`<span class="ministry-exam-cargo"><i class="fa fa-id-badge" aria-hidden="true"></i>${esc(data.roles[role]||role)}</span>`).join(' ')}</td>${cells}${actions}</tr>`;
    };
    const grouped=new Map();
    data.rows.forEach((row,index)=>{const city=row.municipio||'Município não informado';const role=($('#ministry-role').value&&row.roles.includes($('#ministry-role').value))?$('#ministry-role').value:(row.roles[0]||'OUTROS');if(!grouped.has(city))grouped.set(city,new Map());const roles=grouped.get(city);if(!roles.has(role))roles.set(role,[]);roles.get(role).push({row,index});});
    const renderRole=(role,items)=>{
      const present=items.filter(({row})=>selectedEvent?row.cells.find(cell=>cell.event_id===selectedEvent)?.situacao==='PRESENTE':row.present>0);
      const removable=items.filter(({row})=>row.cells.some(cell=>cell.event_id===selectedEvent&&cell.can_exclude!==false));
      const statuses=[['','Todos','fa-layer-group'],['PRESENTE','Presentes','fa-circle-check'],['JUSTIFICOU','Justificados','fa-file-lines'],['SEM_REGISTRO','Ausências conferidas','fa-user-minus'],['SEM_DADOS','Sem dados','fa-circle-question']].filter(([state])=>!state||items.some(({row})=>row.cells.find(cell=>cell.event_id===selectedEvent)?.situacao===state));
      const tabs=selectedEvent?`<div class="ministry-role-tabs">${statuses.map(([state,label,icon])=>`<button type="button" class="ministry-role-tab ${state?'':'active'}" data-status-tab="${state}" aria-pressed="${!state}"><i class="fa ${icon}" aria-hidden="true"></i>${label}<span>${state?items.filter(({row})=>row.cells.find(cell=>cell.event_id===selectedEvent)?.situacao===state).length:items.length}</span></button>`).join('')}</div>`:'';
      const toolbar=deletable&&removable.length?`<div class="ministry-exam-toolbar"><div class="d-flex align-items-center gap-2 flex-wrap"><span data-selection-count>0 selecionados</span><button class="btn btn-outline-primary" type="button" data-select-group>Selecionar lista (${removable.length})</button><button class="btn btn-outline-secondary" type="button" data-clear-group>Limpar seleção</button></div><div class="d-flex gap-2 flex-wrap"><button class="btn btn-outline-danger" type="button" data-delete-selected disabled><i class="fa fa-trash me-1" aria-hidden="true"></i>Excluir selecionados</button><button class="btn btn-danger" type="button" data-delete-event ${removable.length?'':'disabled'}><i class="fa fa-trash-can me-1" aria-hidden="true"></i>Excluir lista deste cargo (${removable.length})</button></div></div>`:'';
      return `<section class="ministry-role-section"><h3><i class="fa ${role.startsWith('SECRETARI')?'fa-clipboard':'fa-users'}" aria-hidden="true"></i> ${esc(data.roles[role]||role)} <span>${items.length} registros</span></h3><details class="ministry-exam-session" ${selectedEvent?'':'open'}><summary><i class="fa fa-calendar-days" aria-hidden="true"></i><strong class="ministry-exam-session-date">${esc(selectedInfo?day(selectedInfo.date):`Ano ${data.year}`)}</strong><span>${esc(selectedInfo?selectedInfo.titulo:'Todos os encontros')}</span><b class="ministry-exam-session-count"><i class="fa fa-circle-check" aria-hidden="true"></i> ${present.length} presentes / ${items.length} registros</b></summary>${tabs}${toolbar}<div class="ministry-exam-table-scroll"><table class="table ministry-exam-table mb-0"><thead>${header}</thead><tbody>${items.map(personRow).join('')}</tbody></table></div><div class="ministry-list-footer" data-list-footer>Mostrando ${items.length} de ${items.length} registros</div></details></section>`;
    };
    $('#ministry-groups').innerHTML=[...grouped].sort(([a],[b])=>a.localeCompare(b,'pt-BR')).map(([city,roles])=>`<details class="ministry-city-group" ${grouped.size===1?'open':''}><summary><span><i class="fa fa-location-dot ministry-city-pin" aria-hidden="true"></i>${esc(city)}</span><small>${[...roles.values()].reduce((n,items)=>n+items.length,0)} registros</small></summary><div class="ministry-role-groups">${[...roles].sort(([a],[b])=>(data.roles[a]||a).localeCompare(data.roles[b]||b,'pt-BR')).map(([role,items])=>renderRole(role,items)).join('')}</div></details>`).join('')||'<p class="events-empty">Nenhuma pessoa para os filtros selecionados.</p>';
    $('#ministry-events-panel').hidden=!data.events.length;
    $('#ministry-events').innerHTML=data.events.map(event=>`<article><div class="ministry-event-top"><span class="ministry-event-date">${day(event.data_evento)}</span><span class="ministry-status ${event.arquivo_sha256?'PRESENTE':'SEM_DADOS'}">${event.arquivo_sha256?'Lista carregada':'Sem lista'}</span></div><h3>${esc(event.titulo)}</h3><p>${esc(event.local)} · ${esc(event.modalidade)}</p><div class="ministry-event-actions"><button class="btn btn-sm btn-primary" type="button" data-event-present="${esc(event.id)}">Ver presentes</button><button class="btn btn-sm btn-white border" type="button" data-event-format="pdf" data-export-event="${esc(event.id)}"><i class="fa fa-file-pdf text-danger me-1" aria-hidden="true"></i>PDF</button><button class="btn btn-sm btn-white border" type="button" data-event-format="excel" data-export-event="${esc(event.id)}"><i class="fa fa-file-excel text-success me-1" aria-hidden="true"></i>Excel</button>${data.can_manage&&!event.arquivo_sha256?`<button class="btn btn-sm btn-outline-primary" type="button" data-event-import="${esc(event.id)}">Carregar lista</button>`:''}</div></article>`).join('');
    $('#ministry-scope').textContent=`${selectedInfo?selectedInfo.titulo+' | '+day(selectedInfo.date):'Todos os eventos do ano'} · Ano ${data.year} · ${multi.labels($('#ministry-city'),'Toda a Regional')} · ${$('#ministry-role').selectedOptions[0].textContent}`;
    if(!data.available)feedback('A consulta dos ensaios e RTs está disponível. Para cadastrar os novos encontros, é necessário aplicar a migração 036 no banco.','warning');
    else if(data.unmatched)feedback(`${data.unmatched} registros de cargos nos ensaios/RTs não têm uma identidade individual inequívoca no cadastro. Eles não foram atribuídos por aproximação.`,'warning');
    else feedback('');
    if($('#ministry-new'))$('#ministry-new').disabled=!data.available;
  }
  async function load(force=false,preloaded=null){
    const current=++version;
    controller?.abort();const currentController=new AbortController();controller=currentController;data=null;
    let timedOut=false;
    let notice=null;
    const refresh=$('#ministry-refresh'),refreshIcon=refresh.querySelector('i');
    const timeout=setTimeout(()=>{timedOut=true;currentController.abort();},60000);
    try{
      if($('#ministry-person-dialog')?.open)$('#ministry-person-dialog').close();
      refresh.disabled=true;refreshIcon?.classList.add('fa-spin');
      $('#ministry-app').setAttribute('aria-busy','true');
      $('#ministry-pdf').disabled=$('#ministry-excel').disabled=true;
      $('#ministry-annual-pdf').disabled=$('#ministry-annual-excel').disabled=true;
      if($('#ministry-import-justifications'))$('#ministry-import-justifications').disabled=true;
      $('#ministry-groups').textContent='Carregando acompanhamento…';$('#ministry-metrics').innerHTML='';$('#ministry-events').innerHTML='';
      const query=params();if(initialEvent)query.set('evento',initialEvent);if(force)query.set('atualizar','1');
      const result=preloaded||await request('/musica/ministerio/api/painel/?'+query,{signal:currentController.signal});
      if(current!==version)return;
      data=result;
      if(result.catalog_events)eventCatalog=result.catalog_events;
      multi.setOptions($('#ministry-city'),data.options.cities,'Toda a Regional');
      const selected=multi.values($('#ministry-common'));
      $('#ministry-common').innerHTML=data.options.commons.map(c=>`<option value="${esc(c.key)}">${esc(c.name)}</option>`).join('');
      multi.setValues($('#ministry-common'),selected);multi.refresh($('#ministry-common'));
      const chosenEvent=initialEvent||$('#ministry-event').value;initialEvent=null;
      $('#ministry-event').innerHTML='<option value="">Visão anual</option>'+eventCatalog.map(event=>`<option value="${esc(event.id)}">${esc(eventLabel(event))}</option>`).join('');
      if(chosenEvent&&!eventCatalog.some(event=>event.id===chosenEvent))$('#ministry-event').add(new Option('Encontro sem pessoas neste recorte',chosenEvent));
      $('#ministry-event').value=chosenEvent;
      if(!document.activeElement?.isSameNode(eventSearch)){const event=eventCatalog.find(e=>e.id===chosenEvent);eventSearch.value=event?eventLabel(event):'Visão anual';}
      render();$('#ministry-pdf').disabled=$('#ministry-excel').disabled=false;
    }catch(error){if(current===version&&(timedOut||error.name!=='AbortError')){data=null;feedback(timedOut?'A consulta demorou além do esperado. Clique em Atualizar para tentar novamente.':error.message);$('#ministry-groups').textContent='Não foi possível carregar o acompanhamento. Use Atualizar para tentar novamente.';}}
    finally{clearTimeout(timeout);notice?.close();if(current===version){$('#ministry-app').setAttribute('aria-busy','false');refresh.disabled=false;refreshIcon?.classList.remove('fa-spin');}}
  }
  async function download(format,overrides={},trigger=null){
    const button=trigger||$(`#ministry-${format}`);if(button.disabled||!data)return;
    if(window.AppExport){const query=params();Object.entries(overrides).forEach(([key,value])=>{query.set(key,value);});return AppExport.download(button,`/musica/ministerio/exportar-${format}/?${query}`,{filename:`Ministerio_${data.year}.${format==='pdf'?'pdf':'xlsx'}`});}
    button.disabled=true;const original=button.innerHTML;button.textContent='Gerando…';
    try{
      const query=params();Object.entries(overrides).forEach(([key,value])=>{query.set(key,value);});
      const response=await fetch(`/musica/ministerio/exportar-${format}/?${query}`,{cache:'no-store'});
      if(!response.ok||response.redirected)throw Error('Não foi possível exportar o acompanhamento.');
      const url=URL.createObjectURL(await response.blob());
      const link=document.createElement('a');link.href=url;
      link.download=decodeURIComponent(response.headers.get('Content-Disposition')?.match(/filename\*=UTF-8''([^;]+)/i)?.[1]||response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1]||'')||`Ministerio_${data.year}.${format==='pdf'?'pdf':'xlsx'}`;
      link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(error){feedback(error.message);}finally{button.innerHTML=original;button.disabled=!data;}
  }
  $('#ministry-pdf').onclick=()=>download('pdf');$('#ministry-excel').onclick=()=>download('excel');
  $('#ministry-annual').onclick=()=>{initialEvent=null;$('#ministry-role').value='ENCARREGADO_LOCAL';$('#ministry-kind').value='';$('#ministry-state').value='';chooseEvent('');};
  for(const format of ['pdf','excel'])$('#ministry-annual-'+format).onclick=()=>download(format,{evento:'',visao:'anual',cargo:'ENCARREGADO_LOCAL',tipo:'',situacao:''},$('#ministry-annual-'+format));
  $('#ministry-refresh').onclick=()=>load(true);
  ['#ministry-role','#ministry-common','#ministry-state'].forEach(selector=>$(selector).addEventListener('change',()=>load()));
  $('#ministry-year').addEventListener('change',()=>{$('#ministry-event').value='';initialEvent=null;void loadCatalog();});
  $('#ministry-kind').addEventListener('change',()=>load());
  eventSearch.addEventListener('focus',()=>{eventSearch.select();eventChoices();});
  eventSearch.addEventListener('click',()=>{if(eventResults.hidden)eventChoices();});
  eventSearch.addEventListener('input',()=>eventChoices(eventSearch.value));
  eventSearch.addEventListener('keydown',event=>{if(event.key==='ArrowDown'){event.preventDefault();if(eventResults.hidden)eventChoices();eventResults.querySelector('[data-pick]')?.focus();}else if(event.key==='Escape'){eventResults.hidden=true;eventSearch.setAttribute('aria-expanded','false');}});
  eventResults.addEventListener('keydown',event=>{if(!['ArrowDown','ArrowUp','Escape'].includes(event.key))return;event.preventDefault();if(event.key==='Escape'){eventSearch.focus();eventResults.hidden=true;eventSearch.setAttribute('aria-expanded','false');return;}const options=[...eventResults.querySelectorAll('[data-pick]')],index=options.indexOf(document.activeElement);options[(index+(event.key==='ArrowDown'?1:-1)+options.length)%options.length]?.focus();});
  eventResults.addEventListener('click',e=>{const button=e.target.closest('[data-pick]');if(button)chooseEvent(button.dataset.pick);});
  document.addEventListener('click',e=>{if(!e.target.closest('.ministry-event-picker')){eventResults.hidden=true;eventSearch.setAttribute('aria-expanded','false');}});

  $('#ministry-cities').onclick=event=>{const button=event.target.closest('[data-city]');if(button){multi.setValues($('#ministry-city'),button.dataset.city?[button.dataset.city]:[]);multi.refresh($('#ministry-city'));multi.clear($('#ministry-common'));void load();}};
  $('#ministry-city').addEventListener('change',()=>{multi.clear($('#ministry-common'));void load();});
  let timer;$('#ministry-search').oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>load(),350);};
  $('#ministry-clear').onclick=()=>{multi.clear($('#ministry-city'));multi.clear($('#ministry-common'));$('#ministry-role').value='ENCARREGADO_LOCAL';$('#ministry-event').value=$('#ministry-state').value=$('#ministry-kind').value=$('#ministry-search').value='';void load();};
  const onPersonAction=event=>{
    const person=event.target.closest('[data-person]');
    if(person){
      const index=Number(person.dataset.person),row=data.rows[index],history=$('#ministry-person-history');
      $('#ministry-person-title').textContent=row.nome;history.innerHTML=details(row,index);
      history.querySelectorAll('[data-review]').forEach(button=>{
        const [rowIndex,cellIndex]=button.dataset.review.split(':').map(Number);
        if(data.rows[rowIndex]?.cells[cellIndex]?.can_review===false)button.remove();
      });
      $('#ministry-person-dialog').showModal();
    }
    const button=event.target.closest('[data-review]');
    if(button){const [rowIndex,cellIndex]=button.dataset.review.split(':').map(Number);const row=data.rows[rowIndex];const cell=row.cells[cellIndex];review={...cell,person_key:cell.person_key||row.key};$('#review-person').textContent=row.nome;$('#review-context').textContent=eventLabel(cell);$('#review-state').value=cell.situacao;$('#review-note').value=cell.observacoes||'';$('#review-error').textContent='';$('#ministry-review-dialog').showModal();}
  };
  function updateSelection(group){const checked=[...group.querySelectorAll('[data-select-person]:checked')];const count=group.querySelector('[data-selection-count]');const button=group.querySelector('[data-delete-selected]');if(count)count.textContent=`${checked.length} selecionado(s)`;if(button)button.disabled=!checked.length;}
  function confirmDelete(indexes,whole=false){deleteTargets=[...new Set(indexes)];if(!deleteTargets.length)return;$('#ministry-delete-context').textContent=whole?`Excluir todas as ${deleteTargets.length} registros deste encontro neste município e cargo? Os registros originais serão preservados.`:deleteTargets.length===1?`Excluir o registro de ${data.rows[deleteTargets[0]].nome} neste encontro?`:`Excluir ${deleteTargets.length} registros selecionados neste encontro?`;$('#ministry-delete-error').textContent='';$('#ministry-delete-dialog').showModal();}
  $('#ministry-groups').onchange=event=>{if(event.target.matches('[data-select-person]'))updateSelection(event.target.closest('.ministry-exam-session'));};
  $('#ministry-groups').onclick=event=>{
    const button=event.target.closest('[data-header-export]');if(button){void download('pdf',{evento:button.dataset.headerExport,situacao:'',tipo:'',busca:''},button);return;}
    const group=event.target.closest('.ministry-exam-session');
    const tab=event.target.closest('[data-status-tab]');if(tab&&group){const state=tab.dataset.statusTab;group.querySelectorAll('[data-status-tab]').forEach(item=>{item.classList.toggle('active',item===tab);item.setAttribute('aria-pressed',String(item===tab));});let visible=0;group.querySelectorAll('tbody tr[data-row-status]').forEach(row=>{row.hidden=!!state&&row.dataset.rowStatus!==state;if(!row.hidden)visible++;const checkbox=row.querySelector('[data-select-person]');if(row.hidden&&checkbox)checkbox.checked=false;});group.querySelector('[data-list-footer]').textContent=`Mostrando ${visible} de ${group.querySelectorAll('tbody tr[data-row-status]').length} registros`;updateSelection(group);return;}
    if(event.target.closest('[data-select-group]')&&group){group.querySelectorAll('tbody tr:not([hidden]) [data-select-person]').forEach(box=>box.checked=true);updateSelection(group);return;}
    if(event.target.closest('[data-clear-group]')&&group){group.querySelectorAll('[data-select-person]').forEach(box=>box.checked=false);updateSelection(group);return;}
    if(event.target.closest('[data-delete-selected]')&&group){confirmDelete([...group.querySelectorAll('[data-select-person]:checked')].map(box=>Number(box.dataset.selectPerson)));return;}
    if(event.target.closest('[data-delete-event]')&&group){confirmDelete([...group.querySelectorAll('[data-select-person]')].map(box=>Number(box.dataset.selectPerson)),true);return;}
    const deletion=event.target.closest('[data-delete-person]');if(deletion){confirmDelete([Number(deletion.dataset.deletePerson)]);return;}
    onPersonAction(event);
  };$('#ministry-person-history').onclick=onPersonAction;
  $('#ministry-delete-confirm').onclick=async()=>{
    const button=$('#ministry-delete-confirm');if(button.disabled)return;
    button.disabled=true;const original=button.innerHTML;
    button.innerHTML='<i class="fa fa-circle-notch fa-spin" aria-hidden="true"></i> Excluindo...';
    try{
      const eventId=$('#ministry-event').value;
      const result=await post('excluir',{event_id:eventId,person_keys:deleteTargets.map(index=>data.rows[index].key)});
      $('#ministry-delete-dialog').close();await load();
      const failed=result.failed||[];
      window.AppFeedback.show({type:failed.length?'warning':'success',title:failed.length?'Exclus\u00e3o parcial':'Registros exclu\u00eddos',
        message:failed.length?`${result.excluded} exclu\u00eddos. N\u00e3o foi poss\u00edvel excluir: ${failed.join(', ')}. Atualize e tente novamente.`:'Os nomes foram retirados deste encontro. Os registros originais e a auditoria foram preservados.',toast:true});
    }catch(error){window.AppFeedback.show({type:'error',title:'N\u00e3o foi poss\u00edvel excluir',message:error.message,toast:true});}
    finally{button.disabled=false;button.innerHTML=original;}
  };
  document.querySelectorAll('[data-close]').forEach(button=>button.onclick=()=>$('#'+button.dataset.close).close());
  const reviewDialog=$('#ministry-review-dialog');
  reviewDialog.addEventListener('cancel',event=>{if($('#review-save').disabled)event.preventDefault();});
  $('#ministry-review-form').onsubmit=async event=>{
    event.preventDefault();
    const button=$('#review-save');if(button.disabled||!review)return;
    const state=$('#review-state'),note=$('#review-note');
    if(state.value==='JUSTIFICOU'&&!note.value.trim()){$('#review-error').textContent='Informe a justificativa antes de salvar.';note.focus();return;}
    const original=button.innerHTML;
    const controls=[...reviewDialog.querySelectorAll('button,select,textarea')];
    controls.forEach(control=>control.disabled=true);button.setAttribute('aria-busy','true');
    button.innerHTML='<i class="fa fa-circle-notch fa-spin" aria-hidden="true"></i> Salvando…';
    $('#review-error').textContent='';
    try{
      await post('conferir',{...review,situacao:state.value,observacoes:note.value});
      reviewDialog.close();
      window.AppFeedback.show({type:'success',title:'Conferência salva',message:'A participação foi registrada. O acompanhamento será atualizado.',toast:true});
      void load();
    }catch(error){
      $('#review-error').textContent=error.message;
      window.AppFeedback.show({type:'error',title:'Não foi possível confirmar a gravação',message:error.message,toast:true});
    }finally{controls.forEach(control=>control.disabled=false);button.removeAttribute('aria-busy');button.innerHTML=original;}
  };
  function clearPreview(){previewVersion++;preview=null;$('#meeting-preview-result').innerHTML='';$('#meeting-file').value='';$('#meeting-complete').checked=false;}
  function openEvent(event=null){
    if(!data)return;targetEvent=event;$('#ministry-event-form').reset();clearPreview();$('#meeting-error').textContent='';
    $('#meeting-cities').innerHTML=data.options.cities.map(city=>`<option value="${esc(city)}" selected>${esc(city)}</option>`).join('');
    $('#meeting-roles').querySelectorAll('option').forEach(option=>option.selected=option.value==='ENCARREGADO_LOCAL');
    for(const [id,field] of [['title','titulo'],['date','data_evento'],['kind','tipo'],['mode','modalidade'],['place','local'],['family','familia']]){
      $(`#meeting-${id}`).disabled=!!event;if(event)$(`#meeting-${id}`).value=event[field];
    }
    $('#meeting-cities').disabled=$('#meeting-roles').disabled=!!event;
    if(event){[...$('#meeting-cities').options].forEach(o=>o.selected=event.municipios.includes(o.value));[...$('#meeting-roles').options].forEach(o=>o.selected=event.cargos.includes(o.value));}
    $('#ministry-event-dialog').showModal();
  }
  if($('#ministry-new'))$('#ministry-new').onclick=()=>openEvent();
  $('#ministry-events').onclick=event=>{
    const importer=event.target.closest('[data-event-import]');if(importer)openEvent(data.events.find(e=>e.id===importer.dataset.eventImport));
    const exporter=event.target.closest('[data-event-format]');if(exporter)void download(exporter.dataset.eventFormat,{evento:exporter.dataset.exportEvent,situacao:'',tipo:'',busca:''},exporter);
    const present=event.target.closest('[data-event-present]');if(present){$('#ministry-event').value=present.dataset.eventPresent;$('#ministry-state').value='PRESENTE';$('#ministry-kind').value=$('#ministry-search').value='';void load();}
  };
  $('#meeting-file').onchange=()=>{previewVersion++;preview=null;$('#meeting-preview-result').innerHTML='';$('#meeting-complete').checked=false;};
  $('#meeting-preview').onclick=async()=>{
    const file=$('#meeting-file').files[0];if(!file){$('#meeting-error').textContent='Selecione a planilha.';return;}
    const currentPreview=++previewVersion;$('#meeting-preview').disabled=true;$('#meeting-error').textContent='';
    try{
      const body=new FormData();body.append('arquivo',file);body.append('ano',$('#ministry-year').value);body.append('evento',$('#ministry-event').value);
      const result=await request('/musica/ministerio/api/previa/',{method:'POST',headers:{'X-CSRFToken':csrf()},body});
      if(currentPreview!==previewVersion)return;
      if(result.kind==='justificativas')throw Error('Use o bot\u00e3o Importar justificativas para incluir esta lista no encontro selecionado.');
      preview=result;
      const cities=new Set(preview.rows.map(row=>row.municipio)),roles=new Set(preview.rows.flatMap(row=>row.roles));
      if(!targetEvent){
        [...$('#meeting-cities').options].forEach(option=>option.selected=cities.has(option.value));
        [...$('#meeting-roles').options].forEach(option=>option.selected=roles.has(option.value));
        if(preview.suggested_date)$('#meeting-date').value=preview.suggested_date;
      }
      $('#meeting-preview-result').innerHTML=`<p><b>${preview.count} registros.</b> Confira cada vínculo antes de salvar.${preview.duplicates.length?' Há nomes repetidos na mesma comum; confira as duplicidades.':''}</p><div class="ministry-preview-scroll"><table class="table"><thead><tr><th>Nome / cargo</th><th>Comum de origem</th><th>Identidade individual</th></tr></thead><tbody>${preview.rows.map(row=>`<tr data-import-row="${row.row}"><td>${esc(row.nome)}<small class="d-block">${row.roles.map(role=>esc(data.roles[role])).join(' / ')}</small></td><td>${row.common_resolved?esc(row.comum):`<select class="form-select" data-import-common><option value="">Selecione a comum</option>${preview.commons.map(c=>`<option value="${esc(c.key)}">${esc(c.key)} · ${esc(c.city)}</option>`).join('')}</select>`}</td><td><select class="form-select" data-import-key><option value="">Selecione a identidade</option>${row.candidates.map(p=>`<option value="${esc(p.key)}" ${row.candidates.length===1?'selected':''}>${esc(p.nome)} · Cadastro existente</option>`).join('')}<option value="${esc(row.source_key)}" ${row.candidates.length===0?'selected':''}>Manter identidade própria desta lista</option></select></td></tr>`).join('')}</tbody></table></div>`;
    }catch(error){if(currentPreview===previewVersion){preview=null;$('#meeting-error').textContent=error.message;}}finally{$('#meeting-preview').disabled=false;}
  };
  $('#ministry-event-form').onsubmit=async event=>{
    event.preventDefault();$('#meeting-error').textContent='';
    if($('#meeting-file').files.length&&!preview){$('#meeting-error').textContent='Confira a planilha antes de salvar.';return;}
    $('#meeting-save').disabled=true;
    try{
      const raw={titulo:$('#meeting-title').value,data_evento:$('#meeting-date').value,tipo:$('#meeting-kind').value,
        modalidade:$('#meeting-mode').value,local:$('#meeting-place').value,familia:$('#meeting-family').value,
        municipios:values($('#meeting-cities')),cargos:values($('#meeting-roles')),conferido:$('#meeting-confirmed').checked,
        lista_completa:$('#meeting-complete').checked,token:preview?.token,event_id:targetEvent?.id,
        mappings:[...document.querySelectorAll('[data-import-row]')].map(row=>({row:Number(row.dataset.importRow),key:row.querySelector('[data-import-key]').value,common:row.querySelector('[data-import-common]')?.value}))};
      const result=await post('salvar',raw);$('#ministry-event-dialog').close();$('#ministry-year').value=raw.data_evento.slice(0,4);await load(true);
      feedback(result.existing?'A lista já estava importada. Nenhum encontro foi duplicado.':'Encontro salvo com histórico individual e autoria.','success');
    }catch(error){$('#meeting-error').textContent=error.message;}finally{$('#meeting-save').disabled=false;}
  };
  let justificationPreview=null,justificationEvent=null,justificationPreviewVersion=0;
  const justificationDialog=$('#ministry-justifications-dialog'),justificationSave=$('#justifications-save');
  const resetJustifications=()=>{justificationPreviewVersion++;justificationPreview=null;justificationSave.disabled=true;$('#justifications-preview-result').innerHTML='';$('#justifications-error').textContent='';$('#justifications-confirmed').checked=false;};
  if($('#ministry-import-justifications'))$('#ministry-import-justifications').onclick=()=>{
    if(!data||!$('#ministry-event').value)return;
    justificationEvent=$('#ministry-event').value;$('#ministry-justifications-form').reset();resetJustifications();
    $('#justifications-event').textContent=eventSearch.value;justificationDialog.showModal();
  };
  $('#justifications-file').onchange=resetJustifications;
  $('#justifications-preview').onclick=async()=>{
    const file=$('#justifications-file').files[0];if(!file){$('#justifications-error').textContent='Selecione a planilha.';return;}
    const button=$('#justifications-preview'),original=button.innerHTML,current=++justificationPreviewVersion;
    button.disabled=true;button.innerHTML='<i class="fa fa-circle-notch fa-spin" aria-hidden="true"></i> Conferindo...';
    justificationPreview=null;justificationSave.disabled=true;$('#justifications-error').textContent='';
    try{
      const body=new FormData();body.append('arquivo',file);body.append('ano',$('#ministry-year').value);body.append('evento',$('#ministry-event').value);
      const result=await request('/musica/ministerio/api/previa/',{method:'POST',headers:{'X-CSRFToken':csrf()},body});
      if(current!==justificationPreviewVersion)return;
      if(result.kind!=='justificativas')throw Error('Selecione uma lista com a coluna Justificativa.');
      justificationPreview=result;
      const unresolved=result.rows.some(row=>!row.common_resolved||row.candidates.length!==1);
      $('#justifications-preview-result').innerHTML=`<p><strong>${result.count} justificativas.</strong> ${unresolved?'Existem nomes ou comuns sem um cadastro \u00fanico. Corrija a planilha antes de importar.':'Nomes e comuns identificados no cadastro.'}</p><div class="ministry-preview-scroll"><table class="table"><thead><tr><th>Comum</th><th>Nome / cargo</th><th>Justificativa</th><th>Confer\u00eancia</th></tr></thead><tbody>${result.rows.map(row=>`<tr><td>${esc(row.comum)}</td><td>${esc(row.nome)}<small class="d-block">${row.roles.map(role=>esc(data.roles[role]||role)).join(' / ')}</small></td><td>${esc(row.observacoes)}</td><td>${row.common_resolved&&row.candidates.length===1?'Identificado':'Revisar cadastro'}</td></tr>`).join('')}</tbody></table></div>`;
      justificationSave.disabled=unresolved||!!result.duplicates.length;
      if(result.duplicates.length)$('#justifications-error').textContent='Remova os nomes repetidos antes de importar.';
    }catch(error){if(current===justificationPreviewVersion)$('#justifications-error').textContent=error.message;}
    finally{button.disabled=false;button.innerHTML=original;}
  };
  justificationDialog.addEventListener('cancel',event=>{if(justificationSave.getAttribute('aria-busy')==='true')event.preventDefault();});
  $('#ministry-justifications-form').onsubmit=async event=>{
    event.preventDefault();if(!justificationPreview||justificationSave.disabled)return;
    const original=justificationSave.innerHTML,controls=[...justificationDialog.querySelectorAll('button,input')];
    controls.forEach(control=>control.disabled=true);justificationSave.setAttribute('aria-busy','true');
    justificationSave.innerHTML='<i class="fa fa-circle-notch fa-spin" aria-hidden="true"></i> Salvando justificativas...';
    try{
      const result=await post('justificativas',{event_id:justificationEvent,token:justificationPreview.token,conferido:true});
      const message=`${result.saved.length} justificativas salvas. ${result.existing.length} j\u00e1 registradas.${result.conflicts.length?' Presen\u00e7a preservada: '+result.conflicts.join(', ')+'.':''}${result.errors.length?' N\u00e3o foi poss\u00edvel salvar: '+result.errors.join(', ')+'. Confira a planilha novamente para tentar estes registros.':''}`;
      if(!result.errors.length)justificationDialog.close();else $('#justifications-error').textContent=message;
      window.AppFeedback.show({type:result.errors.length||result.conflicts.length?'warning':'success',title:'Importa\u00e7\u00e3o de justificativas',message,toast:true});
      void load();
    }catch(error){$('#justifications-error').textContent=error.message;window.AppFeedback.show({type:'error',title:'Importa\u00e7\u00e3o n\u00e3o conclu\u00edda',message:error.message,toast:true});}
    finally{controls.forEach(control=>control.disabled=false);justificationSave.innerHTML=original;justificationSave.removeAttribute('aria-busy');justificationPreview=null;justificationSave.disabled=true;}
  };
  async function loadCatalog(){const catalogController=new AbortController();const timeout=setTimeout(()=>catalogController.abort(),18000);try{const query=new URLSearchParams({ano:$('#ministry-year').value});const result=await request('/musica/ministerio/api/eventos/?'+query,{signal:catalogController.signal});eventCatalog=result.events||[];const requested=initialEvent;const chosen=requested&&eventCatalog.some(event=>event.id===requested)?requested:'';initialEvent=null;$('#ministry-event').innerHTML='<option value="">Visão anual</option>'+eventCatalog.map(event=>`<option value="${esc(event.id)}">${esc(eventLabel(event))}</option>`).join('');$('#ministry-event').value=chosen;const selected=eventCatalog.find(event=>event.id===chosen);eventSearch.value=selected?eventLabel(selected):'Visão anual';await load();}catch(error){feedback(error.name==='AbortError'?'A consulta de eventos demorou além do esperado. Clique em Atualizar para tentar novamente.':error.message);$('#ministry-groups').textContent='Não foi possível carregar os eventos. Use Atualizar para tentar novamente.';}finally{clearTimeout(timeout);}}
  void loadCatalog();
})();
