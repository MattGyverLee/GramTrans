"""Issue #525 — reversal SensesRS link failures must reach exec_skips without dropped."""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import reversals
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Ctx:
    def __init__(self):
        self._exec_skips = []


def test_senses_rs_add_failure_reports_exec_skip():
    sense = SimpleNamespace(Guid="s1", guid="s1")

    def _boom(_item):
        raise TypeError("collection read-only")

    entry = SimpleNamespace(
        SensesRS=SimpleNamespace(Add=_boom, __contains__=lambda *_a: False),
    )
    ctx = _Ctx()
    reversals._link_remaining_senses(
        entry, [sense], dropped=None, ctx=ctx,
        owner_guid="e-guid", owner_label="lemma",
    )
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.category == GrammarCategory.ENTRY
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "e-guid"
    assert "ReversalIndexEntry.SensesRS" in sk.detail
    assert "WRITE_FAILED" in sk.detail
    assert "TypeError" in sk.detail


def test_missing_senses_rs_reports_exec_skip_per_sense():
    sense_a = SimpleNamespace(Guid="a", guid="a")
    sense_b = SimpleNamespace(Guid="b", guid="b")
    entry = SimpleNamespace(Guid="e1")  # no SensesRS
    ctx = _Ctx()
    reversals._link_remaining_senses(
        entry, [sense_a, sense_b], dropped=None, ctx=ctx,
        owner_guid="entry-guid",
    )
    assert len(ctx._exec_skips) == 2
    assert all("SensesRS unavailable on entry" in sk.detail for sk in ctx._exec_skips)