-- Complemento independente para sessões privadas, idempotência e PDFs do app mobile.
begin;
alter table public.darpe_inscricoes
    add column if not exists owner_session uuid,
    add column if not exists request_key uuid,
    add column if not exists payload_hash text,
    add column if not exists pdf_status text check (pdf_status in ('PROCESSING','READY','FAILED')),
    add column if not exists pdf_path text,
    add column if not exists pdf_sha256 text;
create unique index if not exists darpe_inscricoes_mobile_request
    on public.darpe_inscricoes (owner_session, request_key) where owner_session is not null;
create index if not exists darpe_inscricoes_mobile_history
    on public.darpe_inscricoes (owner_session, created_at desc) where owner_session is not null;

create or replace function public.darpe_inscricao_preservar_ficha()
returns trigger language plpgsql set search_path = public as $$
declare review_changed boolean; pdf_changed boolean;
begin
    if (to_jsonb(new) - array['status','observacao','reviewed_at','reviewed_by','reviewed_by_name','pdf_status','pdf_path','pdf_sha256'])
       is distinct from
       (to_jsonb(old) - array['status','observacao','reviewed_at','reviewed_by','reviewed_by_name','pdf_status','pdf_path','pdf_sha256']) then
        raise exception 'Os dados da ficha enviada são imutáveis.';
    end if;
    review_changed := row(new.status,new.observacao,new.reviewed_at,new.reviewed_by,new.reviewed_by_name)
        is distinct from row(old.status,old.observacao,old.reviewed_at,old.reviewed_by,old.reviewed_by_name);
    pdf_changed := row(new.pdf_status,new.pdf_path,new.pdf_sha256)
        is distinct from row(old.pdf_status,old.pdf_path,old.pdf_sha256);
    if review_changed and (old.status <> 'PENDENTE' or new.status = 'PENDENTE') then
        raise exception 'A ficha já foi conferida ou a nova situação é inválida.';
    end if;
    if pdf_changed then
        if old.pdf_status is null or new.pdf_status is null or not ((old.pdf_status = 'PROCESSING' and new.pdf_status in ('READY','FAILED'))
             or (old.pdf_status = 'FAILED' and new.pdf_status = 'PROCESSING')) then
            raise exception 'Transição de geração inválida.';
        end if;
        if new.pdf_status = 'READY' and
           (coalesce(new.pdf_path,'') <> new.owner_session::text || '/' || new.id::text || '.pdf'
            or coalesce(new.pdf_sha256,'') !~ '^[0-9a-f]{64}$') then
            raise exception 'PDF sem caminho privado ou integridade válida.';
        end if;
    end if;
    return new;
end;
$$;
revoke all on function public.darpe_inscricao_preservar_ficha() from public, anon, authenticated;

-- Bucket separado e privado; o aplicativo entrega o arquivo somente após conferir a sessão.
insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
values ('fichas-darpe','fichas-darpe',false,2097152,array['application/pdf'])
on conflict(id) do update set public=false;
notify pgrst,'reload schema';
commit;

-- Processo de inscrição: emissão -> digitalização -> conferência -> cadastro concluído.
begin;
alter table public.darpe_inscricoes
 add column if not exists inscricao_status text not null default 'PENDENTE_DOCUMENTO',
 add column if not exists documento_id uuid,
 add column if not exists cadastro_id uuid references public.darpe_cadastro(id),
 add column if not exists concluido_at timestamptz,
 add column if not exists concluido_by text,
 add column if not exists concluido_by_name text;
alter table public.darpe_cadastro
 add column if not exists cadastro_pendente_ativacao boolean not null default false,
 add column if not exists inscricao_status text not null default 'PENDENTE_DOCUMENTO',
 add column if not exists documento_id uuid,
 add column if not exists concluido_at timestamptz,
 add column if not exists concluido_by text,
 add column if not exists concluido_by_name text;

create table if not exists public.darpe_fichas_assinadas (
 id uuid primary key,
 inscricao_id uuid references public.darpe_inscricoes(id),
 cadastro_id uuid references public.darpe_cadastro(id),
 object_path text not null unique,
 original_name text not null,
 media_type text not null check(media_type in ('application/pdf','image/jpeg','image/png')),
 byte_size bigint not null check(byte_size between 1 and 20971520),
 sha256 text not null check(sha256 ~ '^[a-f0-9]{64}$'),
 cidade text not null, comum text not null,
 uploaded_at timestamptz not null default now(),
 uploaded_by text not null check(btrim(uploaded_by)<>''),
 uploaded_by_name text not null check(btrim(uploaded_by_name)<>''),
 verified_at timestamptz, verified_by text, verified_by_name text,
 check(inscricao_id is not null or cadastro_id is not null)
);
create table if not exists public.darpe_inscricoes_auditoria (
 id uuid primary key default gen_random_uuid(),
 inscricao_id uuid references public.darpe_inscricoes(id),
 cadastro_id uuid references public.darpe_cadastro(id),
 documento_id uuid references public.darpe_fichas_assinadas(id),
 action text not null, actor_id text not null, actor_name text not null,
 created_at timestamptz not null default now(), details jsonb not null default '{}'
);
create index if not exists darpe_assinadas_inscricao on public.darpe_fichas_assinadas(inscricao_id);
create index if not exists darpe_assinadas_cadastro on public.darpe_fichas_assinadas(cadastro_id);
alter table public.darpe_fichas_assinadas enable row level security;
alter table public.darpe_inscricoes_auditoria enable row level security;
revoke all on public.darpe_fichas_assinadas,public.darpe_inscricoes_auditoria from public,anon,authenticated;
grant select,insert,update on public.darpe_fichas_assinadas to service_role;
grant select,insert on public.darpe_inscricoes_auditoria to service_role;
insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
values('darpe-fichas-assinadas','darpe-fichas-assinadas',false,20971520,array['application/pdf','image/jpeg','image/png'])
on conflict(id) do update set public=false;

create or replace function public.darpe_ficha_norm(value text) returns text
language sql immutable set search_path=public as $$
 select upper(translate(trim(coalesce(value,'')),'ÃÁÀÂÄÉÈÊËÍÌÎÏÕÓÒÔÖÚÙÛÜÇ','AAAAAEEEEIIIIOOOOOUUUUC'));
$$;
create or replace function public.darpe_ficha_common(value text) returns text
language sql immutable set search_path=public as $$
 select coalesce(substring(upper(value) from '(BR-[0-9]{2}-[0-9]{4})'),public.darpe_ficha_norm(value));
$$;
create or replace function public.darpe_ficha_scope(p_scope jsonb,p_cidade text,p_comum text) returns boolean
language sql immutable set search_path=public as $$
 select coalesce(p_scope->>'level' in ('regional','global') or
  (p_scope->>'level' in ('municipal','local') and public.darpe_ficha_norm(p_scope->>'municipio')=public.darpe_ficha_norm(p_cidade)
   and (p_scope->>'level'='municipal' or
    coalesce(substring(upper(p_scope->>'comum') from '(BR-[0-9]{2}-[0-9]{4})'),public.darpe_ficha_norm(p_scope->>'comum'))=
    coalesce(substring(upper(p_comum) from '(BR-[0-9]{2}-[0-9]{4})'),public.darpe_ficha_norm(p_comum)))),false);
$$;

create or replace function public.darpe_validar_conclusao() returns trigger
language plpgsql set search_path=public as $$
declare doc public.darpe_fichas_assinadas; common_name text;
begin
 if new.inscricao_status not in ('PENDENTE_DOCUMENTO','DOCUMENTO_RECEBIDO','CONCLUIDO','DEVOLVIDA') then
  raise exception 'Etapa de inscrição inválida.';
 end if;
 if tg_table_name='darpe_cadastro' then
  if new.cadastro_pendente_ativacao and new.status='ATIVO' then
   raise exception 'Um novo cadastro só pode ser ativado após receber a ficha assinada.';
  end if;
 end if;
 if new.inscricao_status in ('DOCUMENTO_RECEBIDO','CONCLUIDO') then
  select * into doc from public.darpe_fichas_assinadas where id=new.documento_id;
  if not found then raise exception 'Anexe a ficha digitalizada antes de prosseguir.'; end if;
  if tg_table_name='darpe_cadastro' then common_name=new.comum_congregacao;
   if doc.cadastro_id is distinct from new.id then raise exception 'Documento pertence a outro cadastro.'; end if;
  else common_name=new.comum;
   if doc.inscricao_id is distinct from new.id then raise exception 'Documento pertence a outra inscrição.'; end if;
  end if;
  if public.darpe_ficha_norm(doc.cidade)<>public.darpe_ficha_norm(new.cidade)
     or public.darpe_ficha_common(doc.comum)<>public.darpe_ficha_common(common_name) then
   raise exception 'Documento não corresponde à comum e ao município.';
  end if;
  if new.inscricao_status='CONCLUIDO' and
    (doc.verified_at is null or coalesce(doc.verified_by,'')='' or new.concluido_at is null or coalesce(new.concluido_by,'')='') then
   raise exception 'Confira todas as assinaturas no documento antes de concluir.';
  end if;
 end if;
 return new;
end; $$;
drop trigger if exists darpe_validar_conclusao on public.darpe_inscricoes;
create trigger darpe_validar_conclusao before insert or update on public.darpe_inscricoes
for each row execute function public.darpe_validar_conclusao();
drop trigger if exists darpe_validar_conclusao on public.darpe_cadastro;
create trigger darpe_validar_conclusao before insert or update on public.darpe_cadastro
for each row execute function public.darpe_validar_conclusao();

create or replace function public.darpe_inscricao_preservar_ficha() returns trigger
language plpgsql set search_path=public as $$
declare excluded text[]:=array['status','observacao','reviewed_at','reviewed_by','reviewed_by_name',
 'pdf_status','pdf_path','pdf_sha256','inscricao_status','documento_id','cadastro_id','concluido_at','concluido_by','concluido_by_name'];
begin
 if (to_jsonb(new)-excluded) is distinct from (to_jsonb(old)-excluded) then
  raise exception 'Os dados da ficha enviada são imutáveis.';
 end if;
 if old.inscricao_status='CONCLUIDO' and row(new.inscricao_status,new.documento_id,new.cadastro_id,new.concluido_at,new.concluido_by)
  is distinct from row(old.inscricao_status,old.documento_id,old.cadastro_id,old.concluido_at,old.concluido_by) then
  raise exception 'A inscrição já foi concluída com documento conferido.';
 end if;
 if new.status='RECEBIDA' and new.status is distinct from old.status and new.inscricao_status<>'CONCLUIDO' then
  raise exception 'O recebimento só é concluído com a ficha digitalizada conferida.';
 end if;
 if row(new.pdf_status,new.pdf_path,new.pdf_sha256) is distinct from row(old.pdf_status,old.pdf_path,old.pdf_sha256) then
  if old.pdf_status is null or new.pdf_status is null or not
   ((old.pdf_status='PROCESSING' and new.pdf_status in ('READY','FAILED')) or (old.pdf_status='FAILED' and new.pdf_status='PROCESSING')) then
   raise exception 'Transição de geração inválida.';
  end if;
  if new.pdf_status='READY' and (coalesce(new.pdf_path,'')<>new.owner_session::text||'/'||new.id::text||'.pdf'
      or coalesce(new.pdf_sha256,'')!~'^[a-f0-9]{64}$') then raise exception 'PDF sem caminho privado ou integridade válida.'; end if;
 end if;
 return new;
end; $$;

create or replace function public.darpe_receber_ficha_assinada(p_kind text,p_target uuid,p_documento jsonb,p_actor text,p_nome text,p_scope jsonb)
returns jsonb language plpgsql security definer set search_path=public as $$
declare item record; city_name text; common_name text; state_name text; doc_id uuid; file_path text;
begin
 if coalesce(btrim(p_actor),'')='' or coalesce(btrim(p_nome),'')='' then raise exception 'Autoria inválida.'; end if;
 if p_kind='inscricao' then
  select * into item from darpe_inscricoes where id=p_target for update;
  if not found then raise exception 'Ficha não encontrada.'; end if;
  city_name=item.cidade;common_name=item.comum;state_name=item.inscricao_status;
 elsif p_kind='cadastro' then
  select * into item from darpe_cadastro where id=p_target for update;
  if not found then raise exception 'Cadastro não encontrado.'; end if;
  city_name=item.cidade;common_name=item.comum_congregacao;state_name=item.inscricao_status;
 else raise exception 'Origem inválida.'; end if;
 if not darpe_ficha_scope(p_scope,city_name,common_name) then raise exception 'Fora do escopo territorial.'; end if;
 if state_name='CONCLUIDO' then raise exception 'Cadastro já concluído. O documento conferido será preservado.'; end if;
 if state_name='DEVOLVIDA' then raise exception 'Ficha devolvida. Solicite uma nova ficha corrigida.'; end if;
 doc_id=(p_documento->>'id')::uuid;file_path=p_documento->>'object_path';
 if file_path not like p_kind||'/'||p_target::text||'/'||doc_id::text||'.%'
   or not exists(select 1 from storage.objects where bucket_id='darpe-fichas-assinadas' and name=file_path) then
  raise exception 'Arquivo digitalizado não localizado no armazenamento privado.';
 end if;
 insert into darpe_fichas_assinadas(id,inscricao_id,cadastro_id,object_path,original_name,media_type,byte_size,sha256,cidade,comum,uploaded_by,uploaded_by_name)
 values(doc_id,case when p_kind='inscricao' then p_target end,case when p_kind='cadastro' then p_target end,file_path,
  p_documento->>'original_name',p_documento->>'media_type',(p_documento->>'byte_size')::bigint,p_documento->>'sha256',city_name,common_name,p_actor,p_nome);
 if p_kind='inscricao' then update darpe_inscricoes set documento_id=doc_id,inscricao_status='DOCUMENTO_RECEBIDO' where id=p_target;
 else update darpe_cadastro set documento_id=doc_id,inscricao_status='DOCUMENTO_RECEBIDO' where id=p_target; end if;
 insert into darpe_inscricoes_auditoria(inscricao_id,cadastro_id,documento_id,action,actor_id,actor_name)
 values(case when p_kind='inscricao' then p_target end,case when p_kind='cadastro' then p_target end,doc_id,'DOCUMENTO_RECEBIDO',p_actor,p_nome);
 return jsonb_build_object('documento_id',doc_id,'inscricao_status','DOCUMENTO_RECEBIDO');
end; $$;

create or replace function public.darpe_concluir_inscricao(p_kind text,p_target uuid,p_documento uuid,p_assinaturas boolean,p_actor text,p_nome text,p_scope jsonb)
returns jsonb language plpgsql security definer set search_path=public as $$
declare item record; target public.darpe_cadastro; doc public.darpe_fichas_assinadas; d jsonb; city_name text; common_name text; canonical_id uuid; current_doc uuid; state_name text;
begin
 if p_assinaturas is distinct from true or coalesce(btrim(p_actor),'')='' or coalesce(btrim(p_nome),'')='' then
  raise exception 'Confirme a conferência de todas as assinaturas.'; end if;
 if p_kind='inscricao' then
  select * into item from darpe_inscricoes where id=p_target for update;
  if not found then raise exception 'Ficha não encontrada.'; end if;
  city_name=item.cidade;common_name=item.comum;current_doc=item.documento_id;state_name=item.inscricao_status;d=item.dados;
 elsif p_kind='cadastro' then
  select * into item from darpe_cadastro where id=p_target for update;
  if not found then raise exception 'Cadastro não encontrado.'; end if;
  city_name=item.cidade;common_name=item.comum_congregacao;current_doc=item.documento_id;state_name=item.inscricao_status;
 else raise exception 'Origem inválida.'; end if;
 if not darpe_ficha_scope(p_scope,city_name,common_name) then raise exception 'Fora do escopo territorial.'; end if;
 if current_doc is distinct from p_documento then raise exception 'O documento foi atualizado. Confira novamente.'; end if;
 if state_name='CONCLUIDO' then return jsonb_build_object('inscricao_status','CONCLUIDO','idempotent',true); end if;
 if state_name<>'DOCUMENTO_RECEBIDO' then raise exception 'Anexe a ficha digitalizada antes de concluir.'; end if;
 select * into doc from darpe_fichas_assinadas where id=p_documento for update;
 if not found or (p_kind='inscricao' and doc.inscricao_id is distinct from p_target)
   or (p_kind='cadastro' and doc.cadastro_id is distinct from p_target) then raise exception 'Documento incompatível com o cadastro.'; end if;
 if not exists(select 1 from storage.objects where bucket_id='darpe-fichas-assinadas' and name=doc.object_path) then
  raise exception 'Documento digitalizado não disponível no armazenamento.'; end if;
 if p_kind='cadastro' then canonical_id=p_target;
 else
  perform pg_advisory_xact_lock(hashtextextended('darpe-ficha:'||item.cpf,0));
  select * into target from darpe_cadastro where cpf=item.cpf for update;
  if found then
   if darpe_ficha_norm(target.cidade)<>darpe_ficha_norm(city_name) or darpe_ficha_common(target.comum_congregacao)<>darpe_ficha_common(common_name) then
    raise exception 'O CPF possui cadastro em outra comum. A secretaria deve conferir o vínculo antes de concluir.'; end if;
   canonical_id=target.id;
  else
   if (select count(*) from darpe_cadastro where darpe_ficha_norm(nome_completo)=darpe_ficha_norm(item.nome_completo)
        and darpe_ficha_common(comum_congregacao)=darpe_ficha_common(common_name))>1 then
    raise exception 'Nome e comum possuem mais de uma correspondência. Confira a identidade antes de concluir.';
   end if;
   select * into target from darpe_cadastro where darpe_ficha_norm(nome_completo)=darpe_ficha_norm(item.nome_completo)
     and darpe_ficha_common(comum_congregacao)=darpe_ficha_common(common_name) for update;
   if found then
    if target.cpf is not null and target.cpf<>item.cpf then raise exception 'Nome e comum já cadastrados com outro CPF. Confira a identidade.'; end if;
    canonical_id=target.id;
   end if;
  end if;
  if canonical_id is not null and target.inscricao_status='CONCLUIDO' then raise exception 'O cadastro já possui uma ficha concluída. Confira o vínculo com a secretaria.'; end if;
 end if;
 update darpe_fichas_assinadas set verified_at=now(),verified_by=p_actor,verified_by_name=p_nome where id=p_documento;
 if canonical_id is null then
  canonical_id=gen_random_uuid();
  -- Create the official registration only after the document is present and reviewed.
  insert into darpe_cadastro(id,cpf,nome_completo,instrumento_oficializado,rg,data_nascimento,sexo,estado_civil,comum_congregacao,data_batismo,
   logradouro,numero,complemento,bairro,cidade,uf,cep,ddd,telefone,darpe_ministerio,darpe_atendente,darpe_colaborador,darpe_encarregado,darpe_musico,darpe_organista,
   declaracao_local,declaracao_data,nome_ministerio,nome_encarregado_orquestra,nome_voluntario,status,
   created_by_user_id,created_by_name,updated_by_user_id,updated_by_name)
  values(canonical_id,item.cpf,item.nome_completo,d->>'instrumento_oficializado',d->>'rg',nullif(d->>'data_nascimento','')::date,d->>'sexo',d->>'estado_civil',common_name,
   nullif(d->>'data_batismo','')::date,d->>'logradouro',d->>'numero',d->>'complemento',d->>'bairro',city_name,d->>'uf',d->>'cep',d->>'ddd',d->>'telefone',
   coalesce((d->>'darpe_ministerio')::boolean,false),coalesce((d->>'darpe_atendente')::boolean,false),coalesce((d->>'darpe_colaborador')::boolean,false),
   coalesce((d->>'darpe_encarregado')::boolean,false),coalesce((d->>'darpe_musico')::boolean,false),coalesce((d->>'darpe_organista')::boolean,false),
   d->>'declaracao_local',nullif(d->>'declaracao_data','')::date,d->>'anciao',d->>'encarregado_local',item.nome_completo,'ATIVO',p_actor,p_nome,p_actor,p_nome);
 end if;
 update darpe_fichas_assinadas set cadastro_id=canonical_id where id=p_documento;
 update darpe_cadastro set inscricao_status='CONCLUIDO',documento_id=p_documento,concluido_at=now(),concluido_by=p_actor,concluido_by_name=p_nome,
  status=case when cadastro_pendente_ativacao then 'ATIVO' else status end,cadastro_pendente_ativacao=false,
  updated_by_user_id=p_actor,updated_by_name=p_nome where id=canonical_id;
 if p_kind='inscricao' then
  update darpe_inscricoes set cadastro_id=canonical_id,inscricao_status='CONCLUIDO',status='RECEBIDA',concluido_at=now(),concluido_by=p_actor,
   concluido_by_name=p_nome,reviewed_at=now(),reviewed_by=p_actor,reviewed_by_name=p_nome where id=p_target;
 end if;
 insert into darpe_inscricoes_auditoria(inscricao_id,cadastro_id,documento_id,action,actor_id,actor_name)
 values(case when p_kind='inscricao' then p_target end,canonical_id,p_documento,'CONCLUIDO',p_actor,p_nome);
 return jsonb_build_object('cadastro_id',canonical_id,'inscricao_status','CONCLUIDO');
end; $$;

create or replace function public.darpe_devolver_inscricao(p_target uuid,p_motivo text,p_actor text,p_nome text,p_scope jsonb)
returns jsonb language plpgsql security definer set search_path=public as $$
declare item public.darpe_inscricoes;
begin
 select * into item from darpe_inscricoes where id=p_target for update;
 if not found or not darpe_ficha_scope(p_scope,item.cidade,item.comum) then raise exception 'Ficha fora do escopo territorial.'; end if;
 if item.inscricao_status='CONCLUIDO' then raise exception 'O cadastro já foi concluído.'; end if;
 if length(trim(p_motivo)) not between 1 and 500 or coalesce(p_actor,'')='' or coalesce(p_nome,'')='' then raise exception 'Informe motivo e autoria válidos.'; end if;
 update darpe_inscricoes set inscricao_status='DEVOLVIDA',status='DEVOLVIDA',observacao=trim(p_motivo),reviewed_at=now(),reviewed_by=p_actor,reviewed_by_name=p_nome where id=p_target;
 insert into darpe_inscricoes_auditoria(inscricao_id,documento_id,action,actor_id,actor_name,details)
 values(p_target,item.documento_id,'DEVOLVIDA',p_actor,p_nome,jsonb_build_object('motivo',trim(p_motivo)));
 return jsonb_build_object('inscricao_status','DEVOLVIDA');
end; $$;

revoke all on function public.darpe_ficha_norm(text),public.darpe_ficha_scope(jsonb,text,text),public.darpe_validar_conclusao() from public,anon,authenticated;
revoke all on function public.darpe_ficha_common(text) from public,anon,authenticated;
grant execute on function public.darpe_ficha_norm(text),public.darpe_ficha_common(text),public.darpe_ficha_scope(jsonb,text,text) to service_role;
revoke all on function public.darpe_receber_ficha_assinada(text,uuid,jsonb,text,text,jsonb),
 public.darpe_concluir_inscricao(text,uuid,uuid,boolean,text,text,jsonb),public.darpe_devolver_inscricao(uuid,text,text,text,jsonb) from public,anon,authenticated;
grant execute on function public.darpe_receber_ficha_assinada(text,uuid,jsonb,text,text,jsonb),
 public.darpe_concluir_inscricao(text,uuid,uuid,boolean,text,text,jsonb),public.darpe_devolver_inscricao(uuid,text,text,text,jsonb) to service_role;
notify pgrst,'reload schema';
commit;
