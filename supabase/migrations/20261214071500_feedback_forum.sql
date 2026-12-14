create table public.va_feedback (
 id uuid primary key default gen_random_uuid(),
 author uuid not null references auth.users(id) on delete cascade,
 parent uuid references public.va_feedback(id) on delete cascade,
 category text not null check(category in ('Bug','Idea','Question')),
 title text not null check(length(title)<=100),
 body text not null check(length(body) between 5 and 1500),
 posted timestamptz not null default now(),
 approved boolean not null default false
);
alter table public.va_feedback enable row level security;
revoke all on public.va_feedback from public,anon,authenticated;
create index va_feedback_author on public.va_feedback(author,posted);
create index va_feedback_parent on public.va_feedback(parent,posted);
create function public.va_forum(op text default 'read', item uuid default null, kind text default null, heading text default null, message text default null, skip_rows int default 0)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
 me uuid := auth.uid();
 moderator boolean := exists(select 1 from public.subscriptions where user_id=me and status='owner');
 topic public.va_feedback;
 result jsonb;
begin
 if op='read' then
   select coalesce(jsonb_agg(to_jsonb(t)),'[]'::jsonb) into result from (
     select f.id,f.parent,f.category,f.title,f.body,f.posted,f.approved,coalesce(f.author=me,false) as mine,
       exists(select 1 from public.subscriptions s where s.user_id=f.author and s.status='owner') as team
     from public.va_feedback f
     where (f.approved or moderator or f.author=me)
       and (f.parent is null or exists(select 1 from public.va_feedback p where p.id=f.parent and p.approved))
       and (case when item is null then f.parent is null else f.parent=item end)
     order by f.posted desc,f.id limit 21 offset greatest(0,coalesce(skip_rows,0))
   ) t;
   return jsonb_build_object('moderator',moderator,'rows',result);
 end if;
 if me is null then raise exception 'Sign in required'; end if;
 if op='post' then
   perform pg_advisory_xact_lock(hashtextextended(me::text,0));
   if (select count(*) from public.va_feedback where author=me and posted>now()-interval '10 minutes')>=10 then raise exception 'Posting limit'; end if;
   if item is not null then
     select * into topic from public.va_feedback where id=item and approved and parent is null for share;
     if not found then raise exception 'Topic unavailable'; end if;
     kind:=topic.category;heading:='';
   elsif heading is null or length(btrim(heading))<4 then raise exception 'Title required';
   end if;
   insert into public.va_feedback(author,parent,category,title,body,approved) values(me,item,kind,btrim(heading),btrim(message),moderator);
 elsif op='approve' and moderator then
   update public.va_feedback set approved=true where id=item;
   if not found then raise exception 'Unavailable'; end if;
 elsif op='remove' then
   delete from public.va_feedback where id=item and (moderator or (author=me and (not approved or parent is not null)));
   if not found then raise exception 'Unavailable'; end if;
 else raise exception 'Unavailable';
 end if;
 return jsonb_build_object('ok',true);
end $$;
revoke all on function public.va_forum(text,uuid,text,text,text,int) from public;
grant execute on function public.va_forum(text,uuid,text,text,text,int) to anon,authenticated;
