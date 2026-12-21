"""Issue #502: plan-time genre read/decide failures must reach exec_skips without dropped."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_genre_read_failure_uses_exec_skips(monkeypatch):
    monkeypatch.setattr(texts, "_source_genres", lambda *_a, **_k: (_ for _ in ()).throw(
        RuntimeError("no genres")))

    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    out = texts._decide_genres(
        SimpleNamespace(guid="t1"), object(), object(), {}, None, ctx=ctx)

    assert out == ()
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "t1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "could not be read" in sk.detail


def test_genre_decide_failure_uses_exec_skips(monkeypatch):
    genre = SimpleNamespace(guid="g1", Guid="g1", Name="Fiction")
    monkeypatch.setattr(texts, "_source_genres", lambda *_a, **_k: [genre])

    def boom(*_a, **_k):
        raise ValueError("bad genre")

    monkeypatch.setattr(texts._references, "decide_reference", boom)

    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    out = texts._decide_genres(
        SimpleNamespace(guid="t1"), object(), object(), {}, None, ctx=ctx)

    assert out == ()
    assert len(exec_skips) == 1
    assert "could not be resolved" in exec_skips[0].detail


def test_genre_read_failure_still_appends_dropped_collector(monkeypatch):
    monkeypatch.setattr(texts, "_source_genres", lambda *_a, **_k: (_ for _ in ()).throw(
        OSError("read fail")))

    dropped: list = []
    texts._decide_genres(
        SimpleNamespace(guid="t2"), object(), object(), {}, dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_guid == "t2"
    assert "read fail" in dropped[0].reason