"""Issue #938: phon-rule target.Object read failures must not masquerade as absent."""

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_target_object_read_failure_reports_exec_skips():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    target = SimpleNamespace(
        Object=lambda _g: (_ for _ in ()).throw(RuntimeError("Object refused")))

    out = categories._target_object_by_guid(target, "feat-guid-1", context=ctx)

    assert out is categories._TARGET_GUID_READ_FAILED
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.PHONOLOGICAL_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "Object refused" in sk.detail
    assert "absent from target" not in sk.detail.lower()


def test_resolve_rule_rc_item_read_failure_skips_absent_mislabel():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    wrapped = SimpleNamespace(Guid="item-1", guid="item-1")
    src_prf = SimpleNamespace(ItemRA=wrapped, Guid="prf-1", guid="prf-1")
    target = SimpleNamespace(
        Object=lambda _g: (_ for _ in ()).throw(OSError("host down")))
    index = {
        "prf_by_guid": {},
        "prf_by_item": {},
        "target": target,
        "pos_by_guid": {},
    }

    out = categories._resolve_rule_rc_item(
        ctx, "ReqRuleFeatsRC", src_prf, index)

    assert out is None
    assert len(exec_skips) == 1
    assert "host down" in exec_skips[0].detail
    assert "absent from target" not in exec_skips[0].detail.lower()


def test_resolve_rule_rc_item_missing_item_still_unwired_without_read_report():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    wrapped = SimpleNamespace(Guid="item-2", guid="item-2")
    src_prf = SimpleNamespace(ItemRA=wrapped, Guid="prf-2", guid="prf-2")
    target = SimpleNamespace(Object=lambda _g: None)
    index = {
        "prf_by_guid": {},
        "prf_by_item": {},
        "target": target,
        "pos_by_guid": {},
    }

    out = categories._resolve_rule_rc_item(
        ctx, "ReqRuleFeatsRC", src_prf, index)

    assert out is None
    assert exec_skips == []