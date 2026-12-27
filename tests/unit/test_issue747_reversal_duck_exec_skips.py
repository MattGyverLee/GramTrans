"""Issue #747: duck-typed ReversalForm failures must reach exec_skips with throwaway dropped=[]."""

from types import SimpleNamespace

from gramtrans.Lib import reversals
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_lcm_shaped_type_error_appends_skip_when_throwaway_dropped_and_exec_skips():
    class _Ms:
        def set_String(self, _ws, _value):  # noqa: N802
            raise TypeError("read-only multistring")

    entry = SimpleNamespace(ReversalForm=_Ms())
    exec_skips: list = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    throwaway: list = []

    reversals._set_reversal_form_alt(
        entry,
        SimpleNamespace(),
        "fr",
        "mot",
        throwaway,
        entry_guid="entry-guid-1",
        ctx=ctx,
    )

    assert throwaway == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ENTRY
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "entry-guid-1"
    assert "ReversalForm fr" in sk.detail
    assert "TypeError" in sk.detail