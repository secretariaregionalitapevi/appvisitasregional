-- Fichas públicas separadas do cadastro oficial. Executar pelo administrador do banco.
begin;
create table if not exists public.darpe_inscricoes (
    id uuid primary key,
    nome_completo text not null,
    cpf text not null check (cpf ~ '^[0-9]{11}$'),
    cidade text not null,
    comum text not null,
    dados jsonb not null check (jsonb_typeof(dados) = 'object'),
    status text not null default 'PENDENTE' check (status in ('PENDENTE', 'RECEBIDA', 'DEVOLVIDA')),
    observacao text not null default '' check (length(observacao) <= 500),
    created_at timestamptz not null default now(),
    reviewed_at timestamptz,
    reviewed_by text,
    reviewed_by_name text,
    check ((status = 'PENDENTE' and reviewed_at is null) or
           (status <> 'PENDENTE' and reviewed_at is not null and reviewed_by is not null)),
    check (status <> 'DEVOLVIDA' or btrim(observacao) <> '')
);
create or replace function public.darpe_inscricao_preservar_ficha()
returns trigger language plpgsql set search_path = public as $$
begin
    if (to_jsonb(new) - array['status','observacao','reviewed_at','reviewed_by','reviewed_by_name'])
       is distinct from
       (to_jsonb(old) - array['status','observacao','reviewed_at','reviewed_by','reviewed_by_name']) then
        raise exception 'Os dados da ficha enviada são imutáveis.';
    end if;
    if old.status <> 'PENDENTE' or new.status = 'PENDENTE' then
        raise exception 'A ficha já foi conferida ou a nova situação é inválida.';
    end if;
    return new;
end;
$$;
drop trigger if exists darpe_inscricao_preservar_ficha on public.darpe_inscricoes;
create trigger darpe_inscricao_preservar_ficha before update on public.darpe_inscricoes
for each row execute function public.darpe_inscricao_preservar_ficha();
revoke all on function public.darpe_inscricao_preservar_ficha() from public, anon, authenticated;
create unique index if not exists darpe_inscricoes_pessoa_aberta
    on public.darpe_inscricoes (cpf, comum) where status in ('PENDENTE', 'RECEBIDA');
create index if not exists darpe_inscricoes_cidade_data on public.darpe_inscricoes (cidade, created_at desc);
alter table public.darpe_inscricoes enable row level security;
revoke all on public.darpe_inscricoes from anon, authenticated;
grant select, insert, update on public.darpe_inscricoes to service_role;
comment on table public.darpe_inscricoes is
    'Pedidos públicos de inscrição DARPE. Recebimento não ativa nem altera o cadastro oficial.';
notify pgrst, 'reload schema';
commit;
