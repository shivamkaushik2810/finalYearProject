-- Optional gender for analytics. Idempotent.
alter table students add column if not exists gender text;
alter table students drop constraint if exists students_gender_check;
alter table students add constraint students_gender_check
  check (gender is null or gender in ('female', 'male', 'other', 'prefer_not_to_say'));
-- ROLLBACK (manual): alter table students drop constraint students_gender_check;
--                    alter table students drop column gender;
