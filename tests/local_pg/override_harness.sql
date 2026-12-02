-- Test 1: non-admin actor is rejected, substitution unchanged.
do $$
declare v_sub uuid; v_status text; v_err text; v_ev0 bigint; v_ev1 bigint;
begin
  perform reset_fixtures();
  select substitute_teacher_id, status into v_sub, v_status from faculty_substitutions where id = 1;
  select count(*) into v_ev0 from faculty_substitution_events;
  begin
    perform faculty_substitution_override(1, 'aaaaaaaa-0000-0000-0000-000000000003', 'Covering for illness', '999');
  exception when others then v_err := sqlerrm; end;
  select count(*) into v_ev1 from faculty_substitution_events;
  perform rec_result('1 non-admin actor rejected, substitution unchanged',
    coalesce(v_err like '%not authorized%', false)
    and (select substitute_teacher_id from faculty_substitutions where id = 1) is not distinct from v_sub
    and (select status from faculty_substitutions where id = 1) = v_status and v_ev1 = v_ev0,
    format('error=%s events %s->%s', coalesce(v_err, 'none'), v_ev0, v_ev1));
end $$;

-- Test 2: admin actor succeeds with exactly one override event and correct row state.
do $$
declare v_err text; v_n int; v_actor text; v_note text; v_from text; v_at timestamptz;
  v_sub uuid; v_status text; v_excl int;
begin
  perform reset_fixtures();
  begin
    perform faculty_substitution_override(1, 'aaaaaaaa-0000-0000-0000-000000000003', 'Covering for illness', '1');
  exception when others then v_err := sqlerrm; end;
  select substitute_teacher_id, status into v_sub, v_status from faculty_substitutions where id = 1;
  select count(*), max(actor), max(note), max(from_status), max("at")
    into v_n, v_actor, v_note, v_from, v_at
    from faculty_substitution_events where substitution_id = 1 and action = 'override';
  select count(*) into v_excl from substitution_exclusions where teacher_id = 'aaaaaaaa-0000-0000-0000-000000000002';
  perform rec_result('2 admin override: one event, correct actor, note, status, timestamp, exclusion',
    v_err is null and v_n = 1 and v_actor = '1' and v_note = 'Covering for illness' and v_from = 'assigned'
    and v_at is not null and v_sub = 'aaaaaaaa-0000-0000-0000-000000000003'
    and v_status = 'assigned' and v_excl = 1,
    format('error=%s events=%s actor=%s note=%s from=%s at=%s sub=%s excl=%s',
      coalesce(v_err, 'none'), v_n, v_actor, v_note, v_from, v_at, v_sub, v_excl));
end $$;

-- Test 3: forced note reaches the database verbatim (Python side is tested in pytest).
do $$
declare v_note text;
begin
  perform reset_fixtures();
  perform faculty_substitution_override(1, 'aaaaaaaa-0000-0000-0000-000000000003',
    '[forced: Not eligible: example] Covering for illness', '1');
  select note into v_note from faculty_substitution_events where substitution_id = 1 and action = 'override';
  perform rec_result('3 forced note stored at start of note', v_note like '[forced:%', format('note=%s', v_note));
end $$;

-- Test 4: reason under 5 characters rejected, no event, substitution unchanged.
do $$
declare v_err text; v_ev bigint; v_sub uuid;
begin
  perform reset_fixtures();
  begin
    perform faculty_substitution_override(1, 'aaaaaaaa-0000-0000-0000-000000000003', 'abc', '1');
  exception when others then v_err := sqlerrm; end;
  select count(*) into v_ev from faculty_substitution_events;
  select substitute_teacher_id into v_sub from faculty_substitutions where id = 1;
  perform rec_result('4 short reason rejected, no event',
    coalesce(v_err like '%at least 5%', false) and v_ev = 0 and v_sub = 'aaaaaaaa-0000-0000-0000-000000000002',
    format('error=%s events=%s', coalesce(v_err, 'none'), v_ev));
end $$;

-- Test 5a: failed override (teacher without a code) leaves no event and no exclusion.
do $$
declare v_err text; v_ev bigint; v_excl bigint; v_sub uuid;
begin
  perform reset_fixtures();
  begin
    perform faculty_substitution_override(1, 'aaaaaaaa-0000-0000-0000-000000000004', 'Covering for illness', '1');
  exception when others then v_err := sqlerrm; end;
  select count(*) into v_ev from faculty_substitution_events;
  select count(*) into v_excl from substitution_exclusions;
  select substitute_teacher_id into v_sub from faculty_substitutions where id = 1;
  perform rec_result('5a no-code teacher: error, no event, no exclusion',
    coalesce(v_err like '%no timetable code%', false) and v_ev = 0 and v_excl = 0
    and v_sub = 'aaaaaaaa-0000-0000-0000-000000000002',
    format('error=%s events=%s excl=%s', coalesce(v_err, 'none'), v_ev, v_excl));
end $$;

-- Test 5b: the function writes an exclusion and an update, then the event insert fails.
-- Everything it wrote must roll back.
do $$
declare v_err text; v_ev bigint; v_excl bigint; v_sub uuid; v_status text;
begin
  perform reset_fixtures();
  create function harness_fail_event() returns trigger language plpgsql as $f$
  begin raise exception 'harness forced failure'; end $f$;
  create trigger harness_fail before insert on faculty_substitution_events
    for each row execute function harness_fail_event();
  begin
    perform faculty_substitution_override(1, 'aaaaaaaa-0000-0000-0000-000000000003', 'Covering for illness', '1');
  exception when others then v_err := sqlerrm; end;
  drop trigger harness_fail on faculty_substitution_events;
  drop function harness_fail_event();
  select count(*) into v_ev from faculty_substitution_events;
  select count(*) into v_excl from substitution_exclusions;
  select substitute_teacher_id, status into v_sub, v_status from faculty_substitutions where id = 1;
  perform rec_result('5b event failure rolls back exclusion and update',
    coalesce(v_err like '%harness forced failure%', false) and v_ev = 0 and v_excl = 0
    and v_sub = 'aaaaaaaa-0000-0000-0000-000000000002' and v_status = 'assigned',
    format('error=%s events=%s excl=%s sub=%s status=%s', coalesce(v_err, 'none'), v_ev, v_excl, v_sub, v_status));
end $$;

-- Test 6: four consecutive periods for the same teacher are assigned (rule removed).
do $$
declare v_err text; v_sub uuid; v_status text; v_n int;
begin
  perform reset_fixtures();
  update faculty_substitutions set period_no = 4 where id = 1;
  insert into faculty_substitutions (version_id, substitution_date, weekday, period_no, section_code,
    subject_code, original_teacher_code, substitute_teacher_id, status, created_by)
  select 9, '2026-11-25', 3, p, '3E', 'X', 'RM', 'aaaaaaaa-0000-0000-0000-000000000003', 'assigned', 'test'
  from generate_series(1, 3) p;
  begin
    perform faculty_substitution_override(1, 'aaaaaaaa-0000-0000-0000-000000000003', 'Covering for illness', '1');
  exception when others then v_err := sqlerrm; end;
  select substitute_teacher_id, status into v_sub, v_status from faculty_substitutions where id = 1;
  select count(*) into v_n from faculty_substitutions
    where substitute_teacher_id = 'aaaaaaaa-0000-0000-0000-000000000003' and substitution_date = '2026-11-25';
  perform rec_result('6 four consecutive periods assigned',
    v_err is null and v_sub = 'aaaaaaaa-0000-0000-0000-000000000003' and v_status = 'assigned' and v_n = 4,
    format('error=%s rows_for_teacher=%s', coalesce(v_err, 'none'), v_n));
end $$;

-- Test 7: anon and authenticated denied, service_role allowed. Uses real role switching.
do $$
declare r text; v_err text; v_anon boolean; v_auth boolean; v_svc boolean; v_denied_all boolean := true;
begin
  perform reset_fixtures();
  v_anon := has_function_privilege('anon', 'faculty_substitution_override(bigint,uuid,text,text)', 'EXECUTE');
  v_auth := has_function_privilege('authenticated', 'faculty_substitution_override(bigint,uuid,text,text)', 'EXECUTE');
  v_svc  := has_function_privilege('service_role', 'faculty_substitution_override(bigint,uuid,text,text)', 'EXECUTE');
  foreach r in array array['anon', 'authenticated'] loop
    v_err := null;
    execute format('set role %I', r);
    begin
      perform faculty_substitution_override(1, 'aaaaaaaa-0000-0000-0000-000000000003', 'Covering for illness', '1');
    exception when others then v_err := sqlerrm; end;
    execute 'reset role';
    if not coalesce(v_err like '%permission denied%', false) then v_denied_all := false; end if;
  end loop;
  perform rec_result('7 anon and authenticated denied, service_role allowed',
    not v_anon and not v_auth and v_svc and v_denied_all,
    format('anon=%s auth=%s service=%s denied_by_role_switch=%s', v_anon, v_auth, v_svc, v_denied_all));
end $$;

select n, name, case when ok then 'PASS' else 'FAIL' end as result, detail from harness_results order by n;
