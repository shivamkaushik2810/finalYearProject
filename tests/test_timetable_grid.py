import unittest

from src.services import timetable_grid as tg

SCOPE = tg.ClassScope(course="B.Tech", year="3", section="3D")
SUBJECTS = {
    "CS301": {"teacher": "Dr A Verma", "course": "B.Tech", "year": "3", "section": "3D"},
    "CS302": {"teacher": "Dr K Singh", "course": "B.Tech", "year": "3", "section": "3D"},
    "CS3LAB": {"teacher": "Dr K Singh", "course": "B.Tech", "year": "3", "section": "3D"},
    "OTHER": {"teacher": "Dr X", "course": "M.Tech", "year": "1", "section": "1A"},
}
ROOMS = {"B202": {"is_lab": False}, "LAB1": {"is_lab": True}}


def grid_with(*entries):
    g = tg.empty_grid()
    for d, p, text in entries:
        cell, err = tg.parse_cell(text)
        assert err is None, err
        g[(d, p)] = cell
    return g


class ParseTests(unittest.TestCase):
    def test_code_only_defaults_to_lecture(self):
        cell, err = tg.parse_cell("cs301")
        self.assertIsNone(err)
        self.assertEqual(cell, {"code": "CS301", "room": None, "kind": "L"})

    def test_room_and_kind(self):
        cell, err = tg.parse_cell("CS3LAB @lab1 /p")
        self.assertIsNone(err)
        self.assertEqual(cell, {"code": "CS3LAB", "room": "LAB1", "kind": "P"})

    def test_empty_means_clear(self):
        self.assertEqual(tg.parse_cell("   "), (None, None))

    def test_bad_code_rejected(self):
        self.assertIsNotNone(tg.parse_cell("C!")[1])

    def test_bad_kind_rejected(self):
        self.assertIsNotNone(tg.parse_cell("CS301 /X")[1])

    def test_room_without_code_rejected(self):
        self.assertIsNotNone(tg.parse_cell("@B202")[1])

    def test_format_round_trip(self):
        for text in ["CS301", "CS301 @B202", "CS3LAB @LAB1 /P"]:
            cell, _ = tg.parse_cell(text)
            self.assertEqual(tg.format_cell(cell), text)


class SummaryTests(unittest.TestCase):
    def test_counts(self):
        g = grid_with((0, 1, "CS301"), (0, 2, "CS302"))
        self.assertEqual(tg.summary(g), {"total": 48, "assigned": 2,
                                         "empty": 46, "completion_pct": 4.2})
        self.assertEqual(len(tg.missing_slots(g)), 46)


class ValidateTests(unittest.TestCase):
    def issues(self, grid, other=(), subjects=SUBJECTS):
        return tg.validate_grid(grid, SCOPE, subjects, ROOMS, other)

    def test_clean_grid_has_no_issues(self):
        g = grid_with((0, 1, "CS301 @B202"), (0, 2, "CS302 @B202"))
        self.assertEqual(self.issues(g), [])

    def test_unknown_subject(self):
        out = self.issues(grid_with((0, 1, "ZZZ")))
        self.assertIn("not in the system", out[0]["message"])

    def test_subject_from_another_class(self):
        out = self.issues(grid_with((0, 1, "OTHER")))
        self.assertIn("not this class", out[0]["message"])

    def test_missing_teacher(self):
        subs = {"CS301": {"teacher": "", "course": "B.Tech", "year": "3", "section": "3D"}}
        out = self.issues(grid_with((0, 1, "CS301")), subjects=subs)
        self.assertIn("no teacher", out[0]["message"])

    def test_teacher_clash_with_other_section(self):
        other = [{"day": 0, "period": 1, "teacher": "dr k singh", "room": "X", "section": "2A"}]
        out = self.issues(grid_with((0, 1, "CS302 @B202")), other)
        self.assertIn("already teaching 2A", out[0]["message"])

    def test_room_clash_with_other_section(self):
        other = [{"day": 0, "period": 1, "teacher": "Dr Q", "room": "b202", "section": "2A"}]
        out = self.issues(grid_with((0, 1, "CS301 @B202")), other)
        self.assertIn("already booked by 2A", out[0]["message"])

    def test_no_clash_in_different_period(self):
        other = [{"day": 0, "period": 2, "teacher": "Dr A Verma", "room": "B202", "section": "2A"}]
        self.assertEqual(self.issues(grid_with((0, 1, "CS301 @B202")), other), [])

    def test_unknown_room(self):
        out = self.issues(grid_with((0, 1, "CS301 @NOPE")))
        self.assertIn("does not exist", out[0]["message"])

    def test_lab_needs_room(self):
        out = self.issues(grid_with((0, 1, "CS3LAB /P")))
        self.assertIn("needs a lab room", out[0]["message"])

    def test_lab_in_non_lab_room(self):
        out = self.issues(grid_with((0, 1, "CS3LAB @B202 /P")))
        self.assertIn("is not a lab", out[0]["message"])

    def test_lab_in_lab_room_is_fine(self):
        self.assertEqual(self.issues(grid_with((0, 1, "CS3LAB @LAB1 /P"))), [])

    def test_consecutive_limit_flags_only_the_extra_lecture(self):
        g = grid_with((0, 1, "CS301"), (0, 2, "CS301"), (0, 3, "CS301"), (0, 4, "CS301"))
        out = self.issues(g)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["period"], 4)
        self.assertIn(f"more than {tg.MAX_CONSECUTIVE}", out[0]["message"])


class ClipboardTests(unittest.TestCase):
    def test_copy_then_paste_elsewhere(self):
        g = grid_with((0, 1, "CS301 @B202"), (1, 1, "CS302"))
        block = tg.copy_block(g, 0, 1, 1, 2)
        self.assertEqual(block, [["CS301 @B202", "CS302"]])
        new, errors = tg.paste_block(tg.empty_grid(), 2, 3, block)
        self.assertEqual(errors, [])
        self.assertEqual(new[(2, 3)], {"code": "CS301", "room": "B202", "kind": "L"})
        self.assertEqual(new[(3, 3)], {"code": "CS302", "room": None, "kind": "L"})

    def test_paste_outside_timetable_is_reported(self):
        new, errors = tg.paste_block(tg.empty_grid(), 5, 8, [["CS301", "CS302"]])
        self.assertEqual(len(errors), 1)
        self.assertEqual(new[(5, 8)]["code"], "CS301")

    def test_bad_text_keeps_old_value(self):
        g = grid_with((0, 1, "CS301"))
        new, errors = tg.paste_block(g, 0, 1, [["bad!!"]])
        self.assertEqual(new[(0, 1)]["code"], "CS301")
        self.assertEqual(len(errors), 1)

    def test_copy_does_not_change_grid(self):
        g = grid_with((0, 1, "CS301"))
        before = tg.copy_grid(g)
        tg.copy_block(g, 0, 1, 2, 2)
        self.assertEqual(g, before)


class EditTests(unittest.TestCase):
    def test_clear_cells(self):
        g = grid_with((0, 1, "CS301"), (0, 2, "CS302"))
        new = tg.clear_cells(g, [(0, 1)])
        self.assertIsNone(new[(0, 1)])
        self.assertIsNotNone(new[(0, 2)])
        self.assertIsNotNone(g[(0, 1)])  # original untouched

    def test_move_into_empty_cell(self):
        g = grid_with((0, 1, "CS301"))
        new, err = tg.move_cell(g, (0, 1), (0, 2))
        self.assertIsNone(err)
        self.assertIsNone(new[(0, 1)])
        self.assertEqual(new[(0, 2)]["code"], "CS301")

    def test_move_into_occupied_is_rejected(self):
        g = grid_with((0, 1, "CS301"), (0, 2, "CS302"))
        new, err = tg.move_cell(g, (0, 1), (0, 2))
        self.assertIn("not empty", err)
        self.assertEqual(new, g)

    def test_duplicate_keeps_source(self):
        g = grid_with((0, 1, "CS301 @B202"))
        new, err = tg.duplicate_cell(g, (0, 1), (1, 1))
        self.assertIsNone(err)
        self.assertEqual(new[(0, 1)], new[(1, 1)])
        self.assertIsNot(new[(0, 1)], new[(1, 1)])

    def test_duplicate_empty_source_rejected(self):
        _, err = tg.duplicate_cell(tg.empty_grid(), (0, 1), (1, 1))
        self.assertIsNotNone(err)

    def test_out_of_range_cell_rejected(self):
        _, err = tg.move_cell(tg.empty_grid(), (0, 1), (9, 9))
        self.assertIn("outside", err)


class HistoryTests(unittest.TestCase):
    def test_undo_redo(self):
        h = tg.History(tg.empty_grid())
        g1 = grid_with((0, 1, "CS301"))
        self.assertTrue(h.commit(g1))
        self.assertTrue(h.undo())
        self.assertEqual(h.current, tg.empty_grid())
        self.assertTrue(h.redo())
        self.assertEqual(h.current, g1)

    def test_no_op_commit_is_not_recorded(self):
        h = tg.History(tg.empty_grid())
        self.assertFalse(h.commit(tg.empty_grid()))
        self.assertFalse(h.can_undo)

    def test_new_commit_clears_redo(self):
        h = tg.History(tg.empty_grid())
        h.commit(grid_with((0, 1, "CS301")))
        h.undo()
        h.commit(grid_with((0, 2, "CS302")))
        self.assertFalse(h.can_redo)

    def test_limit_is_enforced(self):
        h = tg.History(tg.empty_grid(), limit=2)
        for i in range(3):
            h.commit(grid_with((0, 1, f"CS30{i + 1}")))
        self.assertTrue(h.undo())
        self.assertTrue(h.undo())
        self.assertFalse(h.undo())


class DraftStorageTests(unittest.TestCase):
    def test_rows_round_trip(self):
        g = grid_with((0, 1, "CS301 @B202"), (5, 8, "CS3LAB @LAB1 /P"))
        back, skipped = tg.grid_from_rows(tg.grid_to_rows(g))
        self.assertEqual(back, g)
        self.assertEqual(skipped, 0)

    def test_bad_rows_are_skipped(self):
        rows = [{"day": 0, "period": 1, "code": "CS301", "room": None, "kind": "L"},
                {"day": 9, "period": 1, "code": "CS301"},
                {"day": "x", "period": 1, "code": "CS301"},
                {"day": 0, "period": 2, "code": "C!", "room": None, "kind": "L"},
                {"day": 0, "period": 3, "code": ""}]
        g, skipped = tg.grid_from_rows(rows)
        self.assertEqual(skipped, 4)
        self.assertIsNotNone(g[(0, 1)])


if __name__ == "__main__":
    unittest.main()
