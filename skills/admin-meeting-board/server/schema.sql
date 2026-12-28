-- 회의판(admin-meeting-board): 회의, 받아쓴 글, 화면에 올릴 항목. 접두어 mt_
-- 모든 접근은 Edge Function meeting-board(서비스 키)로만 한다. 로그인한 사람도 표에 직접 닿지 못한다.
-- 소리는 저장하지 않는다(받아쓴 글만). 여러 번 실행해도 안전하다.
create table if not exists public.mt_meetings (
  id uuid primary key default gen_random_uuid(),
  code text not null unique check (code ~ '^[0-9]{6}$'),   -- TV 에 넣는 번호(보기만 됨)
  host_hash text not null,                                 -- 진행용 열쇠의 SHA-256(열쇠 자체는 저장하지 않음)
  title text not null check (char_length(title) between 1 and 60),
  agendas text[] not null check (array_length(agendas, 1) between 1 and 20),
  current smallint not null default 0 check (current >= 0),
  created_at timestamptz not null default now(),
  ended_at timestamptz
);
create table if not exists public.mt_chunks (
  meeting_id uuid not null references public.mt_meetings(id) on delete cascade,
  seq integer not null check (seq between 0 and 2000),
  agenda smallint not null default 0,
  done boolean not null default false,
  transcript text not null default '',
  created_at timestamptz not null default now(),
  primary key (meeting_id, seq)
);
create table if not exists public.mt_items (
  id uuid primary key default gen_random_uuid(),
  meeting_id uuid not null references public.mt_meetings(id) on delete cascade,
  agenda smallint not null default 0,
  kind text not null check (kind in ('opinion', 'decision', 'todo')),
  text text not null check (char_length(text) between 1 and 200),
  who text not null default '' check (char_length(who) <= 40),
  due text not null default '' check (char_length(due) <= 40),
  status text not null default 'proposed' check (status in ('proposed', 'shown', 'dropped')),
  source text not null default 'ai' check (source in ('ai', 'manual')),
  replaces uuid references public.mt_items(id) on delete set null,   -- 앞 결정을 바꾸는 항목이면 그 앞 항목
  created_at timestamptz not null default now()
);
-- 의견을 주제별로 묶고 좋은 점·걱정을 나눈다(2026-12-25 더함)
alter table public.mt_items add column if not exists topic text not null default '' check (char_length(topic) <= 40);
alter table public.mt_items add column if not exists side text not null default '' check (side in ('', 'good', 'bad'));
-- 실시간 자막: 지금 하는 말 한 토막만 덮어쓴다(2026-12-25 더함)
alter table public.mt_meetings add column if not exists live text not null default '' check (char_length(live) <= 300);
alter table public.mt_meetings add column if not exists live_at timestamptz;
create index if not exists mt_items_meeting_idx on public.mt_items(meeting_id, created_at);

alter table public.mt_meetings enable row level security;
alter table public.mt_chunks enable row level security;
alter table public.mt_items enable row level security;
revoke all on public.mt_meetings, public.mt_chunks, public.mt_items from anon, authenticated;
