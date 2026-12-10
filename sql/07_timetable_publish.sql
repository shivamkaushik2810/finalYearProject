-- sql/07_timetable_publish.sql
-- Publishes one section's draft timetable version.
-- Admin-only, single transaction. Regenerates legacy `timetables` rows for that
-- section only (matched by subjects.year and subjects.section).
-- Dry run by default: returns what would happen and changes nothing.

-- 1. Teachers get a faculty code (nullable; unique when present).
alter table teachers add column if not exists faculty_code text;

do $$
begin
  if exists (
    select 1 from teachers where faculty_code is not null
    group by faculty_code having count(*) > 1
  ) then
    raise exception 'Duplicate faculty_code values exist in teachers. Fix them, then re-run.';
  end if;
end $$;

create unique index if not exists teachers_faculty_code_key
  on teachers (faculty_code) where faculty_code is not null;

-- 2. Publish function.
create or replace function publish_timetable_section(
  p_version_id bigint,
  p_section_id bigint,
  p_admin_id   bigint,
  p_dry_run    boolean default true
)
returns json
language plpgsql
security definer
set search_path = public
as $$
declare
  v_ver          timetable_versions%rowtype;
  v_sec          sections%rowtype;
  v_issues       jsonb := '[]'::jsonb;
  v_entry_count  int;
  v_missing_code int;
  v_unmapped     int;
  v_not_approved int;
  v_old_legacy   int;
  v_prev_pub_id  bigint;
begin
  if not exists (select 1 from admins where id = p_admin_id) then
    raise exception 'Not an administrator';
  end if;

  select * into v_ver from timetable_versions where id = p_version_id for update;
  if not found then raise exception 'Version not found'; end if;
  if v_ver.status <> 'draft' then
    raise exception 'Only a draft version can be published (status is %)', v_ver.status;
  end if;

  select * into v_sec from sections where id = p_section_id;
  if not found then raise exception 'Section not found'; end if;

  select count(*) into v_entry_count
    from timetable_entries
   where version_id = p_version_id and section_id = p_section_id;
  if v_entry_count = 0 then
    raise exception 'Draft has no entries for this section';
  end if;

  select count(*) into v_missing_code
    from timetable_entries e
   where e.version_id = p_version_id and e.section_id = p_section_id
     and (e.faculty_code is null or trim(e.faculty_code) = '');
  if v_missing_code > 0 then
    v_issues := v_issues || jsonb_build_object('rule', 'missing_faculty', 'count', v_missing_code);
  end if;

  select count(*) into v_unmapped
    from timetable_entries e
   where e.version_id = p_version_id and e.section_id = p_section_id
     and e.faculty_code is not null
     and not exists (select 1 from teachers t where t.faculty_code = e.faculty_code);
  if v_unmapped > 0 then
    v_issues := v_issues || jsonb_build_object('rule', 'unmapped_faculty', 'count', v_unmapped);
  end if;

  select count(*) into v_not_approved
    from timetable_entries e
    join teachers t on t.faculty_code = e.faculty_code
   where e.version_id = p_version_id and e.section_id = p_section_id
     and t.status <> 'approved';
  if v_not_approved > 0 then
    v_issues := v_issues || jsonb_build_object('rule', 'teacher_not_approved', 'count', v_not_approved);
  end if;

  if exists (
    select 1
      from timetable_entries e
      join timetable_versions pv on pv.section_id = e.section_id and pv.status = 'published'
      join timetable_entries o
        on o.version_id = pv.id
       and o.weekday = e.weekday and o.period_no = e.period_no
       and o.faculty_code = e.faculty_code
       and o.section_id <> e.section_id
     where e.version_id = p_version_id and e.section_id = p_section_id
  ) then
    v_issues := v_issues || jsonb_build_object('rule', 'teacher_clash');
  end if;

  if exists (
    select 1
      from timetable_entries e
      join timetable_entries o
        on o.weekday = e.weekday and o.period_no = e.period_no
       and o.room = e.room and o.section_id <> e.section_id
      join timetable_versions pv on pv.id = o.version_id and pv.status = 'published'
     where e.version_id = p_version_id and e.section_id = p_section_id
       and e.room is not null
  ) then
    v_issues := v_issues || jsonb_build_object('rule', 'room_clash');
  end if;

  select count(*) into v_old_legacy
    from timetables t
    join subjects s on s.subject_id = t.subject_id
   where s.year::text = v_sec.year_code::text
     and s.section = regexp_replace(v_sec.code, '^[0-9]+', '');

  -- Dry run or blocking issues: return the report and change nothing.
  if p_dry_run or jsonb_array_length(v_issues) > 0 then
    return json_build_object(
      'dry_run', p_dry_run,
      'published', false,
      'issues', v_issues,
      'entries', v_entry_count,
      'legacy_rows_to_replace', v_old_legacy
    );
  end if;

  select id into v_prev_pub_id from timetable_versions
   where section_id = p_section_id and status = 'published' and id <> p_version_id
   for update;
  if v_prev_pub_id is not null then
    update timetable_versions set status = 'archived', updated_at = now()
     where id = v_prev_pub_id;
  end if;

  update timetable_versions
     set status = 'published', approved_by = p_admin_id::text,
         published_at = now(), updated_at = now()
   where id = p_version_id;

  delete from timetables t
   using subjects s
   where s.subject_id = t.subject_id
     and s.year::text = v_sec.year_code::text
     and s.section = regexp_replace(v_sec.code, '^[0-9]+', '');

  insert into timetable_changes (version_id, action, before_json, after_json, changed_by, changed_at)
  values (p_version_id, 'publish',
          jsonb_build_object('archived_version_id', v_prev_pub_id),
          jsonb_build_object('entries', v_entry_count, 'section_id', p_section_id),
          p_admin_id::text, now());

  return json_build_object(
    'dry_run', false,
    'published', true,
    'entries', v_entry_count,
    'archived_version_id', v_prev_pub_id
  );
end;
$$;

revoke all on function publish_timetable_section(bigint, bigint, bigint, boolean)
  from public, anon, authenticated;
grant execute on function publish_timetable_section(bigint, bigint, bigint, boolean)
  to service_role;

-- ROLLBACK (manual; take a backup of `timetables` before any real publish):
-- drop function if exists publish_timetable_section(bigint, bigint, bigint, boolean);
-- drop index if exists teachers_faculty_code_key;
-- alter table teachers drop column if exists faculty_code;
