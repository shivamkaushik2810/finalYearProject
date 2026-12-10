-- 02_duplicate_audit.sql
-- READ-ONLY. Changes nothing. Run on the LOCAL database only.
-- Checks students.roll_no and subject codes (in their academic context),
-- for exact, case-insensitive and whitespace-insensitive duplicates,
-- plus NULL, blank, padded and NULL-context values.

with src as (
  select 'students.roll_no'::text             as check_name,
         student_id::text                     as rec_id,
         roll_no                              as raw_value,
         false                                as ctx_is_null,
         coalesce(roll_no, '<NULL>')          as exact_key,
         upper(btrim(coalesce(roll_no, '')))  as norm_key,
         (roll_no is not null and btrim(roll_no) <> '') as is_usable
  from students
  union all
  select 'subjects.subject_code',
         subject_id::text,
         subject_code,
         (course is null or year is null or section is null or academic_year is null),
         coalesce(course,'<NULL>')||' | '||coalesce(year,'<NULL>')||' | '||coalesce(section,'<NULL>')||' | '||
           coalesce(academic_year,'<NULL>')||' | '||coalesce(subject_code,'<NULL>'),
         upper(btrim(coalesce(course,'')))||'|'||upper(btrim(coalesce(year,'')))||'|'||
           upper(btrim(coalesce(section,'')))||'|'||upper(btrim(coalesce(academic_year,'')))||'|'||
           upper(btrim(coalesce(subject_code,''))),
         (subject_code is not null and btrim(subject_code) <> '')
  from subjects
),
exact_dup as (
  select check_name, 'exact duplicate'::text as match_type, exact_key as dup_key,
         count(*) as record_count,
         string_agg(rec_id, ', ' order by rec_id) as affected_ids
  from src where is_usable
  group by check_name, exact_key
  having count(*) > 1
),
variant_dup as (
  -- same value after upper/trim, but written differently (includes exact duplicates in the group)
  select check_name, 'case or space variant'::text, norm_key,
         count(*), string_agg(rec_id, ', ' order by rec_id)
  from src where is_usable
  group by check_name, norm_key
  having count(distinct exact_key) > 1
),
quality as (
  select check_name, 'NULL value'::text, '<NULL>'::text, count(*),
         string_agg(rec_id, ', ' order by rec_id)
  from src where raw_value is null group by check_name
  union all
  select check_name, 'blank or spaces only', '<BLANK>', count(*),
         string_agg(rec_id, ', ' order by rec_id)
  from src where raw_value is not null and btrim(raw_value) = '' group by check_name
  union all
  select check_name, 'leading or trailing spaces', raw_value, count(*),
         string_agg(rec_id, ', ' order by rec_id)
  from src where raw_value is not null and raw_value <> btrim(raw_value)
  group by check_name, raw_value
  union all
  select check_name, 'NULL academic context', '<CONTEXT>', count(*),
         string_agg(rec_id, ', ' order by rec_id)
  from src where ctx_is_null group by check_name
)
select * from (
  select * from exact_dup
  union all select * from variant_dup
  union all select * from quality
) r
order by check_name, match_type, dup_key;

-- Part B: Academic Master subjects (key is course_id + subject_code)
select 'am_subjects.subject_code'::text as check_name,
       'case or space variant'::text    as match_type,
       upper(btrim(subject_code))       as dup_key,
       count(*)                         as record_count,
       string_agg(id::text, ', ' order by id::text) as affected_ids
from am_subjects
group by course_id, upper(btrim(subject_code))
having count(distinct subject_code) > 1 or count(*) > 1
order by check_name, dup_key;

-- Part C: existing unique indexes (to see what is already enforced)
select tablename, indexname, indexdef
from pg_indexes
where schemaname = 'public'
  and tablename in ('students', 'subjects', 'am_subjects')
order by tablename, indexname;