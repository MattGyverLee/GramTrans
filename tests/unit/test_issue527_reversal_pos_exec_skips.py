"""Issue #527 — reversal PartOfSpeechRA apply failures must reach exec_skips without dropped."""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import reversals
from gramtrans.Lib.models import GrammarCategory, ReferenceAction, ReferenceDecision, SkipReason


class _Ctx:
    def __init__(self):
        self._exec_skips = []


def test_apply_pos_decision_type_error_reports_exec_skip(monkeypatch):
    pos_item = SimpleNamespace(guid="pos1", Guid="pos1")
    pos_decision = ReferenceDecision(
        action=ReferenceAction.LINK, target_item=pos_item, source_item=pos_item,
    )
    target_index = SimpleNamespace(PartsOfSpeechOA=SimpleNamespace())
    new_entry = SimpleNamespace()

    def _boom(*_a, **_k):
        raise TypeError("PartOfSpeechRA binding refused")

    monkeypatch.setattr(reversals.references, "apply_reference", _boom)
    ctx = _Ctx()
    reversals._apply_pos_decision(
        pos_decision,
        target_project=object(),
        target_index=target_index,
        new_entry=new_entry,
        resolver_cache={},
        tag=None,
        ws_map=None,
        source=object(),
        dropped=None,
        entry_guid="entry-guid",
        owner_label="reversal entry",
        ctx=ctx,
    )
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.category == GrammarCategory.ENTRY
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "entry-guid"
    assert "ReversalIndexEntry.PartOfSpeechRA" in sk.detail
    assert "apply_reference failed: TypeError" in sk.detail


def test_apply_pos_decision_type_error_still_reports_dropped_list(monkeypatch):
    """Regression: #359 drop when the per-call dropped collector is wired."""
    pos_item = SimpleNamespace(guid="pos1", Guid="pos1")
    pos_decision = ReferenceDecision(
        action=ReferenceAction.LINK, target_item=pos_item, source_item=pos_item,
    )
    target_index = SimpleNamespace(PartsOfSpeechOA=SimpleNamespace())

    def _boom(*_a, **_k):
        raise TypeError("binding refused")

    monkeypatch.setattr(reversals.references, "apply_reference", _boom)
    dropped: list = []
    reversals._apply_pos_decision(
        pos_decision,
        target_project=object(),
        target_index=target_index,
        new_entry=SimpleNamespace(),
        resolver_cache={},
        tag=None,
        ws_map=None,
        source=object(),
        dropped=dropped,
        entry_guid="e1",
        owner_label="lemma",
        ctx=None,
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "PartOfSpeechRA"
    assert "apply_reference failed: TypeError" in dropped[0].reason