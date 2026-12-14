create table public.va_visits(
 id uuid primary key, started timestamptz not null default now(), seen timestamptz not null default now(),
 source text not null, campaign text not null, country text not null,
 site boolean not null, lab boolean not null, clicked boolean not null, sandbox boolean not null,
 member uuid references auth.users(id) on delete cascade
);
alter table public.va_visits enable row level security;
revoke all on public.va_visits from public,anon,authenticated;
create index va_visit_started on public.va_visits(started);
create index va_visit_member on public.va_visits(member);
create function public.va_visit(visit uuid, action text, channel text, post text)
returns void language plpgsql security definer set search_path='' as $$
declare geo text:=upper(coalesce(current_setting('request.headers',true)::jsonb->>'cf-ipcountry',''));
begin
 if visit is null or action is null or action not in ('site','lab','click','sandbox','link','pulse','forget') then return; end if;
 if action='forget' then delete from public.va_visits where id=visit; return; end if;
 if action='pulse' then update public.va_visits set seen=now() where id=visit and seen<now()-interval '40 seconds'; return; end if;
 if action='link' and auth.uid() is null then return; end if;
 if geo !~ '^[A-Z]{2}$' or geo='XX' then geo:='Unknown'; end if;
 if channel is null or channel not in ('instagram','youtube','linkedin','facebook','x','tiktok','google','direct','other','discord') then channel:='other'; end if;
 if post is null or post !~ '^[a-z0-9_-]{1,48}$' then post:='untagged'; end if;
 perform pg_advisory_xact_lock(21212142);
 if (select count(*) from public.va_visits where started>now()-interval '1 minute')>=300 then return; end if;
 delete from public.va_visits where started<now()-interval '31 days';
 insert into public.va_visits as v(id,source,campaign,country,site,lab,clicked,sandbox,member)
 values(visit,channel,post,geo,action in ('site','click'),action in ('lab','sandbox','link'),action='click',action='sandbox',auth.uid())
 on conflict(id) do update set seen=now(),site=v.site or excluded.site,lab=v.lab or excluded.lab,
 clicked=v.clicked or excluded.clicked,sandbox=v.sandbox or excluded.sandbox,member=coalesce(v.member,excluded.member);
end $$;
revoke all on function public.va_visit(uuid,text,text,text) from public;
grant execute on function public.va_visit(uuid,text,text,text) to anon,authenticated;

create function public.va_founders(days integer default 7) returns jsonb
language plpgsql security definer set search_path='' as $$
declare since timestamptz;
begin
 if not exists(select 1 from public.subscriptions where user_id=auth.uid() and status='owner') then
 raise exception 'Owners only' using errcode='42501'; end if;
 if days is null or days not in (1,7,30) then raise exception 'Invalid range'; end if;
 since:=((now() at time zone 'Europe/Rome')::date-(days-1))::timestamp at time zone 'Europe/Rome';
 return (
 with owners as (select user_id from public.subscriptions where status='owner'),
 people as (select id,created_at from auth.users u where email_confirmed_at is not null and deleted_at is null and not exists(select from owners where user_id=u.id)),
 runs as (select r.user_id,r.created_at from public.research_records r join people p on p.id=r.user_id where r.created_at>=since),
 visits as (select v.*,case when p.created_at between v.started and v.seen and p.created_at>=since then p.id end signup
 from public.va_visits v left join people p on p.id=v.member where v.started>=since and not exists(select from owners where user_id=v.member)),
 channels as (select source,campaign,count(*) visits,count(*) filter(where clicked) clicks,count(*) filter(where lab) lab,
 count(*) filter(where sandbox) previews,count(distinct signup) signups,
 count(distinct signup) filter(where exists(select from runs where user_id=signup)) activated
 from visits group by source,campaign order by visits desc,source,campaign),
 countries as (select country,count(*) visits from visits group by country order by visits desc,country)
 select jsonb_build_object(
 'active',(select count(*) from visits where seen>now()-interval '5 minutes'),
 'site',(select count(*) from visits where site),'lab',(select count(*) from visits where lab),
 'clicks',(select count(*) from visits where clicked),'guests',(select count(*) from visits where sandbox),
 'newUsers',(select count(*) from people where created_at>=since),
 'runs',(select count(*) from runs),'traders',(select count(distinct user_id) from runs),
 'paid',(select count(distinct s.user_id) from public.subscriptions s join people p on p.id=s.user_id where s.status='active' and s.stripe_subscription_id is not null),
 'waitlist',(select count(*) from public.quant_pro_waitlist where requested_at>=since),
 'channels',coalesce((select jsonb_agg(c) from channels c),'[]'),
 'countries',coalesce((select jsonb_agg(c) from countries c),'[]')));
end $$;
revoke all on function public.va_founders(integer) from public,anon;
grant execute on function public.va_founders(integer) to authenticated;
