create or replace function public.replace_class_timetable(p_subject_ids text[], p_slots jsonb)
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
  n integer;
begin
  delete from timetables where subject_id::text = any(p_subject_ids);

  insert into timetables (subject_id, day_of_week, start_time, end_time, room)
  select
    (select s.subject_id from subjects s where s.subject_id::text = x->>'subject_id'),
    (x->>'day_of_week')::int,
    (x->>'start_time')::time,
    (x->>'end_time')::time,
    nullif(x->>'room', '')
  from jsonb_array_elements(p_slots) as x;

  get diagnostics n = row_count;
  return n;
end $$;

revoke all on function public.replace_class_timetable(text[], jsonb) from public, anon, authenticated;
grant execute on function public.replace_class_timetable(text[], jsonb) to service_role;
