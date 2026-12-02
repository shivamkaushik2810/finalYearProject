-- sql/12_override_v2.sql  DRAFT, NOT APPLIED TO ANY DATABASE YET.
-- Adds an admin check inside the database and removes the consecutive-period check.
begin;

create or replace function public.faculty_substitution_override(
  p_id bigint, p_teacher_id uuid, p_reason text, p_actor text)
returns bigint
language plpgsql
security definer
set search_path = public
as $function$
declare
  s faculty_substitutions%rowtype;
  v_new_code text;
begin
  if not exists (select 1 from admins where id::text = p_actor) then
    raise exception 'not authorized: only an administrator can override a substitution';
  end if;
  if p_reason is null or char_length(btrim(p_reason)) < 5 then
    raise exception 'the reason must be at least 5 characters';
  end if;
  select * into s from faculty_substitutions where id = p_id for update;
  if not found then
    raise exception 'substitution % not found', p_id;
  end if;
  if s.status not in ('proposed','assigned','unassigned') then
    raise exception 'cannot change a % substitution', s.status;
  end if;
  if s.substitute_teacher_id is not distinct from p_teacher_id then
    raise exception 'that teacher is already the substitute for this class';
  end if;
  select code into v_new_code from teacher_codes where teacher_id = p_teacher_id limit 1;
  if v_new_code is null then
    raise exception 'that teacher has no timetable code';
  end if;
  if s.substitute_teacher_id is not null then
    insert into substitution_exclusions (version_id, substitution_date, section_code, period_no,
                                         teacher_id, reason, created_by)
    values (s.version_id, s.substitution_date, s.section_code, s.period_no,
            s.substitute_teacher_id, btrim(p_reason), p_actor)
    on conflict do nothing;
  end if;
  update faculty_substitutions
     set substitute_teacher_id = p_teacher_id, status = 'assigned',
         score = null, factors = null, reasons = null,
         decided_by = p_actor, accepted_at = null
   where id = p_id;
  insert into faculty_substitution_events (substitution_id, action, from_status, to_status, actor, note)
  values (p_id, 'override', s.status, 'assigned', p_actor, btrim(p_reason));
  return p_id;
end $function$;

revoke all on function public.faculty_substitution_override(bigint, uuid, text, text)
  from public, anon, authenticated;
grant execute on function public.faculty_substitution_override(bigint, uuid, text, text)
  to service_role;

commit;
