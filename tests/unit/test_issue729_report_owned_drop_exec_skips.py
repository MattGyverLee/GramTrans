"""Issue #729: _report_owned_drop prefers exec_skips over throwaway dropped=[]."""
from __future__ import annotations

from gramtrans.Lib import owned
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)
from tests.unit.test_owned_object_walk import (
    WS_EN,
    _FakeContext,
    _FakeExample,
    _FakeExampleFactory,
    _FakeProject,
    _FakeSourceSense,
    _NewSense,
)

_TAG = "tag-issue-729"


class _BoomExampleFactory(_FakeExampleFactory):
    def Create(self, guid, owner=None):
        raise RuntimeError("create boom")


def test_report_owned_drop_throwaway_list_routes_to_exec_skips():
    ctx = _FakeContext(source_handle=_FakeProject(), target_handle=_FakeProject())
    ctx._exec_skips = []
    ctx._closure_category = GrammarCategory.SENSE
    owned._report_owned_drop(
        [],
        DroppedItemRecord(
            owner_kind="LexSense",
            owner_guid="parent-1",
            owner_label="parent",
            field_name="ExamplesOS",
            item_name="ex",
            item_guid="ex-guid",
            reason="create failed: RuntimeError: create boom",
        ),
        ctx,
    )
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.category == GrammarCategory.SENSE
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "parent-1"
    assert "ExamplesOS" in sk.detail
    assert "create boom" in sk.detail


def test_walk_owned_children_throwaway_dropped_routes_to_exec_skips():
    src_ex = _FakeExample("ex-guid", text="hi")
    src_sense = _FakeSourceSense("sense-guid", examples=(src_ex,))
    new_sense = _NewSense()
    target = _FakeProject()
    target._factories["ILexExampleSentenceFactory"] = _BoomExampleFactory()
    ctx = _FakeContext(source_handle=target, target_handle=target)
    ctx._exec_skips = []
    ctx._closure_category = GrammarCategory.SENSE

    owned.walk_owned_children(
        src_sense, new_sense, ctx, _TAG, {}, dropped=[])

    assert len(ctx._exec_skips) == 1
    assert ctx._exec_skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "create failed" in ctx._exec_skips[0].detail