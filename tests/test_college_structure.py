from src.services.college_structure import norm, sections_for_year


def test_year1_sections():
    assert sections_for_year("1") == ["C1", "C2", "C3", "C4", "P1", "P2", "P3", "P4"]


def test_year2_and_year3_sections():
    assert sections_for_year(2)[0] == "2A"
    assert sections_for_year("2")[-1] == "2F"
    assert sections_for_year("3")[-1] == "3F"
    assert "C1" not in sections_for_year("2")


def test_unknown_year_gives_every_section_once():
    everything = sections_for_year(None)
    assert len(everything) == len(set(everything))
    assert "C1" in everything and "3F" in everything


def test_norm_cleans_values():
    assert norm(" 2a ") == "2A"
    assert norm(None) == ""


def test_year4_sections():
    assert sections_for_year("4") == ["4A", "4B", "4C", "4D", "4E", "4F"]
