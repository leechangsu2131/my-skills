-- Google-authenticated teacher lounge: 30 accounts and seven-day message retention.
-- Apply once to the Supabase project used by the lesson assistant.

create extension if not exists pg_cron with schema pg_catalog;

create table if not exists public.teacher_lounge_members (
  user_id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null check (char_length(btrim(display_name)) between 1 and 40),
  joined_at timestamptz not null default now()
);

create table if not exists public.teacher_lounge_messages (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.teacher_lounge_members(user_id) on delete cascade,
  display_name text not null check (char_length(btrim(display_name)) between 1 and 40),
  body text not null check (char_length(btrim(body)) between 1 and 500),
  created_at timestamptz not null default now()
);

create index if not exists idx_teacher_lounge_messages_created
  on public.teacher_lounge_messages (created_at desc, id desc);
create index if not exists idx_teacher_lounge_messages_user_created
  on public.teacher_lounge_messages (user_id, created_at desc);

alter table public.teacher_lounge_members enable row level security;
alter table public.teacher_lounge_messages enable row level security;
revoke all on table public.teacher_lounge_members from public, anon, authenticated;
revoke all on table public.teacher_lounge_messages from public, anon, authenticated;
grant select on table public.teacher_lounge_messages to authenticated;
revoke all on sequence public.teacher_lounge_messages_id_seq from public, anon, authenticated;

create or replace function public.is_teacher_lounge_member()
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1 from public.teacher_lounge_members as member
    where member.user_id = auth.uid()
  );
$$;
revoke all on function public.is_teacher_lounge_member() from public, anon;
grant execute on function public.is_teacher_lounge_member() to authenticated;

drop policy if exists teacher_lounge_messages_member_read on public.teacher_lounge_messages;
create policy teacher_lounge_messages_member_read
  on public.teacher_lounge_messages for select to authenticated
  using (public.is_teacher_lounge_member());

create or replace function public.join_teacher_lounge()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  current_user_id uuid := auth.uid();
  display_label text;
  member_count integer;
begin
  if current_user_id is null
     or coalesce(auth.jwt() -> 'app_metadata' ->> 'provider', '') <> 'google' then
    raise exception using message = 'google_login_required', errcode = '42501';
  end if;

  display_label := left(btrim(coalesce(
    auth.jwt() -> 'user_metadata' ->> 'full_name',
    auth.jwt() -> 'user_metadata' ->> 'name',
    auth.jwt() -> 'user_metadata' ->> 'given_name',
    '선생님'
  )), 40);
  if display_label = '' then display_label := '선생님'; end if;

  -- Serialize first-time joins so concurrent logins cannot exceed the capacity.
  perform pg_catalog.pg_advisory_xact_lock(73190420261130);
  if not exists (
    select 1 from public.teacher_lounge_members as member
    where member.user_id = current_user_id
  ) then
    select count(*)::integer into member_count from public.teacher_lounge_members;
    if member_count >= 30 then
      raise exception using message = 'lounge_full', errcode = 'P0001';
    end if;
    insert into public.teacher_lounge_members (user_id, display_name)
    values (current_user_id, display_label);
  else
    update public.teacher_lounge_members as member
      set display_name = display_label
      where member.user_id = current_user_id;
  end if;

  select count(*)::integer into member_count from public.teacher_lounge_members;
  return pg_catalog.jsonb_build_object(
    'status', 'success', 'member_count', member_count,
    'capacity', 30, 'display_name', display_label
  );
end;
$$;
revoke all on function public.join_teacher_lounge() from public, anon;
grant execute on function public.join_teacher_lounge() to authenticated;

create or replace function public.send_teacher_lounge_message(message_text text)
returns table(id bigint, user_id uuid, display_name text, body text, created_at timestamptz)
language plpgsql
security definer
set search_path = ''
as $$
declare
  current_user_id uuid := auth.uid();
  current_name text;
  latest_message timestamptz;
  clean_text text := btrim(coalesce(message_text, ''));
begin
  if current_user_id is null
     or coalesce(auth.jwt() -> 'app_metadata' ->> 'provider', '') <> 'google' then
    raise exception using message = 'google_login_required', errcode = '42501';
  end if;
  if char_length(clean_text) not between 1 and 500 then
    raise exception using message = 'message_length_invalid', errcode = '22023';
  end if;

  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(current_user_id::text, 17));
  select member.display_name into current_name
    from public.teacher_lounge_members as member
    where member.user_id = current_user_id;
  if current_name is null then
    raise exception using message = 'lounge_membership_required', errcode = '42501';
  end if;

  select message.created_at into latest_message
    from public.teacher_lounge_messages as message
    where message.user_id = current_user_id
    order by message.id desc limit 1;
  if latest_message is not null and latest_message > now() - interval '2 seconds' then
    raise exception using message = 'message_rate_limited', errcode = 'P0001';
  end if;

  return query
    insert into public.teacher_lounge_messages as saved (user_id, display_name, body)
    values (current_user_id, current_name, clean_text)
    returning saved.id, saved.user_id, saved.display_name, saved.body, saved.created_at;
end;
$$;
revoke all on function public.send_teacher_lounge_message(text) from public, anon;
grant execute on function public.send_teacher_lounge_message(text) to authenticated;

create or replace function public.cleanup_teacher_lounge_messages()
returns void
language sql
security definer
set search_path = ''
as $$
  delete from public.teacher_lounge_messages
  where created_at < now() - interval '7 days';
$$;
revoke all on function public.cleanup_teacher_lounge_messages() from public, anon, authenticated;

do $$
declare
  old_job_id bigint;
begin
  select jobid into old_job_id from cron.job where jobname = 'teacher-lounge-retention';
  if old_job_id is not null then perform cron.unschedule(old_job_id); end if;
  -- 18:00 UTC = 03:00 in Korea. One indexed cleanup per day keeps rows within seven days.
  perform cron.schedule(
    'teacher-lounge-retention', '0 18 * * *',
    'select public.cleanup_teacher_lounge_messages();'
  );
end;
$$;
