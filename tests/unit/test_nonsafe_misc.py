"""Non-``_safe`` silent-failure sites: styles, virtual ordering, WS create,
WS wizard enumeration.

Principle: a failure that never reaches ``dropped``/``exec_skips`` (or, on
the wizard page, a visible failure row) is a bug -- "could not check" must
not read as "nothing missing". Host-free throughout; the wizard page is
loaded in isolation with a stubbed PyQt6 (absent in this environment).
"""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest
from _fakes_ws import FakeWSOps, make_project

from gramtrans.Lib import api as api_mod
from gramtrans.Lib import census, virtual_ordering
from gramtrans.Lib.models import WSKind, WSMapping, WSMappingEntry
from gramtrans.Lib.styles import report_missing_named_styles_in_tss

# ===========================================================================
# styles.collect_named_styles_from_tss / report_missing_named_styles_in_tss
# ===========================================================================

class _FakeStyle:
    def __init__(self, name):
        self.Name = name
        self.Guid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def _target(*names):
    lang = SimpleNamespace(
        StylesOC=[_FakeStyle(n) for n in names],
        Guid="11111111-2222-3333-4444-555555555555", Name="Target")
    return SimpleNamespace(Cache=SimpleNamespace(LangProject=lang))


def _report_tss(tss, target, dropped, context=None):
    report_missing_named_styles_in_tss(
        tss, target, owner_kind="LexEntryRef", owner_guid="ref-guid",
        owner_label="Complex Form", field_name="Summary",
        dropped=dropped, context=context)


class _RunCountRaises:
    @property
    def RunCount(self):
        raise RuntimeError("tss wedged")


def test_tss_run_count_unreadable_is_reported_not_silent():
    dropped = []
    _report_tss(_RunCountRaises(), _target("Normal"), dropped)
    assert len(dropped) == 1
    assert dropped[0].item_name == "(named style unreadable)"
    assert "run count unreadable" in dropped[0].reason
    assert "tss wedged" in dropped[0].reason


class _SecondRunRaises:
    RunCount = 2

    def get_Properties(self, i):
        if i == 1:
            raise RuntimeError("run 1 wedged")
        return self

    def GetStrPropValue(self, _prop):
        return "MissingStyle"


def test_tss_unreadable_run_reported_beside_missing_style():
    dropped = []
    _report_tss(_SecondRunRaises(), _target("Normal"), dropped)
    # The named-style drop and the unreadable drop must not dedup-collide.
    assert [d.item_name for d in dropped] == [
        "MissingStyle", "(named style unreadable)"]
    assert "run 1 unreadable" in dropped[1].reason


class _NoStyleRuns:
    RunCount = 1

    def get_Properties(self, _i):
        return self

    def GetStrPropValue(self, _prop):
        return None


def test_tss_named_style_prop_unavailable_is_reported(monkeypatch):
    # SIL present but ktptNamedStyle missing: property-0 fallback reads
    # nothing on a non-empty string, so the check cannot be trusted.
    ki = types.ModuleType("SIL.LCModel.Core.KernelInterfaces")
    ki.FwTextPropType = SimpleNamespace()  # no ktptNamedStyle
    for name in ("SIL", "SIL.LCModel", "SIL.LCModel.Core"):
        monkeypatch.setitem(
            sys.modules, name, sys.modules.get(name) or types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core.KernelInterfaces", ki)
    dropped = []
    _report_tss(_NoStyleRuns(), _target("Normal"), dropped)
    assert len(dropped) == 1
    assert "ktptNamedStyle unavailable" in dropped[0].reason


class _PresentStyle:
    RunCount = 1

    def get_Properties(self, _i):
        return self

    def GetStrPropValue(self, _prop):
        return "Normal"


def test_tss_present_style_stays_silent():
    dropped = []
    _report_tss(_PresentStyle(), _target("Normal"), dropped)
    assert dropped == []


def test_tss_unreadable_reaches_exec_skips_when_wired():
    ctx = SimpleNamespace(_exec_skips=[])
    _report_tss(_RunCountRaises(), _target("Normal"), [], context=ctx)
    assert len(ctx._exec_skips) == 1
    assert "named style unreadable" in ctx._exec_skips[0].detail


# ===========================================================================
# virtual_ordering._index_virtual_orderings
# ===========================================================================

def _owner(guid):
    return SimpleNamespace(Guid=guid, guid=guid, Name="lion")


def test_virtual_ordering_enumeration_failure_reported_once(monkeypatch):
    def _boom(_handle, _cls):
        raise census.CensusError("cannot enumerate 'VirtualOrdering'",
                                 ("VirtualOrdering",))

    monkeypatch.setattr(census, "objects_in_class", _boom)
    ctx = SimpleNamespace(source_handle=object())
    dropped = []
    virtual_ordering.report_dropped_virtual_orderings(
        "LexEntry", _owner("eeeeeeee-0000-0000-0000-eeeeeeee0001"), ctx, dropped)
    virtual_ordering.report_dropped_virtual_orderings(
        "LexEntry", _owner("eeeeeeee-0000-0000-0000-eeeeeeee0002"), ctx, dropped)
    # Context-cached index: one enumeration failure, one report.
    assert len(dropped) == 1
    assert dropped[0].item_name == "(virtual orderings unreadable)"
    assert "could not be enumerated" in dropped[0].reason
    assert "#310" in dropped[0].reason


def test_virtual_ordering_enumeration_failure_reaches_exec_skips(monkeypatch):
    def _boom(_handle, _cls):
        raise RuntimeError("host wedged")

    monkeypatch.setattr(census, "objects_in_class", _boom)
    ctx = SimpleNamespace(source_handle=object(), _exec_skips=[])
    virtual_ordering.report_dropped_virtual_orderings(
        "LexEntry", _owner("eeeeeeee-0000-0000-0000-eeeeeeee0003"), ctx, [])
    virtual_ordering.report_dropped_virtual_orderings(
        "LexEntry", _owner("eeeeeeee-0000-0000-0000-eeeeeeee0004"), ctx, [])
    assert len(ctx._exec_skips) == 1
    assert "virtual orderings unreadable" in ctx._exec_skips[0].detail


# ===========================================================================
# api._ensure_writing_systems: WS_UNDETERMINED
# ===========================================================================

class _UndeterminedOps(FakeWSOps):
    """Active list unreadable and Exists() raises until Create lands."""

    def GetAll(self):  # noqa: N802
        raise RuntimeError("active list wedged")

    def Exists(self, tag):  # noqa: N802
        if tag in self.proj["active"]:
            return True
        raise RuntimeError("Exists wedged")


def test_ws_state_undetermined_appends_failure_and_still_creates(monkeypatch):
    # flexicon is absent in this environment; api imports it lazily.
    monkeypatch.setitem(sys.modules, "flexicon", SimpleNamespace(
        WritingSystemOperations=_UndeterminedOps))
    monkeypatch.setattr(api_mod, "_persist_without_close", lambda p, w: None)
    target = make_project(["etu"])
    plan = SimpleNamespace(ws_mapping=WSMapping(entries=(WSMappingEntry(
        source_ws_id="mgz-fonipa", source_ws_kind=WSKind.VERNACULAR,
        target_ws_id="mgz-fonipa", create_in_target=True),)))
    failures = []

    created = api_mod._ensure_writing_systems(target, None, plan, failures)

    # Control flow preserved: Create is still attempted and lands...
    assert created == ["mgz-fonipa"]
    # ...but the undetermined state reaches the report, not only the log
    # (matching Preview's preflight warning for the same state).
    assert len(failures) == 1
    assert failures[0].item_name == "mgz-fonipa"
    assert "could not determine" in failures[0].reason
    assert failures[0].severity == "warning"


# ===========================================================================
# ui/wizard_page_ws enumeration + failure row (PyQt6 stubbed, isolated load)
# ===========================================================================

class _FakeTableItem:
    def __init__(self, text):
        self._text = text
        self._flags = 63

    def text(self):
        return self._text

    def flags(self):
        return self._flags

    def setFlags(self, flags):  # noqa: N802
        self._flags = flags


class _FakeTable:
    def __init__(self):
        self.rows = []
        self.spans = []

    def rowCount(self):  # noqa: N802
        return len(self.rows)

    def insertRow(self, row):  # noqa: N802
        self.rows.insert(row, {})

    def setItem(self, row, col, item):  # noqa: N802
        self.rows[row][col] = item

    def setSpan(self, row, col, rowspan, colspan):  # noqa: N802
        self.spans.append((row, col, rowspan, colspan))


@pytest.fixture(scope="module")
def wizard_page_ws():
    """Load wizard_page_ws with a stub PyQt6, restoring sys.modules after.

    The page module imports PyQt6 at module scope and PyQt6 is absent
    here; the enumeration helpers and failure-row helper are duck-typed,
    so a minimal stub exercises the real logic without polluting the
    session for other test modules."""
    qtcore = SimpleNamespace(Qt=SimpleNamespace(
        ItemFlag=SimpleNamespace(ItemIsEnabled=32, ItemIsEditable=2),
        CheckState=SimpleNamespace(Checked=2, Unchecked=0)))
    qtwidgets = SimpleNamespace(
        QWizardPage=type("QWizardPage", (), {}),
        QTableWidgetItem=_FakeTableItem)
    pyqt6 = types.ModuleType("PyQt6")
    pyqt6.QtCore = qtcore
    pyqt6.QtWidgets = qtwidgets
    keys = ("PyQt6", "PyQt6.QtCore", "PyQt6.QtWidgets",
            "gramtrans.Lib.ui.wizard_page_base",
            "gramtrans.Lib.ui.wizard_page_ws")
    saved = {k: sys.modules.get(k) for k in keys}
    sys.modules["PyQt6"] = pyqt6
    sys.modules["PyQt6.QtCore"] = qtcore
    sys.modules["PyQt6.QtWidgets"] = qtwidgets
    # Force the base page to re-exec against the stub, not a cached real one.
    sys.modules.pop("gramtrans.Lib.ui.wizard_page_base", None)
    try:
        path = (Path(__file__).resolve().parents[2]
                / "src" / "gramtrans" / "Lib" / "ui" / "wizard_page_ws.py")
        spec = importlib.util.spec_from_file_location(
            "gramtrans.Lib.ui.wizard_page_ws", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yield module
    finally:
        for key, prior in saved.items():
            if prior is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = prior


def _ws(ws_id):
    return SimpleNamespace(Id=ws_id)


class _AllAttemptsRaise:
    @property
    def WritingSystems(self):  # noqa: N802
        raise RuntimeError("no WritingSystems")

    @property
    def AnalysisWritingSystems(self):  # noqa: N802
        raise RuntimeError("no analysis list")

    @property
    def VernacularWritingSystems(self):  # noqa: N802
        raise RuntimeError("no vernacular list")

    def GetWritingSystems(self):  # noqa: N802
        raise RuntimeError("no GetWritingSystems")


def test_enumerate_active_all_attempts_raise_reports_errors(wizard_page_ws):
    errors = []
    result = wizard_page_ws._enumerate_active_ws_ids(_AllAttemptsRaise(), errors)
    assert result == []
    assert len(errors) == 3
    assert "WritingSystems.GetAll" in errors[0]
    assert "GetWritingSystems" in errors[2]


def test_enumerate_active_fallback_recovery_reports_nothing(wizard_page_ws):
    project = SimpleNamespace(
        WritingSystems=SimpleNamespace(
            GetAll=lambda: (_ for _ in ()).throw(RuntimeError("wedged"))),
        AnalysisWritingSystems=[_ws("en")],
        VernacularWritingSystems=[_ws("etu")],
    )
    errors = []
    result = wizard_page_ws._enumerate_active_ws_ids(project, errors)
    assert result == ["en", "etu"]
    assert errors == []


def test_enumerate_active_partial_list_reports_errors(wizard_page_ws):
    def _partial():
        yield _ws("en")
        raise RuntimeError("mid-list wedge")

    project = SimpleNamespace(
        WritingSystems=SimpleNamespace(GetAll=_partial),
        GetWritingSystems=lambda: (_ for _ in ()).throw(
            RuntimeError("also wedged")),
    )  # no Analysis/Vernacular attrs: attempt 2 enumerates nothing
    errors = []
    result = wizard_page_ws._enumerate_active_ws_ids(project, errors)
    assert result == ["en"]  # partial list still returned (flow preserved)
    # Attempt 2 finds no lists and the non-empty partial list returns
    # before attempt 3, exactly as before -- but now it reports.
    assert len(errors) == 1
    assert "mid-list wedge" in errors[0]


def test_enumerate_active_clean_empty_reports_nothing(wizard_page_ws):
    project = SimpleNamespace(
        WritingSystems=SimpleNamespace(GetAll=lambda: []),
        AnalysisWritingSystems=[],
        VernacularWritingSystems=[],
        GetWritingSystems=lambda: [],
    )
    errors = []
    assert wizard_page_ws._enumerate_active_ws_ids(project, errors) == []
    assert errors == []


class _CacheRaises:
    @property
    def Cache(self):  # noqa: N802
        raise RuntimeError("no Cache")

    WritingSystems = SimpleNamespace(GetAll=lambda: [_ws("etu"), _ws("en")])


def test_enumerate_by_kind_primary_failure_reports_degradation(wizard_page_ws):
    errors = []
    vern, anal = wizard_page_ws._enumerate_ws_by_kind(_CacheRaises(), errors)
    assert vern == anal == ["etu", "en"]  # all-as-both fallback preserved
    assert len(errors) == 1
    assert "split unreadable" in errors[0]
    assert "both kinds" in errors[0]


def test_enumerate_by_kind_total_failure_reports_all(wizard_page_ws):
    class _Project(_AllAttemptsRaise):
        @property
        def Cache(self):  # noqa: N802
            raise RuntimeError("no Cache")

    errors = []
    vern, anal = wizard_page_ws._enumerate_ws_by_kind(_Project(), errors)
    assert vern == anal == []
    assert "split unreadable" in errors[0]
    assert len(errors) == 4  # primary + three fallback attempts


def test_ws_failure_row_is_disabled_and_spans_table(wizard_page_ws):
    table = _FakeTable()
    wizard_page_ws._show_ws_failure_row(table)
    assert table.rowCount() == 1
    item = table.rows[0][0]
    assert "Reading writing systems failed" in item.text()
    assert not item.flags() & 32  # ItemIsEnabled cleared
    assert table.spans == [(0, 0, 1, 3)]
