"""Issue #936: target.Object(guid) read failures must not masquerade as not copied."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_target_object_read_failure_reports_exec_skips():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    referent = SimpleNamespace(guid="sense-1", Guid="sense-1")
    target = SimpleNamespace(
        Object=lambda _g: (_ for _ in ()).throw(RuntimeError("Object refused")))

    ref = wordforms._resolve_ref(ctx, target, "SenseRA", referent, dropped=None)

    assert ref is not None
    assert ref.resolved is False
    assert ref.target_lookup_read_failed is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "Object refused" in sk.detail
    assert "not copied" not in sk.detail.lower()


def test_plan_morph_bundles_missing_referent_still_reports_not_copied():
    dropped = []
    morph = SimpleNamespace(guid="m-1", Guid="m-1")
    mb_ops = SimpleNamespace(
        GetAll=lambda _a: [SimpleNamespace(guid="b-1", Guid="b-1")],
        GetForm=lambda *_a, **_k: {"en": "s"},
        GetMorph=lambda *_a, **_k: morph,
        GetMSA=lambda *_a, **_k: None,
        GetSense=lambda *_a, **_k: None,
        GetInflType=lambda *_a, **_k: None,
    )
    source = SimpleNamespace(WfiMorphBundles=mb_ops)
    ctx = SimpleNamespace(source_handle=source, _ws_map={})
    analysis = SimpleNamespace(guid="an-1", Guid="an-1")
    target = SimpleNamespace(Object=lambda _g: None)

    wordforms.plan_morph_bundles(analysis, target, ctx, dropped, "lemma")

    assert len(dropped) == 1
    assert dropped[0].field_name == "MorphRA"
    assert "referent not copied" in dropped[0].reason


def test_plan_morph_bundles_target_read_failure_skips_not_copied_mislabel():
    exec_skips = []
    morph = SimpleNamespace(guid="m-2", Guid="m-2")
    mb_ops = SimpleNamespace(
        GetAll=lambda _a: [SimpleNamespace(guid="b-2", Guid="b-2")],
        GetForm=lambda *_a, **_k: {"en": "s"},
        GetMorph=lambda *_a, **_k: morph,
        GetMSA=lambda *_a, **_k: None,
        GetSense=lambda *_a, **_k: None,
        GetInflType=lambda *_a, **_k: None,
    )
    source = SimpleNamespace(WfiMorphBundles=mb_ops)
    ctx = SimpleNamespace(
        source_handle=source, _ws_map={}, _exec_skips=exec_skips)
    analysis = SimpleNamespace(guid="an-2", Guid="an-2")
    target = SimpleNamespace(
        Object=lambda _g: (_ for _ in ()).throw(OSError("host down")))

    plans = wordforms.plan_morph_bundles(analysis, target, ctx, None, "lemma")

    assert len(plans) == 1
    assert plans[0].morph_ref is not None
    assert plans[0].morph_ref.target_lookup_read_failed is True
    assert len(exec_skips) == 1
    assert "host down" in exec_skips[0].detail
    assert "referent not copied" not in exec_skips[0].detail