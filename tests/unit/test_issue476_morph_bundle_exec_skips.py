"""Issue #476: morph-bundle create drops must not vanish without a sink."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, MorphBundlePlan, SkipReason


class _BundleOps:
    def Create(self, _analysis, guid=None):
        return None


def _plan():
    return MorphBundlePlan(
        source_guid="mb-guid",
        form={},
        morph_ref=None,
        msa_ref=None,
        sense_ref=None,
        infl_type_ref=None,
    )


def test_morph_bundle_create_failure_without_dropped_uses_exec_skips():
    target = SimpleNamespace(WfiMorphBundles=_BundleOps())
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, _ws_map={})

    wordforms.apply_morph_bundles(object(), [_plan()], target, ctx, None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "mb-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WfiMorphBundle.Create" in sk.detail
    assert "morph-bundle create failed" in sk.detail


def test_morph_bundle_create_failure_still_records_drop_when_collector_present():
    target = SimpleNamespace(WfiMorphBundles=_BundleOps())
    ctx = SimpleNamespace(_ws_map={})
    dropped = []

    wordforms.apply_morph_bundles(object(), [_plan()], target, ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiMorphBundle"
    assert dropped[0].field_name == "Create"
    assert dropped[0].reason == "morph-bundle create failed"