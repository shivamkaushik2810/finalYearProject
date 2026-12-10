-- sql/08_faculty_admin_link.sql
-- Lets an admin own a faculty code (self-assignment in the timetable editor).
-- Additive only. Rollback at the bottom.

alter table faculty
  add column if not exists admin_id bigint references admins(id) on delete set null;

create unique index if not exists faculty_admin_id_key
  on faculty (admin_id) where admin_id is not null;

alter table faculty drop constraint if exists faculty_one_account_chk;
alter table faculty add constraint faculty_one_account_chk
  check (not (teacher_id is not null and admin_id is not null));

-- ROLLBACK (manual):
-- alter table faculty drop constraint if exists faculty_one_account_chk;
-- drop index if exists faculty_admin_id_key;
-- alter table faculty drop column if exists admin_id;
