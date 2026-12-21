"""Issue #359: PartOfSpeechRA apply_reference AttributeError/TypeError must emit a drop."""

from types import SimpleNamespace

from gramtrans.Lib import reversals
from gramtrans.Lib.models import ReferenceAction, ReferenceDecision


def test_apply_pos_decision_type_error_is_reported(monkeypatch):
    pos_item = SimpleNamespace(guid="pos1", Guid="pos1")
    pos_decision = ReferenceDecision(
        action=ReferenceAction.LINK, target_item=pos_item, source_item=pos_item,
    )
    target_index = SimpleNamespace(PartsOfSpeechOA=SimpleNamespace())
    new_entry = SimpleNamespace()

    def _boom(*_a, **_k):
        raise TypeError("PartOfSpeechRA binding refused")

    monkeypatch.setattr(reversals.references, "apply_reference", _boom)
    dropped: list = []
    reversals._apply_pos_decision(
        pos_decision,
        target_project=object(),
        target_index=target_index,
        new_entry=new_entry,
        resolver_cache={},
        tag=None,
        ws_map=None,
        source=object(),
        dropped=dropped,
        entry_guid="entry-guid",
        owner_label="reversal entry",
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "PartOfSpeechRA"
    assert dropped[0].owner_kind == "ReversalIndexEntry"
    assert "apply_reference failed: TypeError" in dropped[0].reason