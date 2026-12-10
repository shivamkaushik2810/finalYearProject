-- 06_leave_in_correct_attendance.sql
-- Leave wins at the database level: a teacher (or a direct RPC call) cannot set a
-- student with approved leave on that class day to Present.
-- Same function signature as sql/04_batch2.sql, so grants are kept.
-- Run in the Supabase SQL editor. Keep this file AFTER 04 if you ever re-run 04.

create or replace function public.correct_attendance(
  p_log_id text, p_teacher_id text, p_new_present boolean, p_reason text)
returns json language plpgsql security definer set search_path = public as $$
declare v_log record; v_old boolean; v_day date;
begin
  if p_reason is null or length(trim(p_reason)) < 5 then
    raise exception 'Reason must be at least 5 characters'; end if;

  select l.* into v_log from attendance_logs l
    join subjects s on s.subject_id = l.subject_id
   where l.id::text = p_log_id and s.teacher_id::text = p_teacher_id
   for update of l;
  if not found then raise exception 'Record not found or not your subject'; end if;

  v_day := v_log.timestamp::date;
  if p_new_present and exists (
       select 1 from leave_requests r
        where r.student_id = v_log.student_id::text
          and r.subject_id = v_log.subject_id::text
          and r.status = 'approved'
          and v_day between r.start_date and r.end_date) then
    raise exception 'Leave takes priority: this student has approved leave for that class';
  end if;

  v_old := coalesce(v_log.is_present, false);
  if v_old = p_new_present then raise exception 'No change: status already set'; end if;

  update attendance_logs
     set is_present = p_new_present,
         is_excused = case when p_new_present then false else is_excused end
   where id = v_log.id;

  insert into attendance_audit_log(log_id, student_id, subject_id, changed_by, old_value, new_value, reason)
  values (p_log_id, v_log.student_id::text, v_log.subject_id::text, p_teacher_id, v_old, p_new_present, trim(p_reason));
  return json_build_object('ok', true);
end $$;

revoke all on function public.correct_attendance(text,text,boolean,text) from public, anon, authenticated;
grant execute on function public.correct_attendance(text,text,boolean,text) to service_role;
