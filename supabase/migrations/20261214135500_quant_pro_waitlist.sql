create table public.quant_pro_waitlist (
 email text primary key,
 requested_at timestamptz not null default now()
);
alter table public.quant_pro_waitlist enable row level security;
revoke all on public.quant_pro_waitlist from public, anon, authenticated;
grant select on public.quant_pro_waitlist to service_role;
create index quant_pro_waitlist_time on public.quant_pro_waitlist(requested_at);
create function public.request_quant_pro(contact text) returns boolean language plpgsql security definer set search_path = '' as $$
declare address text := lower(btrim(contact));
begin
 if address is null or length(address)>254 or address !~ '^[^[:space:]@]+@[^[:space:]@.]+([.][^[:space:]@.]+)+$' then return false; end if;
 perform pg_advisory_xact_lock(21212141);
 if (select count(*) from public.quant_pro_waitlist where requested_at>now()-interval '1 minute')>=30 then return false; end if;
 insert into public.quant_pro_waitlist(email) values(address) on conflict do nothing;
 return true;
end;
$$;
revoke all on function public.request_quant_pro(text) from public;
grant execute on function public.request_quant_pro(text) to anon,authenticated;
