from src.services.roll_rules import validate_roll_no


def test_valid_13_digit_roll():
    assert validate_roll_no("2302311530078") is None


def test_rejects_letters_and_short_numbers():
    assert validate_roll_no("A23")
    assert validate_roll_no("ABC")
    assert validate_roll_no("288828288")
    assert validate_roll_no("23023115300A8")


def test_rejects_empty_and_too_long():
    assert validate_roll_no("") is not None
    assert validate_roll_no(None) is not None
    assert validate_roll_no("23023115300789") is not None


def test_trims_spaces():
    assert validate_roll_no("  2302311530078 ") is None
