"""Issue #908: plan_morph_bundles GetAll failures must reach exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_get_all_failure_uses_exec_skips_when_no_fallback():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, source_handle=object())
    analysis = SimpleNamespace(guid="an-1", Guid="an-1")
    ctx.source_handle = SimpleNamespace(
        WfiMorphBundles=SimpleNamespace(
            GetAll=lambda *_a, **_k: (_ for _ in ()).throw(
                RuntimeError("GetAll refused")),
        ),
    )

    out = wordforms.plan_morph_bundles(analysis, object(), ctx, None)

    assert out == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "an-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "MorphBundlesOS" in sk.detail
    assert "GetAll refused" in sk.detail


def test_get_all_failure_falls_back_to_morph_bundles_attr_without_skip():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, source_handle=object())
    bundle = SimpleNamespace(guid="mb-1", Guid="mb-1")
    analysis = SimpleNamespace(guid="an-2", Guid="an-2", morph_bundles=[bundle])
    ctx.source_handle = SimpleNamespace(
        WfiMorphBundles=SimpleNamespace(
            GetForm=lambda *_a, **_k: "",
            GetAll=lambda *_a, **_k: (_ for _ in ()).throw(
                ValueError("primary read failed")),
        ),
    )

    out = wordforms.plan_morph_bundles(analysis, object(), ctx, None)

    assert len(out) == 1
    assert out[0].source_guid == "mb-1"
    assert exec_skips == []


def test_get_all_failure_reports_to_dropped_list_when_wired():
    dropped = []
    ctx = SimpleNamespace(source_handle=object())
    analysis = SimpleNamespace(guid="an-3", Guid="an-3")
    ctx.source_handle = SimpleNamespace(
        WfiMorphBundles=SimpleNamespace(
            GetAll=lambda *_a, **_k: (_ for _ in ()).throw(OSError("disk")),
        ),
    )

    out = wordforms.plan_morph_bundles(
        analysis, object(), ctx, dropped, context_label="wf-form")

    assert out == []
    assert len(dropped) == 1
    assert dropped[0].owner_guid == "an-3"
    assert dropped[0].field_name == "MorphBundlesOS"
    assert "disk" in dropped[0].reason