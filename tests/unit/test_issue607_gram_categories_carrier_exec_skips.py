"""Issue #607: gram_categories_execute_action Carrier B reaches exec_skips."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


class _FakePOS:
    def __init__(self, guid: str) -> None:
        self.guid = guid.lower()
        self.Owner = None


def _run_carrier_failure(monkeypatch, *, dropped, exec_skips, pos_guid: str,
                         carrier_side_effect):
    src_obj = _FakePOS(pos_guid)
    new_pos = SimpleNamespace()

    monkeypatch.setattr(categories, "_target_has_guid", lambda *_a, **_k: False)
    monkeypatch.setattr(
        categories, "_guid_str_from",
        lambda obj: getattr(obj, "guid", "") or "",
    )

    class _POS:
        def GetAll(self, recursive=True):
            return [src_obj]

        def GetSyncableProperties(self, _obj):
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    pos_factory = SimpleNamespace(
        Create=lambda _g, _owner: new_pos,
    )
    cache = SimpleNamespace(
        DefaultAnalWs=1,
        LangProject=SimpleNamespace(PartsOfSpeechOA=SimpleNamespace()),
    )
    target = SimpleNamespace(
        Cache=cache,
        POS=_POS(),
        GetFactory=lambda _cls: pos_factory,
    )
    source = SimpleNamespace(POS=_POS())

    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IPartOfSpeechFactory = lambda x: x
    fake_lcm.ICmPossibilityList = lambda x: x
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    monkeypatch.setitem(sys.modules, "SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        _exec_skips=exec_skips,
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )
    action = PlannedAction(
        category=GrammarCategory.GRAM_CATEGORIES,
        source_guid=pos_guid,
        intended_target_guid=pos_guid,
        summary="t",
    )
    categories.gram_categories_execute_action(
        action, ctx, WSMapping(entries=()), "tag",
    )


def test_gram_category_carrier_b_reaches_exec_skips_when_dropped_none(monkeypatch):
    exec_skips: list = []
    pos_guid = "gram-cat-carrier-607a"
    _run_carrier_failure(
        monkeypatch,
        dropped=None,
        exec_skips=exec_skips,
        pos_guid=pos_guid,
        carrier_side_effect=RuntimeError("stamp failed"),
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.GRAM_CATEGORIES
    assert skip.source_guid == pos_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "stamp failed" in skip.detail


def test_gram_category_carrier_b_reaches_dropped_when_wired(monkeypatch):
    dropped: list[DroppedItemRecord] = []
    exec_skips: list = []
    pos_guid = "gram-cat-carrier-607b"
    _run_carrier_failure(
        monkeypatch,
        dropped=dropped,
        exec_skips=exec_skips,
        pos_guid=pos_guid,
        carrier_side_effect=ValueError("no desc"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "PartOfSpeech"
    assert "Carrier B residue stamp failed" in rec.reason
    assert len(exec_skips) == 0