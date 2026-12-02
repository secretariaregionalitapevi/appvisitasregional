-- Retirada lógica e auditada de presenças, sem apagar a lista original.
begin;
create table if not exists public.musica_ministerio_presencas_excluidas (
    event_id uuid not null,
    person_key text not null,
    origin text not null check (origin in ('LEGADO','PROPRIO')),
    source_record_ids jsonb not null default '[]'::jsonb check (jsonb_typeof(source_record_ids)='array'),
    deleted_at timestamptz not null default now(),
    deleted_by_user_id text not null,
    deleted_by_name text not null,
    primary key(event_id,person_key,origin)
);
create index if not exists musica_ministerio_presencas_excluidas_evento_idx
    on public.musica_ministerio_presencas_excluidas(origin,event_id);
alter table public.musica_ministerio_presencas_excluidas enable row level security;
revoke all on public.musica_ministerio_presencas_excluidas from anon,authenticated;
grant select,insert on public.musica_ministerio_presencas_excluidas to service_role;

create or replace function public.musica_ministerio_excluir_presencas(
    p_evento uuid,p_origem text,p_pessoas jsonb,p_usuario_id text,p_usuario_nome text)
returns jsonb language plpgsql set search_path=public,pg_temp as $$
declare item jsonb; v_count integer:=0; v_record uuid; v_ids jsonb; v_person text;
begin
    if p_origem not in ('LEGADO','PROPRIO') or jsonb_typeof(p_pessoas)<>'array'
       or jsonb_array_length(p_pessoas) not between 1 and 1000
       or nullif(btrim(p_usuario_id),'') is null or nullif(btrim(p_usuario_nome),'') is null then
        raise exception 'Dados de exclusão inválidos.';
    end if;
    if p_origem='LEGADO' and not exists(select 1 from public.musica_eventos where id=p_evento)
       or p_origem='PROPRIO' and not exists(select 1 from public.musica_ministerio_eventos where id=p_evento) then
        raise exception 'Encontro não encontrado.';
    end if;
    for item in select value from jsonb_array_elements(p_pessoas) loop
        v_person:=nullif(btrim(item->>'person_key'),'');
        v_ids:=coalesce(item->'source_record_ids','[]'::jsonb);
        if v_person is null or jsonb_typeof(v_ids)<>'array' then raise exception 'Pessoa inválida.'; end if;
        if p_origem='LEGADO' then
            if jsonb_array_length(v_ids)=0 then raise exception 'Presença original não encontrada.'; end if;
            for v_record in select value::uuid from jsonb_array_elements_text(v_ids) loop
                if not exists(select 1 from public.musica_evento_presencas
                              where id=v_record and evento_id=p_evento and situacao='PRESENTE') then
                    raise exception 'A lista de presença mudou. Atualize o painel.';
                end if;
            end loop;
        else
            if not exists(select 1 from public.musica_ministerio_participacoes
                          where event_id=p_evento and person_key=v_person) then
                raise exception 'Participação não encontrada.';
            end if;
        end if;
        insert into public.musica_ministerio_presencas_excluidas
            (event_id,person_key,origin,source_record_ids,deleted_by_user_id,deleted_by_name)
        values(p_evento,v_person,p_origem,v_ids,p_usuario_id,p_usuario_nome)
        on conflict(event_id,person_key,origin) do nothing;
        if found then
            insert into public.musica_ministerio_auditoria
                (event_id,legacy_event_id,person_key,operacao,posterior,usuario_id,usuario_nome)
            values(case when p_origem='PROPRIO' then p_evento end,
                   case when p_origem='LEGADO' then p_evento end,
                   v_person,'EXCLUIR_PRESENCA',item,p_usuario_id,p_usuario_nome);
            v_count:=v_count+1;
        end if;
    end loop;
    return jsonb_build_object('excluded',v_count);
end $$;
revoke all on function public.musica_ministerio_excluir_presencas(uuid,text,jsonb,text,text)
    from public,anon,authenticated;
grant execute on function public.musica_ministerio_excluir_presencas(uuid,text,jsonb,text,text)
    to service_role;
notify pgrst,'reload schema';
commit;
