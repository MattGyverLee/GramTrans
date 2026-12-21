"""Issue #414: supplemental-field drops reach exec_skips when dropped is None."""
from __future__ import annotations

from gramtrans.Lib.models import GrammarCategory, SkipReason
from gramtrans.Lib.scalar_fields import copy_supplemental_fields
from tests.unit.test_issue135_scalar_fields import (
    SRC, TGT, _MS, _Obj,
)


class _Ctx:
    def __init__(self):
        self._exec_skips = []
        self._closure_category = GrammarCategory.SENSE


def test_unmapped_ws_reaches_exec_skips_when_dropped_none():
    src = _Obj(AnthroNote=_MS({2: "x"}), UsageNote=_MS())
    new = _Obj(AnthroNote=_MS(), UsageNote=_MS())
    ctx = _Ctx()
    copy_supplemental_fields(
        "LexSense", src, new, source=SRC, target=TGT, ws_map={},
        dropped=None, owner_guid="abc-guid", ctx=ctx)
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.SENSE
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert skip.source_guid == "abc-guid"
    assert "AnthroNote" in skip.detail


def test_text_source_uses_texts_category_without_closure():
    class _CtxText:
        def __init__(self):
            self._exec_skips = []

    src = _Obj(Source=_MS({2: "only-ko"}))
    new = _Obj(Source=_MS())
    ctx = _CtxText()
    copy_supplemental_fields(
        "Text", src, new, source=SRC, target=TGT, ws_map={},
        dropped=None, owner_guid="text-guid", ctx=ctx)
    assert ctx._exec_skips
    assert ctx._exec_skips[0].category == GrammarCategory.TEXTS