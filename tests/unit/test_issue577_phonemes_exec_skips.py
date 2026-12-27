"""Issue #577: phonemes_execute_action failures reach exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    SkipReason,
    WSMapping,
)


class _FakePhoneme:
    def __init__(self, phon_guid: str) -> None:
        self.guid = phon_guid.lower()


def _run_execute(monkeypatch, *, dropped, ctx_overrides, phon_guid: str,
                 phon_ops, carrier_side_effect):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda obj: getattr(obj, "guid", ""))
    monkeypatch.setattr(categories, "_run_tail_once", lambda *a, **k: None)
    new_phon = SimpleNamespace()

    class _PhonemesOC:
        pass

    class _PhonemeSet:
        PhonemesOC = _PhonemesOC()

    class _PhonData:
        PhonemeSetsOS = [_PhonemeSet()]

    class _LangProject:
        PhonologicalDataOA = _PhonData()

    class _Cache:
        DefaultAnalWs = 1
        LangProject = _LangProject()

    monkeypatch.setattr(
        categories, "_create_with_guid",
        lambda *_a, **_k: (new_phon, False),
    )
    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )

    source = type("S", (), {"Phonemes": phon_ops})()
    target = type("T", (), {"Cache": _Cache(), "Phonemes": phon_ops})()
    ctx = SimpleNamespace(
        source_handle=source,
        target_handle=target,
        _dropped=dropped,
        **ctx_overrides,
    )
    action = PlannedAction(
        category=GrammarCategory.PHONEMES,
        source_guid=phon_guid,
        intended_target_guid=phon_guid,
        summary="t",
    )
    lcm_mock = MagicMock()
    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        categories.phonemes_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )


def _phon_ops_for(guid: str, *, sync_raise: Exception | None):
    src_phon = _FakePhoneme(guid)

    class _Phonemes:
        def GetAll(self):
            return [src_phon]

        def GetSyncableProperties(self, _obj):
            if sync_raise is not None:
                raise sync_raise
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    return _Phonemes()


def test_phoneme_sync_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    phon_guid = "phon-sync-1"
    ctx_overrides = {"_exec_skips": []}
    ops = _phon_ops_for(phon_guid, sync_raise=AttributeError("Phonemes sync missing"))
    _run_execute(
        monkeypatch, dropped=None, ctx_overrides=ctx_overrides, phon_guid=phon_guid,
        phon_ops=ops, carrier_side_effect=None,
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONEMES
    assert skip.source_guid == phon_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SyncableProperties" in skip.detail
    assert "Phonemes sync missing" in skip.detail


def test_phoneme_sync_failure_still_uses_dropped_list(monkeypatch):
    phon_guid = "phon-sync-2"
    dropped: list = []
    ops = _phon_ops_for(phon_guid, sync_raise=RuntimeError("apply failed"))
    _run_execute(
        monkeypatch, dropped=dropped, ctx_overrides={}, phon_guid=phon_guid,
        phon_ops=ops, carrier_side_effect=None,
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "SyncableProperties"
    assert rec.owner_kind == "PhPhoneme"
    assert "Phonemes sync failed" in rec.reason


def test_carrier_b_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    phon_guid = "phon-carrier-1"
    ctx_overrides = {"_exec_skips": []}
    ops = _phon_ops_for(phon_guid, sync_raise=None)
    _run_execute(
        monkeypatch, dropped=None, ctx_overrides=ctx_overrides, phon_guid=phon_guid,
        phon_ops=ops, carrier_side_effect=RuntimeError("stamp failed"),
    )
    exec_skips = ctx_overrides["_exec_skips"]
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONEMES
    assert skip.source_guid == phon_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "Carrier B" in skip.detail


def test_carrier_b_failure_still_uses_dropped_list(monkeypatch):
    phon_guid = "phon-carrier-2"
    dropped: list = []
    ops = _phon_ops_for(phon_guid, sync_raise=None)
    _run_execute(
        monkeypatch, dropped=dropped, ctx_overrides={}, phon_guid=phon_guid,
        phon_ops=ops, carrier_side_effect=ValueError("no description write"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "PhPhoneme"