-- Only the database may set the owner or start time. A frozen run cannot be restarted.
create table public.paper_starts (
    user_id uuid not null default auth.uid(),
    record_hash text not null check(record_hash ~ '^[0-9a-f]{64}$'),
    started_at timestamptz not null default clock_timestamp(),
    primary key(user_id,record_hash),
    foreign key(user_id,record_hash) references public.research_records(user_id,record_hash) on delete cascade
);
alter table public.paper_starts enable row level security;
revoke all on public.paper_starts from anon, authenticated, public;
grant select,insert(record_hash) on public.paper_starts to authenticated;
create policy paper_read on public.paper_starts for select to authenticated using ((select auth.uid())=user_id);
create policy paper_start on public.paper_starts for insert to authenticated with check ((select auth.uid())=user_id);
