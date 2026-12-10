-- 03_fk_candidates.sql  READ-ONLY.
-- Step A: column types. A foreign key needs identical types on both sides.
select table_name, column_name, udt_name as type
from information_schema.columns
where table_schema = 'public'
  and (table_name, column_name) in (
    ('attendance_scans','session_id'), ('attendance_scans','student_id'), ('attendance_scans','subject_id'),
    ('attendance_sessions','id'), ('attendance_sessions','subject_id'), ('attendance_sessions','teacher_id'),
    ('students','student_id'), ('subjects','subject_id'), ('teachers','teacher_id'),
    ('alert_log','student_id'), ('eligibility_settings','subject_id'),
    ('condonation_decisions','subject_id'), ('condonation_decisions','student_id'),
    ('subject_geofence','subject_id'), ('subject_slots','subject_id'),
    ('leave_requests','student_id'), ('leave_requests','subject_id'), ('leave_requests','reviewed_by')
  )
order by table_name, column_name;

-- Step B: orphan counts (NULL child values are allowed by a foreign key, so they are skipped).
select 'attendance_scans.session_id -> attendance_sessions.id' as candidate,
       count(*) as orphans
from attendance_scans c
where c.session_id is not null
  and not exists (select 1 from attendance_sessions p where p.id::text = c.session_id::text)
union all
select 'attendance_scans.student_id -> students.student_id', count(*)
from attendance_scans c
where c.student_id is not null
  and not exists (select 1 from students p where p.student_id::text = c.student_id::text)
union all
select 'attendance_scans.subject_id -> subjects.subject_id', count(*)
from attendance_scans c
where c.subject_id is not null
  and not exists (select 1 from subjects p where p.subject_id::text = c.subject_id::text)
union all
select 'attendance_sessions.subject_id -> subjects.subject_id', count(*)
from attendance_sessions c
where c.subject_id is not null
  and not exists (select 1 from subjects p where p.subject_id::text = c.subject_id::text)
union all
select 'attendance_sessions.teacher_id -> teachers.teacher_id', count(*)
from attendance_sessions c
where c.teacher_id is not null
  and not exists (select 1 from teachers p where p.teacher_id::text = c.teacher_id::text)
union all
select 'alert_log.student_id -> students.student_id', count(*)
from alert_log c
where c.student_id is not null
  and not exists (select 1 from students p where p.student_id::text = c.student_id::text)
union all
select 'leave_requests.student_id -> students.student_id', count(*)
from leave_requests c
where c.student_id is not null
  and not exists (select 1 from students p where p.student_id::text = c.student_id::text)
union all
select 'leave_requests.subject_id -> subjects.subject_id', count(*)
from leave_requests c
where c.subject_id is not null
  and not exists (select 1 from subjects p where p.subject_id::text = c.subject_id::text)
union all
select 'eligibility_settings.subject_id -> subjects.subject_id', count(*)
from eligibility_settings c
where c.subject_id is not null
  and not exists (select 1 from subjects p where p.subject_id::text = c.subject_id::text)
union all
select 'subject_slots.subject_id -> subjects.subject_id', count(*)
from subject_slots c
where c.subject_id is not null
  and not exists (select 1 from subjects p where p.subject_id::text = c.subject_id::text)
union all
select 'subject_geofence.subject_id -> subjects.subject_id', count(*)
from subject_geofence c
where c.subject_id is not null
  and not exists (select 1 from subjects p where p.subject_id::text = c.subject_id::text)
union all
select 'condonation_decisions.subject_id -> subjects.subject_id', count(*)
from condonation_decisions c
where c.subject_id is not null
  and not exists (select 1 from subjects p where p.subject_id::text = c.subject_id::text)
union all
select 'condonation_decisions.student_id -> students.student_id', count(*)
from condonation_decisions c
where c.student_id is not null
  and not exists (select 1 from students p where p.student_id::text = c.student_id::text)
order by candidate;