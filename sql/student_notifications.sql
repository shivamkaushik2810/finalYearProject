create table if not exists student_notifications (
  id bigserial primary key,
  student_id text not null,
  subject_id text,
  kind text not null check (kind in ('present','absent','excused','cancelled','info')),
  title text not null,
  body text,
  created_at timestamptz not null default now(),
  read_at timestamptz
);
create index if not exists student_notifications_student_idx
  on student_notifications (student_id, read_at, created_at desc);
-- RLS on, no policies: the anon key cannot read or write this table.
-- The server uses the service key, so the portal still works.
alter table student_notifications enable row level security;
