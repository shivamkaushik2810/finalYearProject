-- sql/11_published_version_audit.sql
-- Phase 5: audit every change to a PUBLISHED timetable version. Published versions stay editable.
-- Additive: creates one table and two triggers. Changes no existing rows.
-- NOT APPLIED to any database yet. Apply to staging or local Postgres first.

begin;

create table if not exists timetable_published_audit (
  id bigserial primary key,
  version_id bigint not null,
  table_name text not null check (table_name in ('timetable_entries', 'timetable_versions')),
  operation text not null check (operation in ('INSERT', 'UPDATE', 'DELETE')),
  row_id text,
  before_data jsonb,
  after_data jsonb,
  changed_by text not null default current_user,
  changed_at timestamptz not null default now()
);

create index if not exists timetable_published_audit_version_idx
  on timetable_published_audit (version_id, changed_at);

-- Append-only: block UPDATE and DELETE on the audit itself.
create or replace function timetable_published_audit_immutable() returns trigger
language plpgsql set search_path = public as $$
begin
  raise exception 'timetable_published_audit is append-only';
end $$;

drop trigger if exists timetable_published_audit_no_change on timetable_published_audit;
create trigger timetable_published_audit_no_change
  before update or delete on timetable_published_audit
  for each row execute function timetable_published_audit_immutable();

-- Entries: log changes that belong to a published version.
create or replace function timetable_entries_published_audit() returns trigger
language plpgsql set search_path = public as $$
declare v_id bigint; v_status text;
begin
  v_id := case when tg_op = 'DELETE' then old.version_id else new.version_id end;
  select status into v_status from timetable_versions where id = v_id;
  if v_status = 'published' then
    insert into timetable_published_audit
      (version_id, table_name, operation, row_id, before_data, after_data)
    values (
      v_id, 'timetable_entries', tg_op,
      coalesce(new.id, old.id)::text,
      case when tg_op in ('UPDATE', 'DELETE') then to_jsonb(old) end,
      case when tg_op in ('INSERT', 'UPDATE') then to_jsonb(new) end);
  end if;
  return case when tg_op = 'DELETE' then old else new end;
end $$;

drop trigger if exists timetable_entries_published_audit_trg on timetable_entries;
create trigger timetable_entries_published_audit_trg
  after insert or update or delete on timetable_entries
  for each row execute function timetable_entries_published_audit();

-- Header: log changes to a published version's own row.
create or replace function timetable_versions_published_audit() returns trigger
language plpgsql set search_path = public as $$
begin
  if tg_op = 'UPDATE' and old.status = 'published' then
    insert into timetable_published_audit
      (version_id, table_name, operation, row_id, before_data, after_data)
    values (old.id, 'timetable_versions', 'UPDATE', old.id::text,
            to_jsonb(old), to_jsonb(new));
  end if;
  return new;
end $$;

drop trigger if exists timetable_versions_published_audit_trg on timetable_versions;
create trigger timetable_versions_published_audit_trg
  after update on timetable_versions
  for each row execute function timetable_versions_published_audit();

-- Row-level security: no policies, service role only (matches the other new tables).
alter table timetable_published_audit enable row level security;
revoke all on table timetable_published_audit from anon, authenticated;

commit;
