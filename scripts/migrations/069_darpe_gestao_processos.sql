-- Gestão administrativa com revisão concorrente e exclusão lógica auditada.
begin;
alter table public.darpe_inscricoes add column if not exists management_revision integer not null default 0,
 add column if not exists deleted_at timestamptz;
alter table public.darpe_cadastro add column if not exists management_revision integer not null default 0,
 add column if not exists deleted_at timestamptz,
 add column if not exists dados_administrativos jsonb not null default '{}',
 add column if not exists darpe_musico boolean not null default false,
 add column if not exists darpe_organista boolean not null default false;

-- Preserva a proteção dos snapshots fora da RPC administrativa restrita.
do $$ declare definition text; begin
 select pg_get_functiondef('public.darpe_inscricao_preservar_ficha()'::regprocedure) into definition;
 if position('app.darpe_management' in definition)=0 then
  definition:=regexp_replace(definition,'begin',
   E'begin\n if current_setting(''app.darpe_management'',true)=''authorized'' then return new; end if;', 'i');
  execute definition;
 end if;
end; $$;

create or replace function public.darpe_gerir_processo(
 p_kind text,p_target uuid,p_action text,p_changes jsonb,p_revision integer,
 p_actor text,p_nome text,p_scope jsonb) returns jsonb
language plpgsql security definer set search_path=public as $$
declare item public.darpe_inscricoes; member public.darpe_cadastro; related public.darpe_inscricoes; before_row jsonb; after_data jsonb;
 city_name text; common_name text; revision integer; canonical_id uuid; key text; value jsonb;
 allowed text[]:=array['nome_completo','cpf','rg','nivel_sam','instrumento_oficializado','data_nascimento','sexo','estado_civil',
 'data_batismo','logradouro','numero','complemento','bairro','cidade_endereco','uf','cep','ddd','telefone',
 'whatsapp_secretario','declaracao_local','declaracao_data','anciao','cooperador','encarregado_regional','encarregado_local',
 'darpe_ministerio','darpe_atendente','darpe_colaborador','darpe_encarregado','darpe_musico','darpe_organista','darpe_grupo_canto'];
begin
 if coalesce(btrim(p_actor),'')='' or coalesce(btrim(p_nome),'')='' then raise exception 'Autoria inválida.';end if;
 if p_action not in ('editar','excluir') or jsonb_typeof(p_changes)<>'object' or p_revision is null then
  raise exception 'Operação inválida.';end if;
 if p_kind='inscricao' then
  select * into item from darpe_inscricoes where id=p_target for update;
  if not found or item.deleted_at is not null then raise exception 'Ficha não encontrada.';end if;
  before_row:=to_jsonb(item);city_name:=item.cidade;common_name:=item.comum;revision:=item.management_revision;
  canonical_id:=item.cadastro_id;
 else
  if p_kind<>'cadastro' then raise exception 'Origem inválida.';end if;
  select * into member from darpe_cadastro where id=p_target for update;
  if not found or member.deleted_at is not null then raise exception 'Cadastro não encontrado.';end if;
  before_row:=to_jsonb(member);city_name:=member.cidade;common_name:=member.comum_congregacao;
  revision:=member.management_revision;canonical_id:=p_target;
 end if;
 if not darpe_ficha_scope(p_scope,city_name,common_name) then raise exception 'Fora do escopo territorial.';end if;
 if revision<>p_revision then raise exception 'O cadastro foi atualizado por outro usuário. Atualize e tente novamente.';end if;
 for key,value in select * from jsonb_each(p_changes) loop
  if not key=any(allowed) then raise exception 'Campo administrativo inválido.';end if;
  if key like 'darpe_%' then
   if jsonb_typeof(value)<>'boolean' then raise exception 'Função inválida.';end if;
  elsif jsonb_typeof(value)='null' and key in ('data_nascimento','data_batismo','declaracao_data') then null;
  elsif jsonb_typeof(value)<>'string' or length(value#>>'{}')>180 then raise exception 'Valor inválido.';
  end if;
 end loop;
 after_data:=(case when p_kind='inscricao' then item.dados else before_row||member.dados_administrativos end)||p_changes;
 if p_action='editar' then
  if btrim(coalesce(after_data->>'nome_completo',''))='' then raise exception 'Informe o nome completo.';end if;
  if coalesce((after_data->>'darpe_musico')::boolean,false) and coalesce((after_data->>'darpe_organista')::boolean,false) then
   raise exception 'Selecione Músico ou Organista, nunca as duas funções.';end if;
  after_data:=after_data||jsonb_build_object('darpe_musico_organista',
   (not (p_changes ?| array['darpe_musico','darpe_organista']) and coalesce((after_data->>'darpe_musico_organista')::boolean,false))
   or coalesce((after_data->>'darpe_musico')::boolean,false) or coalesce((after_data->>'darpe_organista')::boolean,false));
  if coalesce((after_data->>'darpe_organista')::boolean,false) then after_data:=after_data||'{"funcao":"organista"}'::jsonb;
  elsif coalesce((after_data->>'darpe_musico')::boolean,false) then after_data:=after_data||'{"funcao":"musico"}'::jsonb;
  elsif coalesce((after_data->>'darpe_encarregado')::boolean,false) then after_data:=after_data||'{"funcao":"encarregado"}'::jsonb;
  elsif p_changes ?| array['darpe_musico','darpe_organista'] then after_data:=after_data||'{"funcao":null}'::jsonb; end if;
  if p_changes ?| array['nome_completo','nivel_sam','instrumento_oficializado'] then
   after_data:=after_data||'{"pessoa_id":null,"sam_origem":"CONFERENCIA_ADMINISTRATIVA"}'::jsonb;
  end if;
 end if;
 if p_kind='inscricao' and canonical_id is null then
  select id into canonical_id from darpe_cadastro where cpf=item.cpf and cidade=city_name
    and darpe_ficha_common(comum_congregacao)=darpe_ficha_common(common_name) and deleted_at is null;
  if canonical_id is null and (select count(*) from darpe_cadastro where cpf is null
    and darpe_ficha_norm(nome_completo)=darpe_ficha_norm(item.nome_completo)
    and darpe_ficha_norm(cidade)=darpe_ficha_norm(city_name)
    and darpe_ficha_common(comum_congregacao)=darpe_ficha_common(common_name) and deleted_at is null)=1 then
   select id into canonical_id from darpe_cadastro where cpf is null
    and darpe_ficha_norm(nome_completo)=darpe_ficha_norm(item.nome_completo)
    and darpe_ficha_norm(cidade)=darpe_ficha_norm(city_name)
    and darpe_ficha_common(comum_congregacao)=darpe_ficha_common(common_name) and deleted_at is null;
  end if;
 end if;
 if canonical_id is not null then
  select * into member from darpe_cadastro where id=canonical_id for update;
  if not found or not darpe_ficha_scope(p_scope,member.cidade,member.comum_congregacao)
   or darpe_ficha_common(member.comum_congregacao)<>darpe_ficha_common(common_name)
   or darpe_ficha_norm(member.cidade)<>darpe_ficha_norm(city_name) then raise exception 'Cadastro vinculado fora do escopo.';end if;
 end if;
 insert into darpe_inscricoes_auditoria(inscricao_id,cadastro_id,documento_id,action,actor_id,actor_name,details)
 values(case when p_kind='inscricao' then p_target end,canonical_id,
  nullif(before_row->>'documento_id','')::uuid,p_action,p_actor,p_nome,
  jsonb_build_object('before',before_row,'changes',p_changes,'revision',revision,'linked_before',case when canonical_id is not null then to_jsonb(member) end));
 perform set_config('app.darpe_management','authorized',true);
 if p_kind='inscricao' then
  if p_action='editar' then
   update darpe_inscricoes set dados=after_data,nome_completo=after_data->>'nome_completo',cpf=after_data->>'cpf',cadastro_id=canonical_id,
    management_revision=management_revision+1,payload_hash=replace(gen_random_uuid()::text||gen_random_uuid()::text,'-',''),
    status='PENDENTE',inscricao_status='PENDENTE_DOCUMENTO',documento_id=null,
    concluido_at=null,concluido_by=null,concluido_by_name=null,reviewed_at=null,reviewed_by=null,reviewed_by_name=null,observacao='' where id=p_target;
  else
   update darpe_inscricoes set deleted_at=now(),management_revision=management_revision+1,
    status='DEVOLVIDA',inscricao_status='DEVOLVIDA',reviewed_at=now(),reviewed_by=p_actor,reviewed_by_name=p_nome,
    observacao='Registro excluído da lista pela administração.' where id=p_target;
  end if;
 end if;
 if canonical_id is not null then
  if p_action='editar' then
   -- O snapshot anterior e os documentos permanecem na auditoria. A ficha corrigida exige nova conferência.
   member:=jsonb_populate_record(member,p_changes||jsonb_build_object('darpe_musico_organista',after_data->'darpe_musico_organista'));
   update darpe_cadastro set nome_completo=member.nome_completo,cpf=member.cpf,rg=member.rg,
    dados_administrativos=coalesce(dados_administrativos,'{}')||
     (select coalesce(jsonb_object_agg(k,v),'{}') from jsonb_each(p_changes) as entry(k,v)
      where k in ('nivel_sam','cidade_endereco','whatsapp_secretario','anciao','cooperador','encarregado_regional','encarregado_local')),
    instrumento_oficializado=member.instrumento_oficializado,data_nascimento=member.data_nascimento,sexo=member.sexo,
    estado_civil=member.estado_civil,data_batismo=member.data_batismo,logradouro=member.logradouro,numero=member.numero,
    complemento=member.complemento,bairro=member.bairro,uf=member.uf,cep=member.cep,ddd=member.ddd,telefone=member.telefone,
    darpe_ministerio=member.darpe_ministerio,darpe_atendente=member.darpe_atendente,darpe_colaborador=member.darpe_colaborador,
    darpe_encarregado=member.darpe_encarregado,darpe_musico=member.darpe_musico,darpe_organista=member.darpe_organista,
    darpe_musico_organista=member.darpe_musico_organista,darpe_grupo_canto=member.darpe_grupo_canto,
    declaracao_local=member.declaracao_local,declaracao_data=member.declaracao_data,
    status=case when inscricao_status='CONCLUIDO' then 'INATIVO' else status end,
    cadastro_pendente_ativacao=cadastro_pendente_ativacao or inscricao_status='CONCLUIDO',
    inscricao_status='PENDENTE_DOCUMENTO',documento_id=null,concluido_at=null,concluido_by=null,concluido_by_name=null,
    management_revision=management_revision+1,updated_by_user_id=p_actor,updated_by_name=p_nome where id=canonical_id;
  else
   update darpe_cadastro set deleted_at=now(),management_revision=management_revision+1,
    status='INATIVO',cadastro_pendente_ativacao=true,inscricao_status='DEVOLVIDA' where id=canonical_id;
  end if;
 end if;
 if p_action='excluir' then
  for related in select * from darpe_inscricoes where deleted_at is null
   and (p_kind<>'inscricao' or id<>p_target)
   and darpe_ficha_norm(cidade)=darpe_ficha_norm(city_name)
   and darpe_ficha_common(comum)=darpe_ficha_common(common_name)
   and ((canonical_id is not null and cadastro_id=canonical_id)
    or cpf=coalesce(item.cpf,member.cpf)) for update loop
   insert into darpe_inscricoes_auditoria(inscricao_id,cadastro_id,documento_id,action,actor_id,actor_name,details)
    values(related.id,canonical_id,related.documento_id,'excluir',p_actor,p_nome,jsonb_build_object('before',to_jsonb(related),'related_to',p_target));
   update darpe_inscricoes set deleted_at=now(),management_revision=management_revision+1,
    status='DEVOLVIDA',inscricao_status='DEVOLVIDA',reviewed_at=now(),reviewed_by=p_actor,reviewed_by_name=p_nome,
    observacao='Registro excluído da lista pela administração.' where id=related.id;
  end loop;
 end if;
 perform set_config('app.darpe_management','',true);
 return jsonb_build_object('revision',revision+1,'deleted',p_action='excluir');
end; $$;
revoke all on function public.darpe_gerir_processo(text,uuid,text,jsonb,integer,text,text,jsonb) from public,anon,authenticated;
grant execute on function public.darpe_gerir_processo(text,uuid,text,jsonb,integer,text,text,jsonb) to service_role;
-- Uma nova ficha assinada pode reaproveitar o mesmo CPF sem duplicar a pessoa arquivada.
do $$ declare definition text; begin
 select pg_get_functiondef('public.darpe_concluir_inscricao(text,uuid,uuid,boolean,text,text,jsonb)'::regprocedure) into definition;
 if position('deleted_at=null' in definition)=0 then
  definition:=regexp_replace(definition,'update darpe_cadastro set','update darpe_cadastro set deleted_at=null,','gi');
  execute definition;
 end if;
end; $$;
notify pgrst,'reload schema';
commit;
