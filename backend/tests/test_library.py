import pytest

from app.library import SkillLibrary

SKILLS = [
    {"name": "normalize_dates", "signature": "normalize_dates(text: str) -> str",
     "description": "Find all dates in a text (DD/MM/YYYY, '5 March 2024', 'Mar 5, 2024') and rewrite them as YYYY-MM-DD.",
     "code": "def normalize_dates(text):\n    return text\n"},
    {"name": "extract_emails", "signature": "extract_emails(text: str) -> list",
     "description": "Extract unique email addresses from text, lowercased and sorted.",
     "code": "def extract_emails(text):\n    return []\n"},
    {"name": "format_indian_number", "signature": "format_indian_number(n: float) -> str",
     "description": "Format a number with Indian digit grouping (lakhs, crores) and 2 decimals.",
     "code": "def format_indian_number(n):\n    return ''\n"},
]


@pytest.fixture
def lib():
    lib = SkillLibrary("test_tmp")
    lib.reset()
    for s in SKILLS:
        lib.add(s)
    yield lib
    lib.reset()


def test_date_query_finds_date_skill_first(lib):
    found = lib.search("fix the dates in this text")
    assert found and found[0]["name"] == "normalize_dates"


def test_unrelated_query_finds_nothing(lib):
    assert lib.search("translate this poem into French") == []


def test_name_clash_gets_v2_and_renamed_def(lib):
    saved = lib.add({**SKILLS[1], "description": "another email extractor"})
    assert saved["name"] == "extract_emails_v2"
    assert "def extract_emails_v2(" in saved["code"]


def test_record_use_and_reset(lib):
    lib.record_use("extract_emails", True)
    assert lib.get("extract_emails")["times_succeeded"] == 1
    lib.reset()
    assert lib.all() == [] and lib.search("emails") == []


def test_reliable_tool_ranks_first_and_failing_tool_is_retired(lib):
    # two near-identical email tools; the first keeps failing, the second keeps working
    good = lib.add({**SKILLS[1], "description": "Extract unique email addresses from text, lowercased and sorted."})
    for _ in range(3):
        lib.record_use("extract_emails", False)
        lib.record_use(good["name"], True)
    found = lib.search("pull out the email addresses")
    assert [f["name"] for f in found] == [good["name"]]  # failing one retired, not offered


def test_new_tool_is_neither_trusted_nor_retired():
    from app.library import is_retired, reliability
    fresh = {"times_used": 0, "times_succeeded": 0}
    assert reliability(fresh) == 0.5 and not is_retired(fresh)
    assert is_retired({"times_used": 2, "times_succeeded": 0})
    assert not is_retired({"times_used": 2, "times_succeeded": 1})
