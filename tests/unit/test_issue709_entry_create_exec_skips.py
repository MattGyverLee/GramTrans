"""Issue #709: ILexEntryFactory.Create failure reaches exec_skips."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, owned, residue
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _RaisingEntryFactory:
    def Create(self, guid=None, owner=None):
        raise RuntimeError("duplicate guid collision")


class _OkEntryFactory:
    def Create(self, guid=None, owner=None):
        return SimpleNamespace(
            Guid=str(guid), guid=str(guid), ClassName="LexEntry",
            SensesOS=[], MorphoSyntaxAnalysesOC=[])


class _Ops:
    def GetSyncableProperties(self, _obj):
        return {}

    def ApplySyncableProperties(self, *_a, **kw):
        pass


@pytest.fixture
def lcm_host(monkeypatch):
    lcm = types.ModuleType("SIL.LCModel")
    lcm.__getattr__ = lambda name: (lambda obj: obj)
    lcm.ILexEntryFactory = lcm.ILexSenseFactory = lambda f: f
    lcm.ILexDb = lambda db: db
    system = types.ModuleType("System")
    system.Guid = SimpleNamespace(Parse=str)
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    for name, mod in (("SIL", sil), ("SIL.LCModel", lcm), ("System", system)):
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setattr(residue, "apply_residue", lambda *a, **k: None)
    for name in (
        "_create_and_wire_sense_msa",
        "_create_entry_owned_msas_without_sense",
        "_walk_entry_allomorphs",
        "_copy_supplemental_scalars",
        "_fill_custom_values",
        "_apply_reference_fields",
        "_report_dropped_entry_refs",
        "_resolve_sense_appendixes",
        "_resolve_sense_thesaurus_items",
        "_report_dropped_sense_scope_gaps",
        "_wire_subsense_msas",
    ):
        monkeypatch.setattr(categories, name, lambda *a, **k: None)
    monkeypatch.setattr(owned, "walk_owned_children", lambda *a, **k: None)


def test_entry_create_failure_sinks_to_exec_skips(monkeypatch, lcm_host):
    src_entry = SimpleNamespace(
        guid="entry-709", Guid="entry-709", ClassName="LexEntry",
        SensesOS=[], MorphoSyntaxAnalysesOC=[])
    target = SimpleNamespace(
        LexEntry=_Ops(),
        Senses=_Ops(),
        Cache=SimpleNamespace(DefaultAnalWs=1, LangProject=SimpleNamespace(LexDbOA=None)),
        GetFactory=lambda _i: _RaisingEntryFactory(),
    )
    source = SimpleNamespace(LexEntry=_Ops(), Senses=_Ops())
    ctx = SimpleNamespace(
        target_handle=target,
        source_handle=source,
        _ws_map=None,
        _copy_set={},
        _exec_skips=[],
        _closure_category=GrammarCategory.AFFIXES,
    )
    throwaway: list = []
    result = categories._walk_lex_entry_closure(
        src_entry, ctx, None, GrammarCategory.AFFIXES, dropped=throwaway)

    assert result is None
    assert throwaway == []
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.AFFIXES
    assert skip.source_guid == "entry-709"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ILexEntryFactory" in skip.detail


def test_entry_create_failure_re_raises_without_sinks(monkeypatch, lcm_host):
    src_entry = SimpleNamespace(
        guid="entry-709b", Guid="entry-709b", ClassName="LexEntry",
        SensesOS=[], MorphoSyntaxAnalysesOC=[])
    target = SimpleNamespace(
        LexEntry=_Ops(),
        Senses=_Ops(),
        Cache=SimpleNamespace(DefaultAnalWs=1, LangProject=SimpleNamespace(LexDbOA=None)),
        GetFactory=lambda _i: _RaisingEntryFactory(),
    )
    source = SimpleNamespace(LexEntry=_Ops(), Senses=_Ops())
    ctx = SimpleNamespace(
        target_handle=target,
        source_handle=source,
        _ws_map=None,
        _copy_set={},
    )
    with pytest.raises(RuntimeError, match="ILexEntryFactory"):
        categories._walk_lex_entry_closure(
            src_entry, ctx, None, GrammarCategory.STEMS, dropped=[])


def test_affixes_execute_skips_without_duplicate_decline(monkeypatch, lcm_host):
    entry = SimpleNamespace(guid="affix-709")
    monkeypatch.setattr(categories, "_iter_lex_entries", lambda s: [entry])
    monkeypatch.setattr(categories, "_find_target_obj_by_guid",
                        lambda it, g: entry)
    target = SimpleNamespace(
        LexEntry=_Ops(),
        Senses=_Ops(),
        Cache=SimpleNamespace(DefaultAnalWs=1, LangProject=SimpleNamespace(LexDbOA=None)),
        GetFactory=lambda _i: _RaisingEntryFactory(),
    )
    source = SimpleNamespace(LexEntry=_Ops(), Senses=_Ops())
    ctx = RunContext(
        source_handle=source, source_project_name="S", source_project_path="/s",
        target_handle=target, target_project_name="T", target_project_path="/t",
        run_id="GT-20261224-215000", started_at="2026-12-24T21:50:00")
    object.__setattr__(ctx, "_exec_skips", [])
    action = PlannedAction(
        category=GrammarCategory.AFFIXES, source_guid="affix-709",
        intended_target_guid="affix-709", summary="x")
    outcome = categories.affixes_execute_action(
        action, ctx, WSMapping(), None)
    assert isinstance(outcome, ActionOutcome)
    assert outcome.status == "skipped"
    assert outcome.recorded is True
    assert len(ctx._exec_skips) == 1