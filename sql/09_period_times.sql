-- sql/09_period_times.sql
-- Sets lecture times to the college timetable. Lunch and break are the gaps between periods.
-- Changes times only. No entries, versions or audit rows are touched.

begin;

do $$
begin
  if (select count(*) from period_slots where period_no between 1 and 8) < 8 then
    raise exception 'period_slots must have rows for periods 1 to 8';
  end if;
end $$;

update period_slots set start_time = '09:00', end_time = '10:00' where period_no = 1;
update period_slots set start_time = '10:00', end_time = '10:50' where period_no = 2;
update period_slots set start_time = '11:00', end_time = '11:50' where period_no = 3;
update period_slots set start_time = '11:50', end_time = '12:40' where period_no = 4;
update period_slots set start_time = '12:40', end_time = '13:30' where period_no = 5;
update period_slots set start_time = '14:20', end_time = '15:10' where period_no = 6;
update period_slots set start_time = '15:10', end_time = '16:00' where period_no = 7;
update period_slots set start_time = '16:00', end_time = '16:55' where period_no = 8;

commit;
-- ROLLBACK: restore the old values from your backup of period_slots.
