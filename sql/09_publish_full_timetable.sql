-- sql/09_publish_full_timetable.sql
-- Makes a whole draft timetable live in one step.
-- Dry run by default: returns every problem and changes nothing.
-- Real run: archives the previous live version, marks this one live, writes one audit row.
-- Only the draft's own entries are checked; legacy `timetables` rows are not touched.

create or replace function public.publish_full_timetable(
  p_version_id bigint,
  p_admin_id   bigint,
  p_dry_run    boolean default true
)
returns json
language plpgsql
security definer
set search_path = public
as $fn$
declare
  c_last_period constant int := 8;
  v_status     text;
  v_entries    int;
  v_sections   int;
  v_n          int;
  v_sample     text;
  v_issues     jsonb := '[]'::jsonb;
  v_archived   bigint[];
begin
  if not exists (select 1 from admins where id = p_admin_id) then
    raise exception 'Not an administrator';
  end if;

  select status into v_status from timetable_versions
   where id = p_version_id for update;
  if not found then
    raise exception 'Version not found';
  end if;
  if v_status <> 'draft' then
    raise exception 'Only a draft can go live (status is %)', v_status;
  end if;

  select count(*), count(distinct section_id) into v_entries, v_sections
    from timetable_entries where version_id = p_version_id;
  if v_entries = 0 then
    raise exception 'This version has no entries';
  end if;

  -- 1. Every block fits inside the day
  select count(*) into v_n from timetable_entries
   where version_id = p_version_id
     and (period_no < 1 or block_len < 1 or period_no + block_len - 1 > c_last_period);
  if v_n > 0 then
    v_issues := v_issues || jsonb_build_object('rule', 'bad_period_or_block', 'count', v_n);
  end if;

  -- 2. Theory and lab need a subject code
  select count(*) into v_n from timetable_entries
   where version_id = p_version_id and kind in ('theory', 'lab')
     and nullif(btrim(subject_code), '') is null;
  if v_n > 0 then
    v_issues := v_issues || jsonb_build_object('rule', 'missing_subject', 'count', v_n);
  end if;

  -- 3. A faculty code must exist in the faculty table
  select count(*) into v_n from timetable_entries e
   where e.version_id = p_version_id
     and nullif(btrim(e.faculty_code), '') is not null
     and not exists (select 1 from faculty f where f.faculty_code = e.faculty_code);
  if v_n > 0 then
    v_issues := v_issues || jsonb_build_object('rule', 'unknown_faculty_code', 'count', v_n);
  end if;

  -- 4. A faculty code that is switched off cannot be used
  select count(*) into v_n from timetable_entries e
    join faculty f on f.faculty_code = e.faculty_code
   where e.version_id = p_version_id and not f.is_active;
  if v_n > 0 then
    v_issues := v_issues || jsonb_build_object('rule', 'inactive_faculty_code', 'count', v_n);
  end if;

  -- 5. A faculty code linked to a teacher login needs an approved account
  select count(*) into v_n from timetable_entries e
    join faculty f on f.faculty_code = e.faculty_code
    join teachers t on t.teacher_id = f.teacher_id
   where e.version_id = p_version_id and t.status <> 'approved';
  if v_n > 0 then
    v_issues := v_issues || jsonb_build_object('rule', 'teacher_not_approved', 'count', v_n);
  end if;

  -- 6. A section cannot have two classes in the same period
  select count(*) into v_n from timetable_entries a
    join timetable_entries b
      on b.version_id = a.version_id and b.section_id = a.section_id
     and b.weekday = a.weekday and a.id < b.id
     and a.period_no < b.period_no + b.block_len
     and b.period_no < a.period_no + a.block_len
   where a.version_id = p_version_id;
  if v_n > 0 then
    v_issues := v_issues || jsonb_build_object('rule', 'section_double_booked', 'count', v_n);
  end if;

  -- 7. A teacher cannot teach two classes in the same period
  select count(*) into v_n from timetable_entries a
    join timetable_entries b
      on b.version_id = a.version_id and b.faculty_code = a.faculty_code
     and b.weekday = a.weekday and a.id < b.id
     and a.period_no < b.period_no + b.block_len
     and b.period_no < a.period_no + a.block_len
   where a.version_id = p_version_id
     and nullif(btrim(a.faculty_code), '') is not null
     and a.kind in ('theory', 'lab', 'training')
     and b.kind in ('theory', 'lab', 'training');
  if v_n > 0 then
    select string_agg(m, '; ') into v_sample from (
      select format('%s with %s, day %s, period %s', a.faculty_code, b.id, a.weekday, a.period_no) as m
        from timetable_entries a
        join timetable_entries b
          on b.version_id = a.version_id and b.faculty_code = a.faculty_code
         and b.weekday = a.weekday and a.id < b.id
         and a.period_no < b.period_no + b.block_len
         and b.period_no < a.period_no + a.block_len
       where a.version_id = p_version_id
         and nullif(btrim(a.faculty_code), '') is not null
         and a.kind in ('theory', 'lab', 'training')
         and b.kind in ('theory', 'lab', 'training')
       limit 10) s;
    v_issues := v_issues || jsonb_build_object('rule', 'teacher_clash', 'count', v_n, 'examples', v_sample);
  end if;

  -- 8. A room cannot host two classes in the same period (blank room = not set, never a clash)
  select count(*) into v_n from timetable_entries a
    join timetable_entries b
      on b.version_id = a.version_id and b.room = a.room
     and b.weekday = a.weekday and a.id < b.id
     and a.period_no < b.period_no + b.block_len
     and b.period_no < a.period_no + a.block_len
   where a.version_id = p_version_id
     and nullif(btrim(a.room), '') is not null;
  if v_n > 0 then
    select string_agg(m, '; ') into v_sample from (
      select format('room %s, day %s, period %s', a.room, a.weekday, a.period_no) as m
        from timetable_entries a
        join timetable_entries b
          on b.version_id = a.version_id and b.room = a.room
         and b.weekday = a.weekday and a.id < b.id
         and a.period_no < b.period_no + b.block_len
         and b.period_no < a.period_no + a.block_len
       where a.version_id = p_version_id
         and nullif(btrim(a.room), '') is not null
       limit 10) s;
    v_issues := v_issues || jsonb_build_object('rule', 'room_clash', 'count', v_n, 'examples', v_sample);
  end if;

  -- Dry run, or any problem found: report and change nothing.
  if p_dry_run or jsonb_array_length(v_issues) > 0 then
    return json_build_object(
      'dry_run', p_dry_run,
      'published', false,
      'entries', v_entries,
      'sections', v_sections,
      'issues', v_issues
    );
  end if;

  -- Real run: archive the previous live version(s), make this one live, write one audit row.
  select coalesce(array_agg(id), '{}') into v_archived
    from timetable_versions where status = 'published' and id <> p_version_id;

  update timetable_versions
     set status = 'archived', updated_at = now()
   where id = any(v_archived);

  update timetable_versions
     set status = 'published', approved_by = p_admin_id::text,
         published_at = now(), updated_at = now()
   where id = p_version_id;

  insert into timetable_changes (version_id, action, before_json, after_json, changed_by, changed_at)
  values (p_version_id, 'update',
          jsonb_build_object('archived_version_ids', v_archived),
          jsonb_build_object('event', 'publish_full', 'entries', v_entries, 'sections', v_sections),
          p_admin_id::text, now());

  return json_build_object(
    'dry_run', false,
    'published', true,
    'entries', v_entries,
    'sections', v_sections,
    'archived_version_ids', v_archived
  );
end;
$fn$;

revoke all on function public.publish_full_timetable(bigint, bigint, boolean)
  from public, anon, authenticated;

-- The old one-step publish must not remain callable.
drop function if exists public.timetable_publish(bigint, text);

-- ROLLBACK (manual): set the archived version back to published and this one to draft,
-- then write one audit row describing the rollback. No entry or legacy row was changed,
-- so nothing needs restoring from backup.
