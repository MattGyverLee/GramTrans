"""Issue #488: text Create failures must not vanish without a sink."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import (
    GrammarCategory,
    ReferenceAction,
    SkipReason,
    TextTransferPlan,
)


class FP_InvalidOperation(Exception):
    pass


class _TextOps:
    def __init__(self, *, fail_create=False):
        self.fail_create = fail_create
        self.created = []

    def GetAll(self):
        return []

    def Find(self, name):
        return None

    def Create(self, name, genre, guid=None, contents_guid=None):
        if self.fail_create:
            raise FP_InvalidOperation("duplicate name")
        obj = object()
        self.created.append((name, guid))
        return obj


def _text_plan(title="Story", guid="text-guid-1"):
    return TextTransferPlan(
        source_guid=guid,
        title=title,
        disposition=ReferenceAction.CREATE,
        paragraphs=(),
    )


def test_text_create_failure_without_dropped_uses_exec_skips():
    ops = _TextOps(fail_create=True)
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    result, created = texts._resolve_or_create_text_ex(
        _text_plan(), ops, {}, {}, None, ctx)

    assert result is None
    assert created is False
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "text-guid-1"
    assert "Text.Create" in sk.detail
    assert "FP_InvalidOperation" in sk.detail


def test_text_create_failure_still_appends_to_dropped_collector():
    ops = _TextOps(fail_create=True)
    dropped = []
    ctx = SimpleNamespace(_exec_skips=None)  # collector path (#733)

    result, created = texts._resolve_or_create_text_ex(
        _text_plan(), ops, {}, {}, dropped, ctx)

    assert result is None
    assert created is False
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "Text"
    assert dropped[0].field_name == "Create"
    assert ctx._exec_skips is None