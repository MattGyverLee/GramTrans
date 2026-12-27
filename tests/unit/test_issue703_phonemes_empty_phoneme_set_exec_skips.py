"""Issue #703 — empty target PhonemeSetsOS reaches exec_skips."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _Item:
    def __init__(self, guid: str):
        self.guid = guid


class _Ops:
    def __init__(self, items=()):
        self._items = list(items)

    def GetAll(self):
        return list(self._items)


class _PhonData:
    def __init__(self, phoneme_sets=()):
        self.PhonemeSetsOS = list(phoneme_sets)


class _LangProject:
    def __init__(self, phoneme_sets=()):
        self.PhonologicalDataOA = _PhonData(phoneme_sets)


class _Cache:
    def __init__(self, phoneme_sets=()):
        self.LangProject = _LangProject(phoneme_sets)


class _Proj:
    def __init__(self, *, phonemes=(), phoneme_sets=(), cache=None):
        self.Phonemes = _Ops(phonemes)
        self.Cache = cache if cache is not None else _Cache(phoneme_sets)


def test_phonemes_empty_phoneme_set_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())

    guid = "phon-no-set"
    src = _Proj(phonemes=[_Item(guid)])
    tgt = _Proj(phoneme_sets=())
    exec_skips = []
    ctx = RunContext(
        source_handle=src, source_project_name="S", source_project_path="/s",
        target_handle=tgt, target_project_name="T", target_project_path="/t",
        run_id="GT-20261224-185200", started_at="2026-12-24T18:52:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    action = PlannedAction(
        category=GrammarCategory.PHONEMES,
        source_guid=guid,
        intended_target_guid=guid,
        summary="x",
    )

    result = categories.phonemes_execute_action(action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.PHONEMES
    assert sk.source_guid == guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "PhonemeSetsOS empty" in sk.detail


def test_phonemes_empty_phoneme_set_bare_skip_when_exec_skips_unwired(monkeypatch):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())

    guid = "phon-no-set-2"
    src = _Proj(phonemes=[_Item(guid)])
    tgt = _Proj(phoneme_sets=())
    ctx = RunContext(
        source_handle=src, source_project_name="S", source_project_path="/s",
        target_handle=tgt, target_project_name="T", target_project_path="/t",
        run_id="GT-20261224-185201", started_at="2026-12-24T18:52:01",
    )
    action = PlannedAction(
        category=GrammarCategory.PHONEMES,
        source_guid=guid,
        intended_target_guid=guid,
        summary="x",
    )

    result = categories.phonemes_execute_action(action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is False