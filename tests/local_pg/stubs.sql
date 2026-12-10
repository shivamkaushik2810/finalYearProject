-- LOCAL ONLY. Stub tables match production column definitions for the columns the override touches.
create table timetable_versions (id bigint primary key);
create table admins (
  id bigint generated always as identity primary key,
  username text, name text, password text,
  failed_attempts integer default 0, locked_until timestamptz,
  created_at timestamptz default now());
create table teachers (teacher_id uuid primary key, name text);
create table teacher_codes (
  code text not null,
  teacher_id uuid not null references teachers(teacher_id),
  created_at timestamptz not null default now());
create table faculty_substitutions (
  id bigint generated always as identity primary key,
  version_id bigint not null references timetable_versions(id),
  substitution_date date not null,
  weekday smallint not null check (weekday between 1 and 6),
  period_no smallint not null check (period_no between 1 and 8),
  section_code text not null, subject_code text not null, room text,
  original_teacher_code text not null,
  substitute_teacher_id uuid references teachers(teacher_id) on delete restrict,
  status text not null check (status in ('proposed','assigned','unassigned')),
  score numeric, factors jsonb, alternatives jsonb, reasons text,
  created_by text not null,
  created_at timestamptz not null default now(),
  accepted_at timestamptz, decided_by text,
  check ((status = 'unassigned') = (substitute_teacher_id is null)));
create table substitution_exclusions (
  id bigint generated always as identity primary key,
  version_id bigint not null references timetable_versions(id),
  substitution_date date not null,
  section_code text not null,
  period_no smallint not null check (period_no between 1 and 8),
  teacher_id uuid not null references teachers(teacher_id) on delete restrict,
  reason text not null, created_by text not null,
  created_at timestamptz not null default now(),
  unique (version_id, substitution_date, section_code, period_no, teacher_id));
create table faculty_substitution_events (
  id bigint generated always as identity primary key,
  substitution_id bigint not null references faculty_substitutions(id),
  action text not null check (action in ('confirm','reject','override','accept','decline')),
  from_status text, to_status text,
  actor text not null, note text,
  "at" timestamptz not null default now());

create table harness_results (n int generated always as identity, name text, ok boolean, detail text);
create function rec_result(p_name text, p_ok boolean, p_detail text) returns void language sql as $$
  insert into harness_results (name, ok, detail) values (p_name, p_ok, p_detail);
$$;

create function reset_fixtures() returns void language plpgsql as $$
begin
  truncate faculty_substitution_events, substitution_exclusions, faculty_substitutions,
           teacher_codes, teachers, timetable_versions, admins restart identity cascade;
  insert into admins (username, name, password) values ('admin', 'Admin', 'x');   -- id 1
  insert into timetable_versions (id) values (9);
  insert into teachers (teacher_id, name) values
    ('aaaaaaaa-0000-0000-0000-000000000001', 'RM'),
    ('aaaaaaaa-0000-0000-0000-000000000002', 'PS'),
    ('aaaaaaaa-0000-0000-0000-000000000003', 'VK'),
    ('aaaaaaaa-0000-0000-0000-000000000004', 'NOCODE');
  insert into teacher_codes (code, teacher_id) values
    ('RM', 'aaaaaaaa-0000-0000-0000-000000000001'),
    ('PS', 'aaaaaaaa-0000-0000-0000-000000000002'),
    ('VK', 'aaaaaaaa-0000-0000-0000-000000000003');
  insert into faculty_substitutions (version_id, substitution_date, weekday, period_no, section_code,
    subject_code, original_teacher_code, substitute_teacher_id, status, created_by)
  values (9, '2026-11-25', 3, 6, '3D', 'BCS603', 'RM', 'aaaaaaaa-0000-0000-0000-000000000002', 'assigned', 'test');
end $$;

