"""Issue #587: struct-type execute Carrier B reaches exec_skips."""
from __future__ import annotations

import sys
import types
import uuid
from unittest.mock import MagicMock

import pytest

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


_TYPE_GUID = str(uuid.uuid4()).lower()


class _FakeMultiString:
    def get_String(self, ws_handle):
        return types.SimpleNamespace(Text="")

    def set_String(self, ws_handle, ts_string):
        pass


class _FakeSrcFeatStrucType:
    def __init__(self, guid: str) -> None:
        self.guid = guid
        self.Name = _FakeMultiString()
        self.Abbreviation = _FakeMultiString()
        self.Description = _FakeMultiString()
        self.FeaturesRS = []


class _FakeNewFeatStrucType:
    def __init__(self) -> None:
        self.Name = _FakeMultiString()
        self.Abbreviation = _FakeMultiString()
        self.Description = _FakeMultiString()
        self.FeaturesRS = []


class _FakeOwnerOC(list):
    def Add(self, obj) -> None:
        self.append(obj)


class _FakeFeatureSystemExec:
    def __init__(self) -> None:
        self.TypesOC = _FakeOwnerOC()
        self.FeaturesOC = []


class _FakeFactory:
    def __init__(self, obj) -> None:
        self._obj = obj

    def Create(self, *args):
        return self._obj


class _FakeServiceLocator:
    def __init__(self, factory) -> None:
        self._factory = factory

    def GetService(self, _factory_type):
        return self._factory


class _FakeLangProjectMs:
    def __init__(self, fs) -> None:
        self.MsFeatureSystemOA = fs


class _FakeLangProjectPh:
    def __init__(self, fs) -> None:
        self.PhFeatureSystemOA = fs


class _FakeCacheExec:
    def __init__(self, lang_project, sl) -> None:
        self.DefaultAnalWs = 1
        self.LangProject = lang_project
        self.ServiceLocator = sl


class _FakeWSOps:
    def GetAll(self):
        return []


class _FakeProject:
    def __init__(self, *, ms: bool, src_type) -> None:
        self._fs = _FakeFeatureSystemExec()
        lp_cls = _FakeLangProjectMs if ms else _FakeLangProjectPh
        self._cache = types.SimpleNamespace(
            LangProject=lp_cls(self._fs),
        )
        if ms:
            self._cache.LangProject.MsFeatureSystemOA.TypesOC = [src_type]
        else:
            self._cache.LangProject.PhFeatureSystemOA.TypesOC = [src_type]
        self.WritingSystems = _FakeWSOps()

    @property
    def Cache(self):
        return self._cache


def _ctx(source, target) -> RunContext:
    return RunContext(
        source_handle=source,
        source_project_name="SrcProj",
        source_project_path="/src",
        target_handle=target,
        target_project_name="TgtProj",
        target_project_path="/tgt",
        run_id="GT-20261222-085000",
        started_at="2026-12-22T08:50:00",
    )


@pytest.fixture()
def _patch_lcm(monkeypatch):
    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.IFsFeatStrucTypeFactory = object()
    fake_lcm.IFsFeatStrucType = lambda x: x

    fake_system = types.ModuleType("System")
    fake_system.Guid = type("Guid", (), {"Parse": staticmethod(lambda s: s)})

    injected = {
        "SIL": types.ModuleType("SIL"),
        "SIL.LCModel": fake_lcm,
        "System": fake_system,
    }
    originals = {key: sys.modules.get(key) for key in injected}
    sys.modules.update(injected)
    yield fake_lcm
    for key, orig in originals.items():
        if orig is None:
            sys.modules.pop(key, None)
        else:
            sys.modules[key] = orig


def _run_carrier_failure(
    monkeypatch,
    *,
    ms: bool,
    execute_fn,
    category: GrammarCategory,
    dropped,
    exec_skips,
    exc: Exception,
    _patch_lcm,
) -> None:
    src_type = _FakeSrcFeatStrucType(_TYPE_GUID)
    source = _FakeProject(ms=ms, src_type=src_type)
    new_type = _FakeNewFeatStrucType()
    factory = _FakeFactory(new_type)
    sl = _FakeServiceLocator(factory)
    lp_cls = _FakeLangProjectMs if ms else _FakeLangProjectPh
    fs = _FakeFeatureSystemExec()
    cache = _FakeCacheExec(lp_cls(fs), sl)
    target = types.SimpleNamespace(Cache=cache, WritingSystems=_FakeWSOps())

    action = PlannedAction(
        category=category,
        source_guid=_TYPE_GUID,
        intended_target_guid=_TYPE_GUID,
        summary="test",
    )
    ctx = _ctx(source, target)
    if dropped is not None:
        object.__setattr__(ctx, "_dropped", dropped)
    if exec_skips is not None:
        object.__setattr__(ctx, "_exec_skips", exec_skips)

    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=exc),
    )

    result = execute_fn(action, ctx, WSMapping(), tag="test-tag")
    assert result is new_type


def test_feature_struct_types_carrier_b_reaches_exec_skips(
    monkeypatch, _patch_lcm,
) -> None:
    exec_skips: list = []
    _run_carrier_failure(
        monkeypatch,
        ms=True,
        execute_fn=categories.feature_struct_types_execute_action,
        category=GrammarCategory.FEATURE_STRUCT_TYPES,
        dropped=None,
        exec_skips=exec_skips,
        exc=RuntimeError("stamp failed"),
        _patch_lcm=_patch_lcm,
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.FEATURE_STRUCT_TYPES
    assert skip.source_guid == _TYPE_GUID
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "Carrier B" in skip.detail


def test_phon_feat_types_carrier_b_reaches_exec_skips(
    monkeypatch, _patch_lcm,
) -> None:
    exec_skips: list = []
    _run_carrier_failure(
        monkeypatch,
        ms=False,
        execute_fn=categories.phon_feat_types_execute_action,
        category=GrammarCategory.PHON_FEAT_TYPES,
        dropped=None,
        exec_skips=exec_skips,
        exc=RuntimeError("stamp failed"),
        _patch_lcm=_patch_lcm,
    )
    assert len(exec_skips) == 1
    assert exec_skips[0].category == GrammarCategory.PHON_FEAT_TYPES


def test_feature_struct_types_carrier_b_still_uses_dropped_list(
    monkeypatch, _patch_lcm,
) -> None:
    dropped: list = []
    _run_carrier_failure(
        monkeypatch,
        ms=True,
        execute_fn=categories.feature_struct_types_execute_action,
        category=GrammarCategory.FEATURE_STRUCT_TYPES,
        dropped=dropped,
        exec_skips=[],
        exc=ValueError("no description"),
        _patch_lcm=_patch_lcm,
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "FsFeatStrucType"
    assert "Carrier B" in rec.reason