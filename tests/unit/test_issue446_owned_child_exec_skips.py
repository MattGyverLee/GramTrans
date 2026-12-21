"""Issue #446: owned-child create/sync failures reach exec_skips when dropped is unwired."""
from __future__ import annotations

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, SkipReason
from tests.unit.test_owned_object_walk import (
    WS_EN,
    _FakeContext,
    _FakeExample,
    _FakeExampleFactory,
    _FakeProject,
    _FakeSourceSense,
    _FakeSyncOps,
    _NewSense,
)

_TAG = "tag-issue-446"


class _BoomExampleFactory(_FakeExampleFactory):
    def Create(self, guid, owner=None):
        raise RuntimeError("create boom")


class _BoomExamplesSyncOps(_FakeSyncOps):
    def ApplySyncableProperties(self, new_child, props, ws_map=None):
        raise RuntimeError("sync boom")


def test_owned_child_create_failure_reaches_exec_skips():
    src_ex = _FakeExample("ex-guid", text="hi")
    src_sense = _FakeSourceSense("sense-guid", examples=(src_ex,))
    new_sense = _NewSense()
    target = _FakeProject()
    target._factories["ILexExampleSentenceFactory"] = _BoomExampleFactory()
    ctx = _FakeContext(source_handle=target, target_handle=target)
    ctx._exec_skips = []
    ctx._closure_category = GrammarCategory.SENSE

    owned.walk_owned_children(
        src_sense, new_sense, ctx, _TAG, {}, dropped=None)

    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.SENSE
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert skip.source_guid == "ex-guid"
    assert "create failed" in skip.detail
    assert "create boom" in skip.detail


def test_owned_child_sync_failure_reaches_exec_skips():
    src_ex = _FakeExample("ex2-guid", text="text")
    src_sense = _FakeSourceSense("sense2-guid", examples=(src_ex,))
    new_sense = _NewSense()
    target = _FakeProject()
    target.Examples = _BoomExamplesSyncOps()
    ctx = _FakeContext(source_handle=target, target_handle=target)
    ctx._exec_skips = []
    ctx._closure_category = GrammarCategory.SENSE

    owned.walk_owned_children(
        src_sense, new_sense, ctx, _TAG, {}, dropped=None)

    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "child content not copied" in skip.detail
    assert "sync boom" in skip.detail


def test_wired_dropped_unchanged_no_exec_skip():
    src_ex = _FakeExample("ex3-guid", text="x")
    src_sense = _FakeSourceSense("sense3-guid", examples=(src_ex,))
    new_sense = _NewSense()
    target = _FakeProject()
    target._factories["ILexExampleSentenceFactory"] = _BoomExampleFactory()
    dropped: list = []
    ctx = _FakeContext(source_handle=target, target_handle=target)
    ctx._dropped = dropped
    ctx._exec_skips = []

    owned.walk_owned_children(
        src_sense, new_sense, ctx, _TAG, {}, dropped=None)

    assert ctx._exec_skips == []
    assert len(dropped) == 1
    assert dropped[0].field_name == "ExamplesOS"