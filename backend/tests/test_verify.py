from app.verify import matches


def test_matches_rules():
    assert matches(" 2024-03-05 \n", "2024-03-05")
    assert matches(0.1 + 0.2, 0.3)
    assert matches({"a": 0.1 + 0.2, "b": [1, "x "]}, {"a": 0.3, "b": [1, "x"]})
    assert matches([["the", 3]], [["the", 3]])
    assert not matches(["b", "a"], ["a", "b"])
    assert not matches({"a": 1}, {"a": 1, "b": 2})
    assert not matches("1", 1)
