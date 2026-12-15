import pytest

from app import llm


def test_fake_llm_counts_logical_not_real():
    before_real, before_logical = llm.calls_made, llm.logical_calls
    llm.set_fake(llm.FakeLLM(["hi", lambda m: m[-1]["content"].upper()]))
    try:
        assert llm.chat([{"role": "user", "content": "a"}]) == "hi"
        assert llm.chat([{"role": "user", "content": "abc"}]) == "ABC"
    finally:
        llm.set_fake(None)
    assert llm.logical_calls == before_logical + 2
    assert llm.calls_made == before_real


def test_extract_json_variants():
    assert llm.extract_json('{"a": 1}') == {"a": 1}
    assert llm.extract_json('Sure!\n```json\n{"a": 2}\n```') == {"a": 2}
    assert llm.extract_json('Here: {"a": {"b": 3}} done') == {"a": {"b": 3}}
    with pytest.raises(ValueError):
        llm.extract_json("no json here")


def test_extract_code():
    assert llm.extract_code("text\n```python\nx = 1\n```\nmore") == "x = 1"
    assert llm.extract_code("x = 2") == "x = 2"


def test_call_counts_are_per_run_even_when_runs_overlap():
    import threading
    from app import llm as L
    L.set_fake(L.FakeLLM(["x"] * 10))
    results, start = {}, threading.Barrier(2)

    def run(name, n):
        c = L.CallCount()
        start.wait()
        for _ in range(n):
            L.chat([{"role": "user", "content": name}])
        c.stop()
        results[name] = c.logical

    try:
        threads = [threading.Thread(target=run, args=("a", 3)), threading.Thread(target=run, args=("b", 5))]
        [t.start() for t in threads]
        [t.join() for t in threads]
    finally:
        L.set_fake(None)
    assert results == {"a": 3, "b": 5}
