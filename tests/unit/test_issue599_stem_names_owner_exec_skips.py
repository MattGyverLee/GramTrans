"""Issue #599 — stem_names owner POS unresolved reaches extra_skips."""
import sys
import types

import pytest

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _SN:
    def __init__(self, guid):
        self.guid = guid


class _POS:
    def __init__(self, guid, stem_names=()):
        self.guid = guid
        self.StemNamesOC = list(stem_names)


class _POSOps:
    def __init__(self, poses=()):
        self._poses = poses

    def GetAll(self, recursive=True):
        return self._poses


class _Proj:
    def __init__(self, poses=()):
        self.POS = _POSOps(poses)


def test_stem_names_missing_owner_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())
    ident = lambda o: o  # noqa: E731
    fake_lcm = types.ModuleType("SIL.LCModel")
    for n in ("IMoStemNameFactory", "IMoStemName", "IPartOfSpeech", "ICmObject"):
        setattr(fake_lcm, n, ident)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)
    monkeypatch.setitem(sys.modules, "System", fake_system)

    src = _Proj([_POS("pos-a", [_SN("sn-1")])])
    tgt = _Proj([])
    exec_skips = []
    ctx = RunContext(
        source_handle=src, source_project_name="S", source_project_path="/s",
        target_handle=tgt, target_project_name="T", target_project_path="/t",
        run_id="GT-20261015-120000", started_at="2026-10-15T12:00:00")
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    action = PlannedAction(
        category=GrammarCategory.STEM_NAMES,
        source_guid="sn-1", intended_target_guid="sn-1",
        summary="x",
    )

    result = categories.stem_names_execute_action(action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.STEM_NAMES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "stem name" in sk.detail