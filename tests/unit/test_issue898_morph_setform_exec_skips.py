"""Issue #898: WfiMorphBundle SetForm failures must reach dropped / exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, MorphBundlePlan, SkipReason


class _BundleOps:
    def __init__(self, *, fail_text=None):
        self._fail_text = fail_text
        self.create_calls = 0

    def Create(self, _analysis, guid=None):
        self.create_calls += 1
        return SimpleNamespace(guid=guid)

    def SetForm(self, bundle, text, handle):
        if self._fail_text is not None and text == self._fail_text:
            raise RuntimeError("SetForm boom")


def _plan_with_form(form):
    return MorphBundlePlan(
        source_guid="mb-guid",
        form=form,
        morph_ref=None,
        msa_ref=None,
        sense_ref=None,
        infl_type_ref=None,
    )


def test_morph_bundle_setform_failure_without_dropped_uses_exec_skips():
    plan = _plan_with_form({"en": "stem-en", "fr": "stem-fr-boom"})
    target = SimpleNamespace(
        WfiMorphBundles=_BundleOps(fail_text="stem-fr-boom"),
    )
    exec_skips = []
    ctx = SimpleNamespace(
        _ws_map={"en": "en", "fr": "fr"},
        _exec_skips=exec_skips,
    )

    wordforms.apply_morph_bundles(object(), [plan], target, ctx, None)

    assert target.WfiMorphBundles.create_calls == 1
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "mb-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "morph-bundle SetForm failed" in sk.detail


def test_morph_bundle_setform_failure_still_records_drop_when_collector_present():
    plan = _plan_with_form({"en": "ok", "de": "boom-text"})
    target = SimpleNamespace(WfiMorphBundles=_BundleOps(fail_text="boom-text"))
    ctx = SimpleNamespace(_ws_map={"en": "en", "de": "de"})
    dropped = []

    wordforms.apply_morph_bundles(object(), [plan], target, ctx, dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "WfiMorphBundle"
    assert dropped[0].field_name == "Form"
    assert dropped[0].item_name == "de"
    assert "SetForm failed" in dropped[0].reason