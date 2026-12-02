(() => {
 'use strict';
 if(!location.pathname.startsWith('/darpe/cadastros/'))return;
 const labels={PENDENTE_DOCUMENTO:'Aguardando ficha assinada',DOCUMENTO_RECEBIDO:'Conferir assinaturas',CONCLUIDO:'Cadastro concluído'};
 document.addEventListener('darpe:record-open',event=>{
  document.querySelector('#cadastro-signed-file')?.remove();const row=event.detail,host=document.querySelector('#form-fields');if(!host)return;
  const panel=document.createElement('div');panel.id='cadastro-signed-file';panel.className='col-12';
  const title=document.createElement('h3');title.className='fs-6 text-primary mt-3';title.textContent='Ficha de inscrição digitalizada';
  const status=document.createElement('p');status.className='small text-muted';status.textContent=row.id?(labels[row.inscricao_status]||labels.PENDENTE_DOCUMENTO):'Salve os dados iniciais para anexar a ficha. O cadastro ficará aguardando o documento assinado.';panel.append(title,status);
  if(row.id){const button=document.createElement('button');button.type='button';button.className='btn btn-primary';button.innerHTML='<i class="fa fa-file-arrow-up me-1" aria-hidden="true"></i>Ficha digitalizada e assinaturas';button.addEventListener('click',()=>DarpeSignedFicha.open(row,()=>document.dispatchEvent(new CustomEvent('darpe:ficha-updated'))));panel.append(button);}host.append(panel);
 });
 document.addEventListener('click',async event=>{const button=event.target.closest('[data-ficha-id]');if(!button||button.disabled)return;button.disabled=true;try{const response=await fetch(`/darpe/api/cadastros/${button.dataset.fichaId}/`,{cache:'no-store'}),data=await response.json();if(!response.ok)throw Error(data.error||'Não foi possível consultar o cadastro.');DarpeSignedFicha.open(data.item,()=>document.dispatchEvent(new CustomEvent('darpe:ficha-updated')));}catch(error){AppFeedback.show({type:'error',toast:true,title:'Ficha do DARPE',message:error.message});}finally{button.disabled=false;}});
})();
