"""Issue #745: morph-bundle ref-set failures must reach exec_skips with throwaway dropped=[]."""

from types import SimpleNamespace

from gramtrans.Lib import wordforms
from gramtrans.Lib.models import GrammarCategory, IdentityRef, SkipReason


def test_bundle_ref_set_failure_throwaway_dropped_uses_exec_skips():
    plan = SimpleNamespace(source_guid="mb-guid", form={"en": "stem"})
    ref = IdentityRef(
        field_name="SenseRA",
        source_guid="sense-g",
        target_obj="sense",
        resolved=True,
    )
    exc = RuntimeError("setter refused")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    wordforms._report_bundle_ref_set_failure([], ctx, plan, ref, exc)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "mb-guid"
    assert "SenseRA" in sk.detail
    assert wordforms.BUNDLE_REF_SET_FAILED_REASON in sk.detail