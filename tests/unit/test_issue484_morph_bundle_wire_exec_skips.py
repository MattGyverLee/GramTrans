"""Issue #484: morph-bundle reference setter failures must not vanish without a sink."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import (
    GrammarCategory,
    IdentityRef,
    MorphBundlePlan,
    SkipReason,
)


class FP_ParameterError(Exception):
    pass


class _BundleOps:
    def __init__(self, *, fail_sense=False):
        self.fail_sense = fail_sense
        self.wired = {}

    def Create(self, analysis_obj, guid=None):
        return object()

    def SetForm(self, bundle, text, handle):
        self.wired["form"] = text

    def SetMorph(self, b, x):
        self.wired["morph"] = x

    def SetSense(self, b, x):
        if self.fail_sense:
            raise FP_ParameterError("bad sense")
        self.wired["sense"] = x

    def SetMSA(self, b, x):
        self.wired["msa"] = x


def _bundle_plan():
    def ref(name, obj):
        return IdentityRef(
            field_name=name,
            source_guid=name + "-g",
            target_obj=obj,
            resolved=True,
        )

    return MorphBundlePlan(
        source_guid="mb-guid",
        form={"en": "stem"},
        morph_ref=ref("MorphRA", "allo"),
        msa_ref=ref("MsaRA", "msa"),
        sense_ref=ref("SenseRA", "sense"),
        infl_type_ref=None,
    )


def test_bundle_ref_set_failure_without_dropped_uses_exec_skips():
    ops = _BundleOps(fail_sense=True)
    target = SimpleNamespace(WfiMorphBundles=ops)
    exec_skips = []
    ctx = SimpleNamespace(_ws_map={}, _exec_skips=exec_skips)

    wordforms.apply_morph_bundles(
        object(), [_bundle_plan()], target, ctx, None)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "mb-guid"
    assert "SenseRA" in sk.detail
    assert wordforms.BUNDLE_REF_SET_FAILED_REASON in sk.detail


def test_bundle_ref_set_failure_still_appends_to_dropped_collector():
    ops = _BundleOps(fail_sense=True)
    target = SimpleNamespace(WfiMorphBundles=ops)
    dropped = []
    ctx = SimpleNamespace(_ws_map={})

    wordforms.apply_morph_bundles(
        object(), [_bundle_plan()], target, ctx, dropped)

    assert len(dropped) == 1
    d = dropped[0]
    assert (
        d.owner_kind,
        d.owner_guid,
        d.field_name,
        d.item_guid,
        d.reason,
    ) == (
        "WfiMorphBundle",
        "mb-guid",
        "SenseRA",
        "SenseRA-g",
        wordforms.BUNDLE_REF_SET_FAILED_REASON,
    )