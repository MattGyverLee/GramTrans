"""Issue #380: morph-bundle reference set failures must not vanish without a sink."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, IdentityRef, MorphBundlePlan, SkipReason


class _BundleOps:
    def __init__(self, *, fail_morph=False):
        self.wired = {}
        self._fail_morph = fail_morph

    def Create(self, _analysis, guid=None):
        return SimpleNamespace()

    def SetForm(self, bundle, text, handle):
        self.wired["form"] = text

    def SetMorph(self, bundle, target):
        if self._fail_morph:
            raise TypeError("SetMorph refused")
        self.wired["morph"] = target

    def SetSense(self, bundle, target):
        self.wired["sense"] = target

    def SetMSA(self, bundle, target):
        self.wired["msa"] = target


def _ref(field):
    return IdentityRef(
        field_name=field,
        source_guid=f"{field}-g",
        resolved=True,
        target_obj=field,
    )


def _plan():
    return MorphBundlePlan(
        source_guid="mb-guid",
        form={"en": "x"},
        morph_ref=_ref("MorphRA"),
        msa_ref=None,
        sense_ref=None,
        infl_type_ref=None,
    )


def test_ref_set_failure_without_dropped_uses_exec_skips():
    ops = _BundleOps(fail_morph=True)
    target = SimpleNamespace(WfiMorphBundles=ops)
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips, _ws_map={})

    wordforms.apply_morph_bundles(object(), [_plan()], target, ctx, None)

    assert "morph" not in ops.wired
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "mb-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "MorphRA" in sk.detail


def test_ref_set_failure_still_records_drop_when_collector_present():
    ops = _BundleOps(fail_morph=True)
    target = SimpleNamespace(WfiMorphBundles=ops)
    ctx = SimpleNamespace(_ws_map={})
    dropped = []

    wordforms.apply_morph_bundles(object(), [_plan()], target, ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].field_name == "MorphRA"
    assert dropped[0].reason == wordforms.BUNDLE_REF_SET_FAILED_REASON