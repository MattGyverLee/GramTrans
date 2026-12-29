"""Issue #924: _bundle_referent getter failures must reach sinks, not UNRESOLVED."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _ctx_with_mb_ops(mb_ops):
    return SimpleNamespace(
        _exec_skips=[],
        source_handle=SimpleNamespace(WfiMorphBundles=mb_ops),
    )


def test_get_morph_failure_uses_exec_skips_not_unresolved():
    morph = SimpleNamespace(guid="morph-1", Guid="morph-1")
    bundle = SimpleNamespace(
        guid="mb-1", Guid="mb-1",
        MorphRA=morph,  # offline fallback must not mask live read failure
    )
    mb_ops = SimpleNamespace(
        GetAll=lambda *_a, **_k: [bundle],
        GetForm=lambda *_a, **_k: "stem",
        GetMorph=lambda *_a, **_k: (_ for _ in ()).throw(
            RuntimeError("GetMorph refused")),
        GetMSA=lambda *_a, **_k: None,
        GetSense=lambda *_a, **_k: None,
        GetInflType=lambda *_a, **_k: None,
    )
    ctx = _ctx_with_mb_ops(mb_ops)
    ctx._exec_skips = []
    analysis = SimpleNamespace(guid="an-1", Guid="an-1")

    out = wordforms.plan_morph_bundles(analysis, object(), ctx, None)

    assert len(out) == 1
    assert out[0].morph_ref is None
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "mb-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "MorphRA" in sk.detail
    assert "GetMorph refused" in sk.detail
    assert "referent not copied" not in sk.detail


def test_get_morph_failure_records_drop_when_wired():
    bundle = SimpleNamespace(guid="mb-2", Guid="mb-2")
    mb_ops = SimpleNamespace(
        GetAll=lambda *_a, **_k: [bundle],
        GetForm=lambda *_a, **_k: "",
        GetMorph=lambda *_a, **_k: (_ for _ in ()).throw(OSError("read failed")),
        GetMSA=lambda *_a, **_k: None,
        GetSense=lambda *_a, **_k: None,
        GetInflType=lambda *_a, **_k: None,
    )
    dropped = []
    ctx = SimpleNamespace(source_handle=SimpleNamespace(WfiMorphBundles=mb_ops))
    analysis = SimpleNamespace(guid="an-2", Guid="an-2")

    wordforms.plan_morph_bundles(analysis, object(), ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiMorphBundle"
    assert dropped[0].field_name == "MorphRA"
    assert "read failed" in dropped[0].reason