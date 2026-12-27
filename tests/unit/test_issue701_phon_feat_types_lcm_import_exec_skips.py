"""Issue #701: phon feat struct type LCM ImportError reaches exec_skips."""
from __future__ import annotations

import sys
import types

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _FakeRefSeq(list):
    def Add(self, o):
        self.append(o)


class _FakePhFeatureSystem:
    def __init__(self):
        self.TypesOC = _FakeRefSeq()


class _FakeFeatStrucType:
    def __init__(self, guid: str):
        self.guid = guid
        self.Guid = guid


def test_phon_feat_type_lcm_import_failure_sinks_to_exec_skips(monkeypatch):
    fake_system = types.ModuleType("System")
    fake_system.Guid = type("G", (), {"Parse": staticmethod(lambda s: s)})
    monkeypatch.setitem(sys.modules, "System", fake_system)
    monkeypatch.setitem(sys.modules, "SIL", types.ModuleType("SIL"))
    monkeypatch.delitem(sys.modules, "SIL.LCModel", raising=False)

    type_guid = "phon-fst-lcm-import-701"
    src_type = _FakeFeatStrucType(type_guid)
    ph_fs = _FakePhFeatureSystem()
    ph_fs.TypesOC.append(src_type)
    cache = types.SimpleNamespace(
        LangProject=types.SimpleNamespace(PhFeatureSystemOA=ph_fs),
    )
    src = types.SimpleNamespace(Cache=cache)
    tgt = types.SimpleNamespace(
        Cache=types.SimpleNamespace(
            LangProject=types.SimpleNamespace(
                PhFeatureSystemOA=_FakePhFeatureSystem(),
            ),
        ),
    )

    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())

    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-701",
        started_at="2026-12-24T17:50:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    action = PlannedAction(
        category=GrammarCategory.PHON_FEAT_TYPES,
        source_guid=type_guid,
        intended_target_guid=type_guid,
        summary="phon feat struct type",
    )

    outcome = categories.phon_feat_types_execute_action(
        action, ctx, WSMapping(), None)

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert outcome.skip_reason is SkipReason.UNSUPPORTED_LCM_TYPE
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.PHON_FEAT_TYPES
    assert skip.source_guid == type_guid
    assert skip.reason is SkipReason.UNSUPPORTED_LCM_TYPE
    assert type_guid in skip.detail