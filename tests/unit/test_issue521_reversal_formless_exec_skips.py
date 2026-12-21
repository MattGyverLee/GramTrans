"""Issue #521 — formless reversal entry drops must reach exec_skips without dropped."""

from __future__ import annotations

from gramtrans.Lib import reversals
from gramtrans.Lib.models import GrammarCategory, ReversalDecision, SkipReason


class _Ctx:
    def __init__(self):
        self._exec_skips = []


def _formless(guid="e-formless", ws="en"):
    return ReversalDecision(
        source_entry_guid=guid,
        target_index_ref=None,
        target_ws_id=ws,
        pos_decision=None,
        reversal_form_alts={},
    )


def test_formless_top_level_reports_exec_skip_when_dropped_none():
    ctx = _Ctx()
    reversals._report_formless_entry(_formless("e1"), None, ctx)
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.category == GrammarCategory.ENTRY
    assert sk.source_guid == "e1"
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "no reversal form alt to create entry from" in sk.detail


def test_formless_sub_entry_reports_exec_skip_when_dropped_none():
    ctx = _Ctx()

    class _Target:
        pass

    class _Parent:
        SubentriesOS = []

    reversals._create_sub_entry(
        _Target(), _Parent(), "en", "", None, _formless("sub-1"), None, ctx)

    assert len(ctx._exec_skips) == 1
    assert "create sub-entry" in ctx._exec_skips[0].detail


def test_formless_still_appends_drop_list_when_provided():
    dropped = []
    reversals._report_formless_entry(_formless("e2"), dropped, None)
    assert len(dropped) == 1
    assert dropped[0].owner_guid == "e2"
    assert "no reversal form" in dropped[0].reason