-- sql/10_academic_master.sql
-- Phase 2: additive migration. Creates the am_* academic master tables, triggers and RLS.
-- Does not modify any existing table, row, trigger, or timetable version (version 20 untouched).
-- ALREADY APPLIED to staging and production. Do not paste into an environment that has these
-- tables: the preflight below raises an error by design. Kept here for fresh environments.

begin;

-- 0. Preflight: abort if any target name already exists.
do $$
declare t text;
begin
  foreach t in array array[
    'am_courses','am_branches','am_academic_years','am_sessions','am_sections',
    'am_subjects','am_subject_sections','am_teachers','am_teacher_eligibility',
    'am_faculty_assignments','am_audit_logs'
  ] loop
    if to_regclass('public.' || t) is not null then
      raise exception 'Preflight failed: public.% already exists. Nothing was created.', t;
    end if;
  end loop;
end $$;

-- 1. Courses
create table am_courses (
  id uuid primary key default gen_random_uuid(),
  course_code text not null unique check (length(btrim(course_code)) > 0),
  course_name text not null,
  duration_years int not null check (duration_years between 1 and 6),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 2. Branches
create table am_branches (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references am_courses(id) on delete restrict,
  branch_code text not null check (length(btrim(branch_code)) > 0),
  branch_name text not null,
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint am_branches_code_uq unique (course_id, branch_code),
  constraint am_branches_course_uq unique (id, course_id)
);

-- 3. Academic years
create table am_academic_years (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references am_courses(id) on delete restrict,
  year_number int not null check (year_number >= 1),
  year_name text not null,
  is_active boolean not null default true,
  constraint am_years_uq unique (course_id, year_number),
  constraint am_years_course_uq unique (id, course_id)
);

-- 4. Academic sessions (at most one current)
create table am_sessions (
  id uuid primary key default gen_random_uuid(),
  session_code text not null unique,
  start_date date not null,
  end_date date not null,
  is_current boolean not null default false,
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint am_sessions_dates check (end_date > start_date)
);
create unique index am_sessions_one_current on am_sessions (is_current) where is_current;

-- 5. Sections (composite FKs keep branch and year in the same course)
create table am_sections (
  id uuid primary key default gen_random_uuid(),
  academic_session_id uuid not null references am_sessions(id) on delete restrict,
  course_id uuid not null references am_courses(id) on delete restrict,
  branch_id uuid not null,
  academic_year_id uuid not null,
  section_code text not null check (length(btrim(section_code)) > 0),
  section_name text,
  semester_number int not null check (semester_number between 1 and 12),
  capacity int check (capacity is null or capacity > 0),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint am_sections_branch_fk foreign key (branch_id, course_id)
    references am_branches(id, course_id) on delete restrict,
  constraint am_sections_year_fk foreign key (academic_year_id, course_id)
    references am_academic_years(id, course_id) on delete restrict,
  constraint am_sections_uq unique (academic_session_id, branch_id, academic_year_id, section_code),
  constraint am_sections_session_uq unique (id, academic_session_id)
);
create index am_sections_branch_idx on am_sections (branch_id);

-- 6. Subjects (branch optional: common subjects have none)
create table am_subjects (
  id uuid primary key default gen_random_uuid(),
  course_id uuid not null references am_courses(id) on delete restrict,
  branch_id uuid,
  subject_code text not null check (length(btrim(subject_code)) > 0),
  subject_name text not null,
  semester_number int not null check (semester_number between 1 and 12),
  subject_type text not null check (subject_type in ('Theory','Practical','Lab','Elective','Project','Other')),
  credits numeric(4,1) check (credits is null or credits >= 0),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint am_subjects_branch_fk foreign key (branch_id, course_id)
    references am_branches(id, course_id) on delete restrict,
  constraint am_subjects_code_uq unique (course_id, subject_code)
);
create index am_subjects_branch_idx on am_subjects (branch_id);

-- 7. Subjects required by each section
create table am_subject_sections (
  id uuid primary key default gen_random_uuid(),
  section_id uuid not null references am_sections(id) on delete restrict,
  subject_id uuid not null references am_subjects(id) on delete restrict,
  weekly_periods int not null check (weekly_periods between 0 and 30),
  is_mandatory boolean not null default true,
  created_at timestamptz not null default now(),
  constraint am_subject_sections_uq unique (section_id, subject_id)
);
create index am_subject_sections_subject_idx on am_subject_sections (subject_id);

-- 8. Teachers (legacy_teacher_id bridges to the existing teachers table; text on purpose)
create table am_teachers (
  id uuid primary key default gen_random_uuid(),
  faculty_code text not null unique check (length(btrim(faculty_code)) > 0),
  full_name text not null,
  email text,
  phone text,
  department_branch_id uuid references am_branches(id) on delete restrict,
  designation text,
  employment_status text not null default 'regular'
    check (employment_status in ('regular','contract','visiting','on_leave','left')),
  legacy_teacher_id text unique,
  linked_auth_user_id text,
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 9. Teacher eligibility (may teach this subject)
create table am_teacher_eligibility (
  id uuid primary key default gen_random_uuid(),
  teacher_id uuid not null references am_teachers(id) on delete restrict,
  subject_id uuid not null references am_subjects(id) on delete restrict,
  approval_status text not null default 'pending'
    check (approval_status in ('pending','approved','revoked')),
  approved_by text,
  notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint am_elig_uq unique (teacher_id, subject_id)
);
create index am_elig_subject_idx on am_teacher_eligibility (subject_id) where approval_status = 'approved';

-- 10. Actual faculty assignments (ended, never deleted)
create table am_faculty_assignments (
  id uuid primary key default gen_random_uuid(),
  academic_session_id uuid not null,
  section_id uuid not null,
  subject_id uuid not null references am_subjects(id) on delete restrict,
  teacher_id uuid not null references am_teachers(id) on delete restrict,
  assignment_type text not null check (assignment_type in ('primary','co_teacher','substitute')),
  status text not null default 'active' check (status in ('active','ended','cancelled')),
  effective_from date not null,
  effective_to date,
  assigned_by text,
  notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint am_fa_section_fk foreign key (section_id, academic_session_id)
    references am_sections(id, academic_session_id) on delete restrict,
  constraint am_fa_dates check (effective_to is null or effective_to >= effective_from)
);
create unique index am_fa_one_active_primary
  on am_faculty_assignments (section_id, subject_id)
  where assignment_type = 'primary' and status = 'active';
create index am_fa_teacher_active_idx on am_faculty_assignments (teacher_id) where status = 'active';
create index am_fa_section_idx on am_faculty_assignments (section_id);
create index am_fa_subject_idx on am_faculty_assignments (subject_id);

-- 11. Append-only audit log
create table am_audit_logs (
  id bigserial primary key,
  actor text not null,
  action text not null check (length(btrim(action)) > 0),
  entity_table text not null,
  entity_id text not null,
  previous_data jsonb,
  updated_data jsonb,
  changed_at timestamptz not null default now()
);

-- Triggers

create or replace function am_check_subject_section() returns trigger
language plpgsql set search_path = public as $$
declare s_sem int; sub_sem int;
begin
  select semester_number into s_sem from am_sections where id = new.section_id;
  select semester_number into sub_sem from am_subjects where id = new.subject_id;
  if s_sem is distinct from sub_sem then
    raise exception 'Semester mismatch: section is semester %, subject is semester %', s_sem, sub_sem;
  end if;
  return new;
end $$;
create trigger am_ss_check before insert or update on am_subject_sections
  for each row execute function am_check_subject_section();

create or replace function am_check_subject_course() returns trigger
language plpgsql set search_path = public as $$
declare s_course uuid; sub_course uuid;
begin
  select course_id into s_course from am_sections where id = new.section_id;
  select course_id into sub_course from am_subjects where id = new.subject_id;
  if s_course is distinct from sub_course then
    raise exception 'Course mismatch: section and subject belong to different courses';
  end if;
  return new;
end $$;
drop trigger if exists am_ss_course_check on am_subject_sections;
create trigger am_ss_course_check before insert or update on am_subject_sections
  for each row execute function am_check_subject_course();

create or replace function am_check_assignment() returns trigger
language plpgsql set search_path = public as $$
declare t_active boolean;
begin
  if new.status <> 'active' then
    return new;
  end if;
  select is_active into t_active from am_teachers where id = new.teacher_id;
  if not coalesce(t_active, false) then
    raise exception 'Teacher is inactive';
  end if;
  if not exists (select 1 from am_teacher_eligibility e
                 where e.teacher_id = new.teacher_id and e.subject_id = new.subject_id
                   and e.approval_status = 'approved') then
    raise exception 'Teacher is not approved for this subject';
  end if;
  if not exists (select 1 from am_subject_sections ss
                 where ss.section_id = new.section_id and ss.subject_id = new.subject_id) then
    raise exception 'Subject is not mapped to this section';
  end if;
  return new;
end $$;
create trigger am_fa_check before insert or update on am_faculty_assignments
  for each row execute function am_check_assignment();

create or replace function am_audit_immutable() returns trigger
language plpgsql set search_path = public as $$
begin
  raise exception 'am_audit_logs is append-only';
end $$;
create trigger am_audit_no_change before update or delete on am_audit_logs
  for each row execute function am_audit_immutable();

-- Row-level security: enabled, no policies. The server uses the service role (bypasses RLS).
alter table am_courses enable row level security;
alter table am_branches enable row level security;
alter table am_academic_years enable row level security;
alter table am_sessions enable row level security;
alter table am_sections enable row level security;
alter table am_subjects enable row level security;
alter table am_subject_sections enable row level security;
alter table am_teachers enable row level security;
alter table am_teacher_eligibility enable row level security;
alter table am_faculty_assignments enable row level security;
alter table am_audit_logs enable row level security;

revoke all on table am_courses, am_branches, am_academic_years, am_sessions, am_sections,
  am_subjects, am_subject_sections, am_teachers, am_teacher_eligibility,
  am_faculty_assignments, am_audit_logs from anon, authenticated;

commit;
