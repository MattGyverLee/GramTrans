"""Issue #900: segment free/literal translation Set* failures reach dropped/exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, SegmentPlan, SkipReason


class _SegOps:
    def __init__(self, *, fail_free=None, fail_literal=None):
        self._fail_free = fail_free
        self._fail_literal = fail_literal
        self.free_calls = 0
        self.literal_calls = 0

    def SetFreeTranslation(self, seg, text, handle):
        self.free_calls += 1
        if self._fail_free is not None and text == self._fail_free:
            raise RuntimeError("SetFreeTranslation boom")

    def SetLiteralTranslation(self, seg, text, handle):
        self.literal_calls += 1
        if self._fail_literal is not None and text == self._fail_literal:
            raise RuntimeError("SetLiteralTranslation boom")


def _seg_plan(**kwargs):
    defaults = dict(
        source_guid="seg-guid",
        free_translation={"en": "free-en", "fr": "free-fr-boom"},
        literal_translation={"en": "lit-en"},
    )
    defaults.update(kwargs)
    return SegmentPlan(**defaults)


def test_free_translation_set_failure_without_dropped_uses_exec_skips():
    seg_plan = _seg_plan()
    seg_ops = _SegOps(fail_free="free-fr-boom")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    texts._write_segment_fields(
        seg_plan, object(), seg_ops, object(),
        ws_map={"en": "en", "fr": "fr"},
        tgt_id2h={"en": 1, "fr": 2},
        dropped=None,
        ctx=ctx,
        owner_label="Demo")

    assert seg_ops.free_calls == 2
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "FreeTranslation" in sk.detail
    assert "free translation set failed" in sk.detail


def test_literal_translation_set_failure_records_drop_when_collector_present():
    seg_plan = _seg_plan(
        free_translation={},
        literal_translation={"en": "ok", "de": "lit-boom"},
    )
    seg_ops = _SegOps(fail_literal="lit-boom")
    ctx = SimpleNamespace(_ws_map={"en": "en", "de": "de"})
    dropped = []

    texts._write_segment_fields(
        seg_plan, object(), seg_ops, object(),
        ws_map={"en": "en", "de": "de"},
        tgt_id2h={"en": 1, "de": 2},
        dropped=dropped,
        ctx=ctx,
    )

    assert seg_ops.literal_calls == 2
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "Segment"
    assert dropped[0].field_name == "LiteralTranslation"
    assert dropped[0].item_name == "de"
    assert "literal translation set failed" in dropped[0].reason