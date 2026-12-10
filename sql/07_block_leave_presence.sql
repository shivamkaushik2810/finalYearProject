-- 07_block_leave_presence.sql
-- Database-level "leave wins": no update can set an approved-leave student to present.
create or replace function public.block_leave_presence()
returns trigger language plpgsql as $$
begin
  if new.is_present is true and coalesce(old.is_present, false) is false
     and exists (
       select 1 from leave_requests r
        where r.student_id = new.student_id::text
          and r.subject_id = new.subject_id::text
          and r.status = 'approved'
          and new."timestamp"::date between r.start_date and r.end_date) then
    raise exception 'Leave takes priority: this student has approved leave for that class';
  end if;
  return new;
end $$;

drop trigger if exists block_leave_presence on attendance_logs;
create trigger block_leave_presence
  before update on attendance_logs
  for each row execute function public.block_leave_presence();
