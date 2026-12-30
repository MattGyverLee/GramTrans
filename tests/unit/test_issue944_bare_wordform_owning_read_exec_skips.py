"""Issue #944: bare-token GetOwningWordform read failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _segment_with_token(token):
    return SimpleNamespace(
        guid="seg-944",
        Guid="seg-944",
        analyses_rs=[token],
    )


def test_bare_token_owning_wordform_read_failure_uses_exec_skips(monkeypatch):
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    token = SimpleNamespace(guid="wf-1", Guid="wf-1")
    segment = _segment_with_token(token)

    def _get_analyses(_seg):
        return [token]

    def _get_owning(_probe):
        raise RuntimeError("GetOwningWordform refused")

    source = SimpleNamespace(
        Segments=SimpleNamespace(GetAnalyses=_get_analyses),
        WfiAnalyses=SimpleNamespace(GetOwningWordform=_get_owning),
    )
    monkeypatch.setattr(
        wordforms, "_normalize_token_to_analysis", lambda *_a, **_k: None)

    pairs = list(
        wordforms._iter_segment_wordforms(source, segment, dropped=None, ctx=ctx))

    assert len(pairs) == 1
    wf, toks = pairs[0]
    assert wf is token
    assert toks == [token]
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "wf-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "OwningWordform" in sk.detail
    assert "GetOwningWordform refused" in sk.detail


def test_bare_token_owning_wordform_read_failure_records_drop(monkeypatch):
    ctx = SimpleNamespace()
    token = SimpleNamespace(guid="wf-2", Guid="wf-2")
    segment = _segment_with_token(token)
    dropped = []

    source = SimpleNamespace(
        Segments=SimpleNamespace(GetAnalyses=lambda _s: [token]),
        WfiAnalyses=SimpleNamespace(
            GetOwningWordform=lambda _p: (_ for _ in ()).throw(
                OSError("owning unreadable"))),
    )
    monkeypatch.setattr(
        wordforms, "_normalize_token_to_analysis", lambda *_a, **_k: None)

    pairs = list(
        wordforms._iter_segment_wordforms(
            source, segment, dropped=dropped, ctx=ctx))

    assert len(pairs) == 1
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiWordform"
    assert dropped[0].field_name == "OwningWordform"
    assert "owning unreadable" in dropped[0].reason


def test_analysis_token_owning_read_failure_still_skips_without_bare_fallback(
        monkeypatch):
    """#919 regression: analysis-backed tokens must not bucket under the gloss."""
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    token = SimpleNamespace(guid="gl-1", Guid="gl-1")
    analysis = SimpleNamespace(guid="an-1", Guid="an-1")
    segment = _segment_with_token(token)

    source = SimpleNamespace(
        Segments=SimpleNamespace(GetAnalyses=lambda _s: [token]),
        WfiAnalyses=SimpleNamespace(
            GetOwningWordform=lambda _p: (_ for _ in ()).throw(
                RuntimeError("no owning wf"))),
    )
    monkeypatch.setattr(
        wordforms,
        "_normalize_token_to_analysis",
        lambda *_a, **_k: analysis,
    )

    pairs = list(
        wordforms._iter_segment_wordforms(source, segment, dropped=None, ctx=ctx))

    assert pairs == []
    assert len(exec_skips) == 1
    assert exec_skips[0].source_guid == "an-1"


def test_owning_wordform_read_success_without_report(monkeypatch):
    token = SimpleNamespace(guid="wf-3", Guid="wf-3")
    resolved_wf = SimpleNamespace(guid="wf-3", Guid="wf-3")
    segment = _segment_with_token(token)
    dropped = []

    source = SimpleNamespace(
        Segments=SimpleNamespace(GetAnalyses=lambda _s: [token]),
        WfiAnalyses=SimpleNamespace(
            GetOwningWordform=lambda _p: resolved_wf),
    )
    monkeypatch.setattr(
        wordforms, "_normalize_token_to_analysis", lambda *_a, **_k: None)

    pairs = list(
        wordforms._iter_segment_wordforms(
            source, segment, dropped=dropped, ctx=None))

    assert len(pairs) == 1
    assert pairs[0][0] is resolved_wf
    assert dropped == []